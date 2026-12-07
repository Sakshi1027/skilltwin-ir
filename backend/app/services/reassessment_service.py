"""
app/services/reassessment_service.py  —  Phase 11

Reassessment & Progress Tracking Engine.

Responsibilities:
  1. Generate post-remediation reassessment session from an eligible remediation plan.
  2. Snapshot pre-remediation baseline Skill Twin states immutably.
  3. Select balanced, deduplicated practice questions targeting the addressed skills.
  4. Submit responses, evaluate server-side, and trigger idempotent Skill Twin updates.
  5. Close assessment, compute Before-and-After comparison, and evaluate improvement.
  6. Maintain historical attempts per plan.
"""

from typing import List, Optional, Dict, Tuple, Set, Any
from datetime import datetime, timezone
import random

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.assessment import AssessmentSession
from app.models.response import Response
from app.models.remediation import (
    RemediationPlan, RemediationActivity,
    PLAN_COMPLETED, PLAN_IN_PROGRESS, PLAN_NOT_STARTED,
)
from app.models.reassessment import (
    ReassessmentAttempt,
    REASSESSMENT_IN_PROGRESS, REASSESSMENT_COMPLETED, REASSESSMENT_ABANDONED,
    COMPARISON_PENDING, COMPARISON_ESTIMATED_IMPROVEMENT,
    COMPARISON_NO_CLEAR_CHANGE, COMPARISON_POSSIBLE_DECLINE,
    COMPARISON_INSUFFICIENT_EVIDENCE,
)
from app.services import root_cause_service, skill_twin_service, assessment_service
from app.schemas.question import QuestionPractice
from app.schemas.response import ResponseCreate
from app.schemas.reassessment import (
    BaselineSkillMetric, SkillComparisonResult,
    ReassessmentComparisonReport,
)

# Threshold for estimated improvement / decline
DELTA_IMPROVEMENT_THRESHOLD = 0.05
DELTA_DECLINE_THRESHOLD = -0.05
MIN_REASSESSMENT_RESPONSES_PER_SKILL = 1


# ---------------------------------------------------------------------------
# Reassessment Generation
# ---------------------------------------------------------------------------

