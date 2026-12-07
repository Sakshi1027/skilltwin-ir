"""
app/services/remediation_service.py  —  Phase 10

Personalized Remediation Engine.

Generates an ordered, evidence-driven remediation plan from:
  1. Phase 9 Root Cause Analysis — identifies possible foundational gaps.
  2. Phase 8 Skill Dependency Graph — determines learning order via topological sort.
  3. Phase 7 Skill Twin — provides Bayesian knowledge estimates per skill.

Design Principles:
  - Deterministic: no LLM, no randomness. Curated topic templates per activity type.
  - Evidence-grounded: only strict prerequisite relationships are used for ordering.
  - Non-mutating: Skill Twin alpha/beta are never altered. Completion ≠ mastery.
  - Preserving: historical plans are never overwritten or deleted by new plan generation.
  - Ownership-safe: students can only access their own plans.
"""

from typing import List, Optional, Dict, Tuple
from datetime import datetime, timezone
from collections import defaultdict, deque

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.remediation import (
    RemediationPlan, RemediationActivity,
    PLAN_NOT_STARTED, PLAN_IN_PROGRESS, PLAN_COMPLETED, PLAN_ABANDONED,
    VALID_PLAN_STATUSES, VALID_ACTIVITY_STATUSES,
    ACTIVITY_NOT_STARTED, ACTIVITY_IN_PROGRESS, ACTIVITY_COMPLETED, ACTIVITY_SKIPPED,
    TYPE_CONCEPT_REVIEW, TYPE_GUIDED_PRACTICE, TYPE_QUESTION_PRACTICE, TYPE_REVISION,
    PRIORITY_HIGH, PRIORITY_MEDIUM, PRIORITY_LOW,
)
from app.services import root_cause_service, skill_dependency_service
from app.schemas.root_cause import RcaThresholds


# ---------------------------------------------------------------------------
# Topic templates (deterministic, curated)
# ---------------------------------------------------------------------------
CONCEPT_REVIEW_TEMPLATES = {
    "default": "Review core concepts and fundamentals of {skill_name}.",
    "Programming Language": "Review syntax, data types, control flow, and idiomatic patterns in {skill_name}.",
    "Data Structures & Algorithms": "Review the definition, properties, and time complexities of {skill_name}.",
    "Web Development": "Review architecture, component model, and best practices for {skill_name}.",
    "Database": "Review schema design, query optimization, and normalization for {skill_name}.",
    "DevOps & Tools": "Review workflow, configuration, and common commands for {skill_name}.",
    "Machine Learning": "Review mathematical foundations, algorithms, and evaluation metrics for {skill_name}.",
    "Computer Science Fundamentals": "Review core theoretical concepts and principles of {skill_name}.",
}

GUIDED_PRACTICE_TEMPLATES = {
    "default": "Work through a guided exercise applying {skill_name} concepts step by step.",
    "Programming Language": "Complete a guided coding exercise in {skill_name} with incremental hints.",
    "Data Structures & Algorithms": "Implement {skill_name} from scratch and trace through example inputs.",
    "Web Development": "Build a small component or feature using {skill_name} with guided steps.",
    "Database": "Write and optimize queries using {skill_name} with guided examples.",
    "Machine Learning": "Walk through a {skill_name} pipeline on a sample dataset with explanations.",
}

# ---------------------------------------------------------------------------
# Priority ordering for topological sort
# ---------------------------------------------------------------------------
PRIORITY_ORDER = {PRIORITY_HIGH: 0, PRIORITY_MEDIUM: 1, PRIORITY_LOW: 2}


# ---------------------------------------------------------------------------
# Core service functions
# ---------------------------------------------------------------------------