def start_reassessment(
    db: Session,
    plan_id: int,
    user_id: int,
    target_question_count: int = 10,
) -> Tuple[ReassessmentAttempt, List[Question]]:
    """
    Generate a new post-remediation reassessment attempt for a remediation plan.

    Validation:
      - User exists and owns the plan.
      - Plan has started / progressed (not completely unstarted).
      - Relevant questions exist in question bank.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User with ID {user_id} not found")

    plan = db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).first()
    if plan is None:
        raise ValueError(f"Remediation plan with ID {plan_id} not found")
    if plan.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own plan {plan_id}")

    # Check eligibility: plan must have had some progress or be completed
    if plan.completed_activities == 0 and plan.status == PLAN_NOT_STARTED:
        raise ValueError(
            "Remediation plan has not been started. "
            "Complete remediation activities before attempting reassessment."
        )

    # 1. Identify skills addressed by this remediation plan
    addressed_skill_ids: Set[int] = {plan.target_skill_id}
    for act in plan.activities:
        addressed_skill_ids.add(act.skill_id)

    skill_ids_list = sorted(list(addressed_skill_ids))

    # 2. Immutable Pre-Remediation Baseline Snapshot
    baseline_snapshot: Dict[str, Any] = {}
    for sid in skill_ids_list:
        skill = db.query(Skill).filter(Skill.id == sid).first()
        state = (
            db.query(SkillState)
            .filter(SkillState.user_id == user_id, SkillState.skill_id == sid)
            .first()
        )
        obs = state.observed_response_count if state else 0
        alpha = float(state.alpha) if state else 2.0
        beta = float(state.beta) if state else 2.0
        k_est = float(state.knowledge_estimate) if (state and obs > 0) else None
        unc = float(state.uncertainty) if (state and obs > 0) else None

        correct_count, incorrect_count = root_cause_service.get_skill_response_counts(db, user_id, sid)
        evidence_status = "AVAILABLE" if (obs >= 3 and unc is not None and unc <= 0.20) else "INSUFFICIENT_EVIDENCE"

        baseline_snapshot[str(sid)] = {
            "skill_id": sid,
            "skill_name": skill.name if skill else f"Skill {sid}",
            "skill_category": skill.category if skill else None,
            "alpha": round(alpha, 2),
            "beta": round(beta, 2),
            "knowledge_estimate": round(k_est, 4) if k_est is not None else None,
            "uncertainty": round(unc, 4) if unc is not None else None,
            "observed_response_count": obs,
            "correct_count": correct_count,
            "incorrect_count": incorrect_count,
            "evidence_status": evidence_status,
        }

    # 3. Select Balanced, Deduplicated Questions
    selected_questions = _select_reassessment_questions(
        db=db,
        user_id=user_id,
        skill_ids=skill_ids_list,
        target_count=target_question_count,
    )

    if not selected_questions:
        raise ValueError(
            "No suitable questions found in the question bank for the skills in this plan."
        )

    selected_question_ids = [q.id for q in selected_questions]

    # 4. Create AssessmentSession
    assessment_session = AssessmentSession(
        user_id=user_id,
        role_id=None,
        assessment_type="reassessment",
        question_ids=selected_question_ids,
        status="in_progress",
        started_at=datetime.now(timezone.utc),
    )
    db.add(assessment_session)
    db.flush()

    # 5. Determine attempt number for this plan
    existing_count = (
        db.query(ReassessmentAttempt)
        .filter(
            ReassessmentAttempt.user_id == user_id,
            ReassessmentAttempt.remediation_plan_id == plan_id,
        )
        .count()
    )
    attempt_number = existing_count + 1

    # 6. Create ReassessmentAttempt
    attempt = ReassessmentAttempt(
        user_id=user_id,
        remediation_plan_id=plan_id,
        assessment_session_id=assessment_session.id,
        target_skill_id=plan.target_skill_id,
        attempt_number=attempt_number,
        baseline_snapshot=baseline_snapshot,
        question_ids=selected_question_ids,
        status=REASSESSMENT_IN_PROGRESS,
        overall_comparison_status=COMPARISON_PENDING,
        created_at=datetime.now(timezone.utc),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return attempt, selected_questions


def _select_reassessment_questions(
    db: Session,
    user_id: int,
    skill_ids: List[int],
    target_count: int,
) -> List[Question]:
    """
    Select deduplicated questions from the question bank matching the addressed skills.
    Avoids questions previously answered by the student wherever suitable alternatives exist.
    Balances difficulty levels (easy, medium, hard).
    """
    # 1. Find all question IDs already answered by this student across all previous sessions
    answered_q_ids = set(
        qid[0] for qid in (
            db.query(Response.question_id)
            .join(AssessmentSession, Response.assessment_session_id == AssessmentSession.id)
            .filter(AssessmentSession.user_id == user_id, Response.is_answered == True)
            .all()
        )
    )

    # 2. Query available questions mapped to the addressed skills
    question_skills = (
        db.query(QuestionSkill)
        .filter(QuestionSkill.skill_id.in_(skill_ids))
        .all()
    )
    candidate_q_ids = list(set(qs.question_id for qs in question_skills))
    if not candidate_q_ids:
        return []

    all_candidates = (
        db.query(Question)
        .filter(Question.id.in_(candidate_q_ids))
        .all()
    )

    # Separate unattempted vs previously attempted
    unattempted = [q for q in all_candidates if q.id not in answered_q_ids]
    attempted = [q for q in all_candidates if q.id in answered_q_ids]

    # Prefer unattempted; fill with attempted if pool is small
    primary_pool = unattempted if len(unattempted) >= target_count else (unattempted + attempted)

    # Group by difficulty
    easy_qs = [q for q in primary_pool if q.difficulty == "easy"]
    medium_qs = [q for q in primary_pool if q.difficulty == "medium"]
    hard_qs = [q for q in primary_pool if q.difficulty == "hard"]

    # Deterministic / stable selection
    easy_qs.sort(key=lambda q: q.id)
    medium_qs.sort(key=lambda q: q.id)
    hard_qs.sort(key=lambda q: q.id)

    selected: List[Question] = []
    seen_ids: Set[int] = set()

    def add_q(q: Question):
        if q.id not in seen_ids and len(selected) < target_count:
            seen_ids.add(q.id)
            selected.append(q)

    # Balanced allocation target: ~30% easy, ~50% medium, ~20% hard
    easy_target = max(1, int(round(target_count * 0.3)))
    medium_target = max(1, int(round(target_count * 0.5)))
    hard_target = max(1, target_count - easy_target - medium_target)

    for q in easy_qs[:easy_target]:
        add_q(q)
    for q in medium_qs[:medium_target]:
        add_q(q)
    for q in hard_qs[:hard_target]:
        add_q(q)

    # Fill any remaining slots from any difficulty in candidate pool
    for q in primary_pool:
        add_q(q)

    return selected


# ---------------------------------------------------------------------------
# Reassessment Retrieval & Submission
# ---------------------------------------------------------------------------

def get_reassessment(
    db: Session,
    reassessment_id: int,
    user_id: int,
) -> Tuple[ReassessmentAttempt, List[Question], List[Response]]:
    """Retrieve reassessment attempt, questions, and submitted responses with ownership validation."""
    attempt = db.query(ReassessmentAttempt).filter(ReassessmentAttempt.id == reassessment_id).first()
    if attempt is None:
        raise ValueError(f"Reassessment with ID {reassessment_id} not found")
    if attempt.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own reassessment {reassessment_id}")

    # Fetch responses submitted so far
    responses = (
        db.query(Response)
        .filter(Response.assessment_session_id == attempt.assessment_session_id)
        .order_by(Response.id.asc())
        .all()
    )

    # Fetch the persisted questions for this reassessment (legacy fallback for read-only)
    if attempt.question_ids:
        q_rows = db.query(Question).filter(Question.id.in_(attempt.question_ids)).all()
        q_map = {q.id: q for q in q_rows}
        questions = [q_map[qid] for qid in attempt.question_ids if qid in q_map]
    else:
        addressed_skill_ids = [int(sid) for sid in attempt.baseline_snapshot.keys()]
        questions = _select_reassessment_questions(
            db=db,
            user_id=user_id,
            skill_ids=addressed_skill_ids,
            target_count=10,
        )

    return attempt, questions, responses


def submit_reassessment_response(
    db: Session,
    reassessment_id: int,
    user_id: int,
    question_id: int,
    answer_text: Optional[str] = None,
    response_time_seconds: int = 10,
    is_answered: Optional[bool] = None,
) -> Response:
    """
    Submit and evaluate a reassessment response.

    Guarantees:
      - Validates ownership.
      - Enforces that reassessment is IN_PROGRESS.
      - Idempotent: duplicate submissions for the same question return existing response.
      - Server-side answer evaluation.
      - Atomic Skill Twin update (only for answered, eligible responses).
    """
    attempt = db.query(ReassessmentAttempt).filter(ReassessmentAttempt.id == reassessment_id).first()
    if attempt is None:
        raise ValueError(f"Reassessment with ID {reassessment_id} not found")
    if attempt.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own reassessment {reassessment_id}")
    if attempt.status != REASSESSMENT_IN_PROGRESS:
        raise ValueError(f"Cannot submit response to a reassessment with status '{attempt.status}'")

    question = db.query(Question).filter(Question.id == question_id).first()
    if question is None:
        raise ValueError(f"Question with ID {question_id} not found")

    if not attempt.question_ids or question_id not in attempt.question_ids:
        raise ValueError(
            f"Question {question_id} was not selected for reassessment {reassessment_id}."
        )

    # Check if already answered for this session
    existing = (
        db.query(Response)
        .filter(
            Response.assessment_session_id == attempt.assessment_session_id,
            Response.question_id == question_id,
        )
        .first()
    )
    if existing is not None:
        raise ValueError(f"Question {question_id} has already been answered for this reassessment session.")

    # Determine is_answered
    if is_answered is None:
        is_answered = (answer_text is not None and answer_text.strip() != "")

    # Server-side correctness evaluation
    is_correct = False
    if is_answered and question.correct_answer and answer_text:
        is_correct = (answer_text.strip().lower() == question.correct_answer.strip().lower())
    elif not is_answered:
        is_correct = None

    resp_in = ResponseCreate(
        question_id=question_id,
        answer_text=answer_text,
        is_correct=is_correct,
        is_answered=is_answered,
        response_time_seconds=response_time_seconds,
        attempts=1,
        hints_used=0,
    )

    # Use assessment_service.create_response which handles response insertion and Skill Twin update atomically
    db_resp = assessment_service.create_response(
        db=db,
        assessment_id=attempt.assessment_session_id,
        response=resp_in,
    )
    return db_resp


# ---------------------------------------------------------------------------
# Reassessment Completion & Comparison
# ---------------------------------------------------------------------------

def complete_reassessment(
    db: Session,
    reassessment_id: int,
    user_id: int,
) -> ReassessmentAttempt:
    """
    Complete the reassessment and compute the Before-and-After comparison report.

    Computes:
      - Skill-by-skill baseline vs current Skill Twin posterior parameters.
      - Delta K (knowledge estimate difference).
      - Reassessment question performance.
      - Classification: ESTIMATED_IMPROVEMENT, NO_CLEAR_CHANGE, POSSIBLE_DECLINE, INSUFFICIENT_COMPARISON_EVIDENCE.
    """
    attempt = db.query(ReassessmentAttempt).filter(ReassessmentAttempt.id == reassessment_id).first()
    if attempt is None:
        raise ValueError(f"Reassessment with ID {reassessment_id} not found")
    if attempt.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own reassessment {reassessment_id}")

    if attempt.status == REASSESSMENT_COMPLETED:
        return attempt  # already completed, return existing results

    now = datetime.now(timezone.utc)

    # Mark AssessmentSession complete
    session = db.query(AssessmentSession).filter(AssessmentSession.id == attempt.assessment_session_id).first()
    if session:
        session.status = "completed"
        session.completed_at = now

    attempt.status = REASSESSMENT_COMPLETED
    attempt.completed_at = now

    # Fetch all responses recorded during this reassessment session
    session_responses = (
        db.query(Response)
        .filter(Response.assessment_session_id == attempt.assessment_session_id)
        .all()
    )

    # Map responses to skills
    responses_by_skill: Dict[int, List[Response]] = {int(sid): [] for sid in attempt.baseline_snapshot.keys()}
    for r in session_responses:
        q_skills = db.query(QuestionSkill).filter(QuestionSkill.question_id == r.question_id).all()
        for qs in q_skills:
            if qs.skill_id in responses_by_skill:
                responses_by_skill[qs.skill_id].append(r)

    # Evaluate Before-and-After per skill
    skills_results: List[Dict[str, Any]] = []
    has_improvement = False
    has_decline = False
    all_insufficient = True

    for sid_str, baseline in attempt.baseline_snapshot.items():
        sid = int(sid_str)
        skill = db.query(Skill).filter(Skill.id == sid).first()
        state = (
            db.query(SkillState)
            .filter(SkillState.user_id == user_id, SkillState.skill_id == sid)
            .first()
        )

        b_est = baseline.get("knowledge_estimate")
        b_unc = baseline.get("uncertainty")
        b_obs = baseline.get("observed_response_count", 0)
        b_status = baseline.get("evidence_status", "AVAILABLE")

        curr_obs = state.observed_response_count if state else 0
        curr_est = float(state.knowledge_estimate) if (state and curr_obs > 0) else None
        curr_unc = float(state.uncertainty) if (state and curr_obs > 0) else None

        # Reassessment-specific performance for this skill
        skill_resps = responses_by_skill.get(sid, [])
        q_asked = len(skill_resps)
        q_correct = sum(1 for r in skill_resps if r.is_correct is True and r.is_answered is True)
        q_incorrect = sum(1 for r in skill_resps if r.is_correct is False and r.is_answered is True)
        q_unanswered = sum(1 for r in skill_resps if r.is_answered is False)

        delta_k = round(curr_est - b_est, 4) if (curr_est is not None and b_est is not None) else None
        delta_unc = round(curr_unc - b_unc, 4) if (curr_unc is not None and b_unc is not None) else None

        # Determine status
        if b_status == "INSUFFICIENT_EVIDENCE" or b_est is None or curr_est is None:
            comp_status = COMPARISON_INSUFFICIENT_EVIDENCE
            interpretation = (
                f"Baseline evidence for '{skill.name if skill else sid}' was insufficient ({b_obs} prior responses). "
                "Reassessment provided new baseline responses, but reliable before-and-after change cannot be measured."
            )
        elif delta_k is not None and delta_k >= DELTA_IMPROVEMENT_THRESHOLD:
            comp_status = COMPARISON_ESTIMATED_IMPROVEMENT
            interpretation = (
                f"Observed estimate increased by +{delta_k * 100:.1f}% ({b_est * 100:.1f}% → {curr_est * 100:.1f}%), "
                f"exceeding the prototype improvement threshold (+{DELTA_IMPROVEMENT_THRESHOLD * 100:.1f}%)."
            )
            has_improvement = True
            all_insufficient = False
        elif delta_k is not None and delta_k <= DELTA_DECLINE_THRESHOLD:
            comp_status = COMPARISON_POSSIBLE_DECLINE
            interpretation = (
                f"Observed estimate declined by {delta_k * 100:.1f}% ({b_est * 100:.1f}% → {curr_est * 100:.1f}%). "
                "Additional practice or foundational review is recommended."
            )
            has_decline = True
            all_insufficient = False
        else:
            comp_status = COMPARISON_NO_CLEAR_CHANGE
            diff_str = f"{delta_k * 100:+.1f}%" if delta_k is not None else "0.0%"
            interpretation = (
                f"Estimate remained stable ({diff_str} change, {b_est * 100:.1f}% → {curr_est * 100:.1f}%). "
                "Change is within normal Bayesian posterior variation."
            )
            all_insufficient = False

        skills_results.append({
            "skill_id": sid,
            "skill_name": skill.name if skill else f"Skill {sid}",
            "skill_category": skill.category if skill else None,
            "baseline_estimate": b_est,
            "post_estimate": curr_est,
            "baseline_uncertainty": b_unc,
            "post_uncertainty": curr_unc,
            "baseline_responses": b_obs,
            "post_responses": curr_obs,
            "reassessment_questions": q_asked,
            "reassessment_correct": q_correct,
            "reassessment_incorrect": q_incorrect,
            "reassessment_unanswered": q_unanswered,
            "delta_knowledge_estimate": delta_k,
            "delta_uncertainty": delta_unc,
            "comparison_status": comp_status,
            "interpretation": interpretation,
        })

    # Overall outcome
    if has_improvement and not has_decline:
        overall_status = COMPARISON_ESTIMATED_IMPROVEMENT
        summary = (
            "Reassessment indicates estimated improvement across evaluated skills. "
            "Bayesian knowledge estimates increased following personalized remediation."
        )
    elif has_decline:
        overall_status = COMPARISON_POSSIBLE_DECLINE
        summary = (
            "Performance decline detected on one or more evaluated skills during reassessment. "
            "Review foundational prerequisite topics and attempt additional practice."
        )
    elif all_insufficient:
        overall_status = COMPARISON_INSUFFICIENT_EVIDENCE
        summary = (
            "Baseline data was insufficient across evaluated skills. Reassessment established baseline response "
            "evidence, but direct before-and-after change metrics are unavailable."
        )
    else:
        overall_status = COMPARISON_NO_CLEAR_CHANGE
        summary = (
            "Performance remained steady during reassessment. No acute decline or significant estimated "
            "improvement was observed under the Bayesian model."
        )

    attempt.overall_comparison_status = overall_status
    attempt.results_summary = {
        "overall_status": overall_status,
        "overall_summary": summary,
        "skills_evaluated": skills_results,
    }

    db.commit()
    db.refresh(attempt)
    return attempt


# ---------------------------------------------------------------------------
# History and Reporting
# ---------------------------------------------------------------------------

def get_reassessment_history(db: Session, user_id: int) -> List[ReassessmentAttempt]:
    """Retrieve all reassessment attempts for a student, ordered newest first."""
    return (
        db.query(ReassessmentAttempt)
        .filter(ReassessmentAttempt.user_id == user_id)
        .order_by(ReassessmentAttempt.created_at.desc())
        .all()
    )


def get_comparison_report(
    db: Session,
    reassessment_id: int,
    user_id: int,
) -> ReassessmentComparisonReport:
    """Retrieve structured before-and-after comparison report."""
    attempt = db.query(ReassessmentAttempt).filter(ReassessmentAttempt.id == reassessment_id).first()
    if attempt is None:
        raise ValueError(f"Reassessment with ID {reassessment_id} not found")
    if attempt.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own reassessment {reassessment_id}")

    target_skill = attempt.target_skill
    results = attempt.results_summary or {}
    skills_data = results.get("skills_evaluated", [])

    skill_comparisons = [
        SkillComparisonResult(**sd) for sd in skills_data
    ]

    return ReassessmentComparisonReport(
        attempt_id=attempt.id,
        user_id=attempt.user_id,
        plan_id=attempt.remediation_plan_id,
        target_skill_id=attempt.target_skill_id,
        target_skill_name=target_skill.name if target_skill else f"Skill {attempt.target_skill_id}",
        attempt_number=attempt.attempt_number,
        overall_comparison_status=attempt.overall_comparison_status,
        overall_summary=results.get("overall_summary", "Reassessment in progress."),
        skills_evaluated=skill_comparisons,
        created_at=attempt.created_at,
        completed_at=attempt.completed_at,
    )