def generate_remediation_plan(
    db: Session,
    user_id: int,
    target_skill_id: int,
) -> RemediationPlan:
    """
    Generate a new personalized remediation plan for a student targeting a specific skill.

    Steps:
      1. Validate user and skill exist.
      2. Run Phase 9 RCA to identify possible foundational gaps.
      3. Classify each relevant skill by priority.
      4. Generate ordered activities using Phase 8 topological dependency order.
      5. Persist the plan and activities.

    Does NOT overwrite existing plans — historical plans are preserved.
    """
    # 1. Validate
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User with ID {user_id} not found")

    target_skill = db.query(Skill).filter(Skill.id == target_skill_id).first()
    if target_skill is None:
        raise ValueError(f"Skill with ID {target_skill_id} not found")

    # 2. Run RCA
    rca_report = root_cause_service.run_root_cause_analysis(
        db=db,
        user_id=user_id,
        target_skill_id=target_skill_id,
    )

    # 3. Collect gap skill IDs and classify priorities
    gap_skill_ids = {g.skill_id for g in rca_report.possible_foundational_gaps}

    # Build skill priority mapping
    skill_priorities: Dict[int, str] = {}
    skills_to_remediate: List[int] = []

    # HIGH priority: possible foundational gaps
    for gap in rca_report.possible_foundational_gaps:
        skill_priorities[gap.skill_id] = PRIORITY_HIGH
        skills_to_remediate.append(gap.skill_id)

    # Determine target skill priority from RCA classification
    target_class = rca_report.target_skill.classification
    is_target_insufficient = "INSUFFICIENT" in target_class

    if "LOW" in target_class:
        skill_priorities[target_skill_id] = PRIORITY_MEDIUM
        skills_to_remediate.append(target_skill_id)
    elif is_target_insufficient:
        # Check 1: Target has insufficient evidence. Do not assign a weakness-based priority.
        # Assign MEDIUM priority for diagnostic baseline evaluation (not weakness remediation).
        skill_priorities[target_skill_id] = PRIORITY_MEDIUM
        skills_to_remediate.append(target_skill_id)
    elif "HIGH_UNCERTAINTY" in target_class:
        skill_priorities[target_skill_id] = PRIORITY_MEDIUM
        skills_to_remediate.append(target_skill_id)
    elif "MODERATE" in target_class:
        skill_priorities[target_skill_id] = PRIORITY_LOW
        skills_to_remediate.append(target_skill_id)
    else:
        # Adequate — still add LOW revision activities for the target
        skill_priorities[target_skill_id] = PRIORITY_LOW
        skills_to_remediate.append(target_skill_id)

    # Add adequate prerequisites as LOW revision if they have responses
    for prereq in rca_report.prerequisites_evaluated:
        if prereq.skill_id not in skill_priorities:
            if prereq.classification in ("ADEQUATE_PREREQUISITE", "MODERATE_PREREQUISITE"):
                skill_priorities[prereq.skill_id] = PRIORITY_LOW
                skills_to_remediate.append(prereq.skill_id)

    # Deduplicate while preserving order
    seen = set()
    unique_skills: List[int] = []
    for sid in skills_to_remediate:
        if sid not in seen:
            seen.add(sid)
            unique_skills.append(sid)
    skills_to_remediate = unique_skills

    # 4. Order skills by dependency (topological) then by priority
    ordered_skills = _order_skills_by_dependency(db, skills_to_remediate, skill_priorities)

    # 5. Generate activities for each skill
    activities: List[RemediationActivity] = []
    order_idx = 0

    for skill_id in ordered_skills:
        skill = db.query(Skill).filter(Skill.id == skill_id).first()
        if skill is None:
            continue

        priority = skill_priorities.get(skill_id, PRIORITY_LOW)
        category = skill.category or "default"

        # Get skill state for context
        skill_state = (
            db.query(SkillState)
            .filter(SkillState.user_id == user_id, SkillState.skill_id == skill_id)
            .first()
        )
        has_evidence = skill_state is not None and skill_state.observed_response_count > 0

        # Find available practice questions for this skill
        available_questions = _get_available_questions(db, skill_id)

        is_target_insufficient_skill = (skill_id == target_skill_id and is_target_insufficient)

        if priority == PRIORITY_HIGH:
            # Foundational gap: concept review + guided practice + question practice
            activities.append(_create_activity(
                skill=skill, activity_type=TYPE_CONCEPT_REVIEW,
                priority=priority, category=category, order_index=order_idx,
                is_insufficient_target=False,
            ))
            order_idx += 1

            activities.append(_create_activity(
                skill=skill, activity_type=TYPE_GUIDED_PRACTICE,
                priority=priority, category=category, order_index=order_idx,
                is_insufficient_target=False,
            ))
            order_idx += 1

            for q in available_questions[:3]:  # Up to 3 practice questions
                activities.append(_create_activity(
                    skill=skill, activity_type=TYPE_QUESTION_PRACTICE,
                    priority=priority, category=category, order_index=order_idx,
                    question=q, is_insufficient_target=False,
                ))
                order_idx += 1

        elif priority == PRIORITY_MEDIUM:
            # Target skill / moderate gap: concept review + question practice
            activities.append(_create_activity(
                skill=skill, activity_type=TYPE_CONCEPT_REVIEW,
                priority=priority, category=category, order_index=order_idx,
                is_insufficient_target=is_target_insufficient_skill,
            ))
            order_idx += 1

            for q in available_questions[:2]:  # Up to 2 practice questions
                activities.append(_create_activity(
                    skill=skill, activity_type=TYPE_QUESTION_PRACTICE,
                    priority=priority, category=category, order_index=order_idx,
                    question=q, is_insufficient_target=is_target_insufficient_skill,
                ))
                order_idx += 1

        else:
            # LOW priority: revision only (for adequate prerequisites or adequate target)
            activities.append(_create_activity(
                skill=skill, activity_type=TYPE_REVISION,
                priority=priority, category=category, order_index=order_idx,
                is_insufficient_target=False,
            ))
            order_idx += 1

    # 6. Create and persist plan
    total_duration = sum(a.estimated_duration_minutes for a in activities)

    plan = RemediationPlan(
        user_id=user_id,
        target_skill_id=target_skill_id,
        status=PLAN_NOT_STARTED,
        total_activities=len(activities),
        completed_activities=0,
        estimated_duration_minutes=total_duration,
    )
    db.add(plan)
    db.flush()  # Get plan.id

    for activity in activities:
        activity.plan_id = plan.id
        db.add(activity)

    db.commit()
    db.refresh(plan)
    return plan


def get_user_plans(db: Session, user_id: int) -> List[RemediationPlan]:
    """Retrieve all remediation plans for a user, ordered by newest first."""
    return (
        db.query(RemediationPlan)
        .filter(RemediationPlan.user_id == user_id)
        .order_by(RemediationPlan.created_at.desc())
        .all()
    )


def get_plan(db: Session, plan_id: int, user_id: int) -> RemediationPlan:
    """Retrieve a specific plan with ownership validation."""
    plan = db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).first()
    if plan is None:
        raise ValueError(f"Remediation plan with ID {plan_id} not found")
    if plan.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own plan {plan_id}")
    return plan


def update_activity_status(
    db: Session,
    activity_id: int,
    user_id: int,
    new_status: str,
) -> RemediationActivity:
    """
    Update activity status with ownership and transition validation.

    Valid transitions:
      NOT_STARTED → IN_PROGRESS, COMPLETED, SKIPPED
      IN_PROGRESS → COMPLETED, SKIPPED
      COMPLETED / SKIPPED → terminal (no transition allowed)
      Repeated status update to same status is an idempotent no-op.
    """
    if new_status not in VALID_ACTIVITY_STATUSES:
        raise ValueError(f"Invalid activity status: {new_status}")

    activity = db.query(RemediationActivity).filter(RemediationActivity.id == activity_id).first()
    if activity is None:
        raise ValueError(f"Activity with ID {activity_id} not found")

    # Ownership validation via plan
    plan = db.query(RemediationPlan).filter(RemediationPlan.id == activity.plan_id).first()
    if plan is None or plan.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own this activity's plan")

    # Check for repeated completion / idempotent update (Check 2: does not corrupt progress)
    if activity.status == new_status:
        return activity

    # Validate transition
    _validate_activity_transition(activity.status, new_status)

    now = datetime.now(timezone.utc)
    activity.status = new_status

    if new_status == ACTIVITY_IN_PROGRESS and activity.started_at is None:
        activity.started_at = now
    elif new_status in (ACTIVITY_COMPLETED, ACTIVITY_SKIPPED):
        activity.completed_at = now

    # Update plan progress
    _update_plan_progress(db, plan)

    db.commit()
    db.refresh(activity)
    return activity


def update_plan_status(
    db: Session,
    plan_id: int,
    user_id: int,
    new_status: str,
) -> RemediationPlan:
    """
    Update plan status with ownership validation.

    Valid transitions:
      NOT_STARTED → IN_PROGRESS
      IN_PROGRESS → COMPLETED
      IN_PROGRESS → ABANDONED
      NOT_STARTED → ABANDONED
    """
    if new_status not in VALID_PLAN_STATUSES:
        raise ValueError(f"Invalid plan status: {new_status}")

    plan = get_plan(db, plan_id, user_id)
    _validate_plan_transition(plan.status, new_status)

    plan.status = new_status
    plan.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(plan)
    return plan


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _validate_activity_transition(current: str, target: str) -> None:
    """Validate that the activity status transition is allowed."""
    if current == target:
        return  # Idempotent no-op

    valid_transitions = {
        ACTIVITY_NOT_STARTED: {ACTIVITY_IN_PROGRESS, ACTIVITY_COMPLETED, ACTIVITY_SKIPPED},
        ACTIVITY_IN_PROGRESS: {ACTIVITY_COMPLETED, ACTIVITY_SKIPPED},
        ACTIVITY_COMPLETED: set(),
        ACTIVITY_SKIPPED: set(),
    }
    allowed = valid_transitions.get(current, set())
    if target not in allowed:
        raise ValueError(
            f"Invalid activity status transition: {current} → {target}. "
            f"Allowed from {current}: {allowed or 'none (terminal state)'}."
        )


def _validate_plan_transition(current: str, target: str) -> None:
    """Validate that the plan status transition is allowed."""
    if current == target:
        return  # Idempotent no-op

    valid_transitions = {
        PLAN_NOT_STARTED: {PLAN_IN_PROGRESS, PLAN_ABANDONED},
        PLAN_IN_PROGRESS: {PLAN_COMPLETED, PLAN_ABANDONED},
        PLAN_COMPLETED: set(),
        PLAN_ABANDONED: set(),
    }
    allowed = valid_transitions.get(current, set())
    if target not in allowed:
        raise ValueError(
            f"Invalid plan status transition: {current} → {target}. "
            f"Allowed from {current}: {allowed or 'none (terminal state)'}."
        )


def _update_plan_progress(db: Session, plan: RemediationPlan) -> None:
    """
    Recount completed activities and update plan progress.
    Check 2 Enforcement:
      - SKIPPED activities do NOT count as completed.
      - Progress percentage uses completed activities only.
      - A plan is NOT automatically marked COMPLETED if any activity is skipped or incomplete.
    """
    db.flush()
    # Count strictly completed activities (excluding SKIPPED)
    completed = (
        db.query(RemediationActivity)
        .filter(
            RemediationActivity.plan_id == plan.id,
            RemediationActivity.status == ACTIVITY_COMPLETED,
        )
        .count()
    )
    plan.completed_activities = completed

    in_progress = (
        db.query(RemediationActivity)
        .filter(
            RemediationActivity.plan_id == plan.id,
            RemediationActivity.status == ACTIVITY_IN_PROGRESS,
        )
        .count()
    )

    # Count any activity that is not strictly COMPLETED
    non_completed = (
        db.query(RemediationActivity)
        .filter(
            RemediationActivity.plan_id == plan.id,
            RemediationActivity.status != ACTIVITY_COMPLETED,
        )
        .count()
    )

    # Auto-transition plan status:
    # A plan is ONLY marked COMPLETED if every single activity is COMPLETED (none skipped, none incomplete)
    if non_completed == 0 and plan.total_activities > 0:
        plan.status = PLAN_COMPLETED
    elif (completed > 0 or in_progress > 0) and plan.status == PLAN_NOT_STARTED:
        plan.status = PLAN_IN_PROGRESS

    plan.updated_at = datetime.now(timezone.utc)
    db.flush()


def _order_skills_by_dependency(
    db: Session,
    skill_ids: List[int],
    priorities: Dict[int, str],
) -> List[int]:
    """
    Order skill IDs respecting the strict prerequisite dependency graph.
    Prerequisites come before their dependents. Within the same topological
    level, higher-priority skills come first.
    """
    if not skill_ids:
        return []

    # Get strict prerequisite edges among the relevant skills
    all_edges = skill_dependency_service.get_all_dependencies(db, strict_only=True)

    skill_set = set(skill_ids)
    # Build adjacency among relevant skills only
    adj: Dict[int, List[int]] = defaultdict(list)
    in_degree: Dict[int, int] = {sid: 0 for sid in skill_ids}

    for e in all_edges:
        if e.prerequisite_skill_id in skill_set and e.dependent_skill_id in skill_set:
            adj[e.prerequisite_skill_id].append(e.dependent_skill_id)
            in_degree[e.dependent_skill_id] = in_degree.get(e.dependent_skill_id, 0) + 1

    # Modified Kahn's algorithm with priority tie-breaking
    queue = sorted(
        [sid for sid in skill_ids if in_degree.get(sid, 0) == 0],
        key=lambda s: (PRIORITY_ORDER.get(priorities.get(s, PRIORITY_LOW), 2), s),
    )
    result: List[int] = []

    while queue:
        curr = queue.pop(0)
        result.append(curr)
        for dep in adj.get(curr, []):
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                queue.append(dep)
        queue.sort(key=lambda s: (PRIORITY_ORDER.get(priorities.get(s, PRIORITY_LOW), 2), s))

    # Add any remaining skills not in the DAG (isolated nodes)
    for sid in skill_ids:
        if sid not in result:
            result.append(sid)

    return result


def _get_available_questions(db: Session, skill_id: int) -> List[Question]:
    """Get available practice questions for a skill, ordered by difficulty."""
    difficulty_order = {"easy": 0, "medium": 1, "hard": 2}

    question_skills = (
        db.query(QuestionSkill)
        .filter(QuestionSkill.skill_id == skill_id)
        .all()
    )
    if not question_skills:
        return []

    question_ids = [qs.question_id for qs in question_skills]
    questions = (
        db.query(Question)
        .filter(Question.id.in_(question_ids))
        .all()
    )

    # Sort: easy → medium → hard
    questions.sort(key=lambda q: difficulty_order.get(q.difficulty, 1))
    return questions


def _create_activity(
    skill: Skill,
    activity_type: str,
    priority: str,
    category: str,
    order_index: int,
    question: Optional[Question] = None,
    is_insufficient_target: bool = False,
) -> RemediationActivity:
    """Create a remediation activity with deterministic topic and description."""
    duration_map = {
        TYPE_CONCEPT_REVIEW: 20,
        TYPE_GUIDED_PRACTICE: 30,
        TYPE_QUESTION_PRACTICE: 10,
        TYPE_REVISION: 10,
    }

    if is_insufficient_target:
        # Check 1: Do not describe as confirmed weak. Baseline diagnostic assessment is needed.
        if activity_type == TYPE_CONCEPT_REVIEW:
            title = f"Diagnostic Baseline: {skill.name}"
            topic = f"{skill.name} baseline evaluation"
            description = (
                f"Target skill '{skill.name}' currently has insufficient verified evidence to confirm a technical deficiency. "
                "Review foundational principles and complete practice questions to establish a verified baseline assessment."
            )
        elif activity_type == TYPE_QUESTION_PRACTICE:
            q_label = f" (Q#{question.id})" if question else ""
            title = f"Baseline Practice Question: {skill.name}{q_label}"
            topic = f"{skill.name} baseline evaluation"
            description = (
                f"Answer baseline practice question on '{skill.name}' to provide response evidence "
                "for the Dynamic Skill Twin and calibrate future remediation."
            )
        else:
            title = f"Baseline Practice: {skill.name}"
            topic = f"{skill.name} baseline evaluation"
            description = f"Baseline diagnostic practice for {skill.name} to establish evidence."
    else:
        if activity_type == TYPE_CONCEPT_REVIEW:
            templates = CONCEPT_REVIEW_TEMPLATES
            title = f"Review: {skill.name} Fundamentals"
            topic = f"{skill.name} core concepts"
        elif activity_type == TYPE_GUIDED_PRACTICE:
            templates = GUIDED_PRACTICE_TEMPLATES
            title = f"Guided Practice: {skill.name}"
            topic = f"{skill.name} hands-on exercise"
        elif activity_type == TYPE_QUESTION_PRACTICE:
            q_label = f" (Q#{question.id})" if question else ""
            title = f"Practice Question: {skill.name}{q_label}"
            topic = f"{skill.name} practice"
            templates = {"default": f"Answer a practice question on {{skill_name}}."}
        else:  # TYPE_REVISION
            title = f"Revision: {skill.name}"
            topic = f"{skill.name} review"
            templates = {"default": "Quick revision of {skill_name} to reinforce existing knowledge."}

        description = templates.get(category, templates["default"]).format(skill_name=skill.name)

    return RemediationActivity(
        skill_id=skill.id,
        activity_type=activity_type,
        title=title,
        topic=topic,
        description=description,
        priority=priority,
        estimated_duration_minutes=duration_map.get(activity_type, 15),
        status=ACTIVITY_NOT_STARTED,
        order_index=order_index,
        question_id=question.id if question else None,
    )


def calculate_plan_progress(plan: RemediationPlan) -> float:
    """Calculate progress percentage for a plan."""
    if plan.total_activities == 0:
        return 0.0
    return round((plan.completed_activities / plan.total_activities) * 100, 1)
