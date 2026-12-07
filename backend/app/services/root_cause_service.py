"""
app/services/root_cause_service.py

Phase 9 — Explainable Root Cause Analysis (RCA) Service.

Engine Principles:
  1. Evidence-Based Hypotheses:
     A prerequisite relationship indicates structural dependency, not confirmed causation.
     Findings are reported as possible contributing foundational gaps.
  2. Strict Prerequisite Boundary:
     Only STRICT_PREREQUISITE ancestor edges are traversed. RECOMMENDED_FOUNDATION
     and RELATED_SKILL edges are explicitly excluded.
  3. No Mutation:
     Bayesian posterior parameters (alpha, beta) and graph structures are never altered.
  4. Response Grounding:
     Only answered responses (is_answered == True) are evaluated. Skipped questions
     and resume detections are never counted as incorrect or as performance evidence.
"""

from typing import List, Dict, Set, Optional, Tuple, Any
from collections import defaultdict, deque
from sqlalchemy.orm import Session

from app.models.skill import Skill
from app.models.user import User
from app.models.skill_state import SkillState
from app.models.response import Response
from app.models.assessment import AssessmentSession
from app.models.question_skill import QuestionSkill
from app.services import skill_dependency_service
from app.schemas.root_cause import (
    RcaThresholds,
    PathNode,
    SkillEvidence,
    FoundationalGapCandidate,
    PrerequisiteEvaluation,
    RootCauseAnalysisResponse,
)

# Centralized configurable default heuristics (initial prototype engineering thresholds)
DEFAULT_MIN_RESPONSES = 3
DEFAULT_LOW_KNOWLEDGE_THRESHOLD = 0.45
DEFAULT_ADEQUATE_KNOWLEDGE_THRESHOLD = 0.65
DEFAULT_MAX_UNCERTAINTY = 0.20

# Classification status constants
STATUS_LOW_OBSERVED_PERFORMANCE = "LOW_OBSERVED_PERFORMANCE"
STATUS_ADEQUATE_OBSERVED_PERFORMANCE = "ADEQUATE_OBSERVED_PERFORMANCE"
STATUS_MODERATE_OBSERVED_PERFORMANCE = "MODERATE_OBSERVED_PERFORMANCE"
STATUS_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
STATUS_HIGH_UNCERTAINTY = "HIGH_UNCERTAINTY"

# Prerequisite specific classifications
PREREQ_POSSIBLE_FOUNDATIONAL_GAP = "POSSIBLE_FOUNDATIONAL_GAP"
PREREQ_ADEQUATE_PREREQUISITE = "ADEQUATE_PREREQUISITE"
PREREQ_MODERATE_PREREQUISITE = "MODERATE_PREREQUISITE"
PREREQ_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
PREREQ_HIGH_UNCERTAINTY = "HIGH_UNCERTAINTY"

# Overall analysis status
OVERALL_ANALYSIS_AVAILABLE = "ANALYSIS_AVAILABLE"
OVERALL_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
OVERALL_NO_FOUNDATIONAL_GAP = "NO_FOUNDATIONAL_GAP_IDENTIFIED"


def get_skill_response_counts(db: Session, user_id: int, skill_id: int) -> Tuple[int, int]:
    """
    Retrieve genuine correct and incorrect response counts for a student on a specific skill.
    Excludes skipped questions (is_answered == False).
    """
    responses = (
        db.query(Response)
        .join(AssessmentSession, Response.assessment_session_id == AssessmentSession.id)
        .join(QuestionSkill, Response.question_id == QuestionSkill.question_id)
        .filter(
            AssessmentSession.user_id == user_id,
            QuestionSkill.skill_id == skill_id,
            Response.is_answered == True,
        )
        .all()
    )

    seen_response_ids: Set[int] = set()
    correct_count = 0
    incorrect_count = 0

    for r in responses:
        if r.id not in seen_response_ids:
            seen_response_ids.add(r.id)
            if r.is_correct is True:
                correct_count += 1
            elif r.is_correct is False:
                incorrect_count += 1

    return correct_count, incorrect_count


def classify_skill_performance(
    observed_response_count: int,
    knowledge_estimate: Optional[float],
    uncertainty: Optional[float],
    thresholds: RcaThresholds,
) -> Tuple[str, str]:
    """
    Classify a skill based on observed evidence count, Bayesian posterior estimate, and uncertainty.
    Returns (classification, note).
    """
    if observed_response_count < thresholds.min_responses or knowledge_estimate is None or uncertainty is None:
        return (
            STATUS_INSUFFICIENT_EVIDENCE,
            f"Insufficient verified evidence ({observed_response_count} responses < {thresholds.min_responses} required). "
            "Skill cannot be confidently evaluated.",
        )

    if uncertainty > thresholds.max_uncertainty:
        return (
            STATUS_HIGH_UNCERTAINTY,
            f"Observed response count ({observed_response_count}) exists, but Bayesian uncertainty "
            f"(±{uncertainty * 100:.1f}%) exceeds maximum tolerance ({thresholds.max_uncertainty * 100:.1f}%). "
            "Additional practice responses are needed before drawing conclusions.",
        )

    if knowledge_estimate < thresholds.low_knowledge_threshold:
        return (
            STATUS_LOW_OBSERVED_PERFORMANCE,
            f"Observed Bayesian estimate ({knowledge_estimate * 100:.1f}%) is below the low-performance threshold "
            f"({thresholds.low_knowledge_threshold * 100:.1f}%). Evidence indicates a potential technical deficiency.",
        )

    if knowledge_estimate >= thresholds.adequate_knowledge_threshold:
        return (
            STATUS_ADEQUATE_OBSERVED_PERFORMANCE,
            f"Observed Bayesian estimate ({knowledge_estimate * 100:.1f}%) meets or exceeds adequate performance "
            f"threshold ({thresholds.adequate_knowledge_threshold * 100:.1f}%).",
        )

    return (
        STATUS_MODERATE_OBSERVED_PERFORMANCE,
        f"Observed Bayesian estimate ({knowledge_estimate * 100:.1f}%) is intermediate "
        f"({thresholds.low_knowledge_threshold * 100:.1f}%–{thresholds.adequate_knowledge_threshold * 100:.1f}%).",
    )


def find_strict_prerequisite_path(
    db: Session,
    ancestor_id: int,
    target_id: int,
) -> Tuple[List[PathNode], str]:
    """
    Reconstruct the exact directed path of STRICT_PREREQUISITE edges from ancestor_id to target_id.
    Returns (path_nodes, path_string).
    """
    strict_edges = skill_dependency_service.get_all_dependencies(db, strict_only=True)
    adj: Dict[int, List[int]] = defaultdict(list)
    for e in strict_edges:
        adj[e.prerequisite_skill_id].append(e.dependent_skill_id)

    queue = deque([[ancestor_id]])
    visited = {ancestor_id}
    found_path_ids: Optional[List[int]] = None

    while queue:
        path = queue.popleft()
        curr = path[-1]
        if curr == target_id:
            found_path_ids = path
            break
        for nxt in adj.get(curr, []):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(path + [nxt])

    if not found_path_ids:
        # Fallback to direct pair if connected
        found_path_ids = [ancestor_id, target_id]

    skills = db.query(Skill).filter(Skill.id.in_(found_path_ids)).all()
    skill_map = {s.id: s.name for s in skills}

    path_nodes = [
        PathNode(skill_id=sid, skill_name=skill_map.get(sid, f"Skill {sid}"))
        for sid in found_path_ids
    ]
    path_string = " → ".join(node.skill_name for node in path_nodes)

    return path_nodes, path_string


def run_root_cause_analysis(
    db: Session,
    user_id: int,
    target_skill_id: int,
    thresholds: Optional[RcaThresholds] = None,
) -> RootCauseAnalysisResponse:
    """
    Execute Root Cause Analysis for a given user and target skill.
    
    Step 1: Retrieve student's Skill Twin state for target skill.
    Step 2: Determine if sufficient evidence exists.
    Step 3: Retrieve only STRICT_PREREQUISITE ancestors.
    Step 4: Retrieve student's Skill Twin evidence for each prerequisite.
    Step 5: Evaluate each prerequisite independently.
    Step 6: Identify possible contributing foundational gaps.
    Step 7: Return explainable report with supporting evidence and prerequisite paths.
    """
    if thresholds is None:
        thresholds = RcaThresholds()

    # Verify user exists
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User with ID {user_id} not found")

    # Verify target skill exists
    target_skill = db.query(Skill).filter(Skill.id == target_skill_id).first()
    if target_skill is None:
        raise ValueError(f"Target skill with ID {target_skill_id} not found")

    # 1. Retrieve Target Skill Twin State
    target_state = (
        db.query(SkillState)
        .filter(SkillState.user_id == user_id, SkillState.skill_id == target_skill_id)
        .first()
    )

    t_obs = target_state.observed_response_count if target_state else 0
    t_alpha = float(target_state.alpha) if target_state else 2.0
    t_beta = float(target_state.beta) if target_state else 2.0
    t_k_est = float(target_state.knowledge_estimate) if (target_state and t_obs > 0) else None
    t_unc = float(target_state.uncertainty) if (target_state and t_obs > 0) else None

    t_correct, t_incorrect = get_skill_response_counts(db, user_id, target_skill_id)

    target_class, target_note = classify_skill_performance(
        observed_response_count=t_obs,
        knowledge_estimate=t_k_est,
        uncertainty=t_unc,
        thresholds=thresholds,
    )

    target_evidence = SkillEvidence(
        skill_id=target_skill.id,
        skill_name=target_skill.name,
        category=target_skill.category,
        alpha=t_alpha,
        beta=t_beta,
        knowledge_estimate=round(t_k_est, 4) if t_k_est is not None else None,
        uncertainty=round(t_unc, 4) if t_unc is not None else None,
        observed_response_count=t_obs,
        correct_count=t_correct,
        incorrect_count=t_incorrect,
        classification=target_class,
        status_note=target_note,
    )

    # 2. Retrieve only STRICT_PREREQUISITE ancestors
    strict_ancestors = skill_dependency_service.get_ancestors(
        db, skill_id=target_skill_id, strict_only=True
    )

    # 3. Fetch Skill Twin states for all strict ancestors
    ancestor_ids = [a.id for a in strict_ancestors]
    ancestor_states = (
        db.query(SkillState)
        .filter(SkillState.user_id == user_id, SkillState.skill_id.in_(ancestor_ids))
        .all()
    ) if ancestor_ids else []
    state_map = {st.skill_id: st for st in ancestor_states}

    possible_gaps: List[FoundationalGapCandidate] = []
    prereqs_evaluated: List[PrerequisiteEvaluation] = []

    for ancestor in strict_ancestors:
        st = state_map.get(ancestor.id)
        a_obs = st.observed_response_count if st else 0
        a_alpha = float(st.alpha) if st else 2.0
        a_beta = float(st.beta) if st else 2.0
        a_k_est = float(st.knowledge_estimate) if (st and a_obs > 0) else None
        a_unc = float(st.uncertainty) if (st and a_obs > 0) else None

        a_correct, a_incorrect = get_skill_response_counts(db, user_id, ancestor.id)

        a_class, a_note = classify_skill_performance(
            observed_response_count=a_obs,
            knowledge_estimate=a_k_est,
            uncertainty=a_unc,
            thresholds=thresholds,
        )

        path_nodes, path_str = find_strict_prerequisite_path(db, ancestor.id, target_skill_id)

        # Determine prerequisite-specific classification
        if a_class == STATUS_LOW_OBSERVED_PERFORMANCE:
            prereq_status = PREREQ_POSSIBLE_FOUNDATIONAL_GAP
            explanation = (
                f"{ancestor.name} is a strict prerequisite for {target_skill.name} along path '{path_str}'. "
                f"Observed Bayesian estimate is {a_k_est * 100:.1f}% (alpha={a_alpha:.1f}, beta={a_beta:.1f}, "
                f"uncertainty=±{a_unc * 100:.1f}%, {a_obs} response(s)), which falls below the low-performance threshold "
                f"({thresholds.low_knowledge_threshold * 100:.1f}%). Weakness here represents a possible foundational gap "
                f"contributing to difficulty in {target_skill.name}."
            )
            possible_gaps.append(
                FoundationalGapCandidate(
                    skill_id=ancestor.id,
                    skill_name=ancestor.name,
                    category=ancestor.category,
                    alpha=a_alpha,
                    beta=a_beta,
                    knowledge_estimate=round(a_k_est, 4),
                    uncertainty=round(a_unc, 4),
                    observed_response_count=a_obs,
                    correct_count=a_correct,
                    incorrect_count=a_incorrect,
                    path=path_nodes,
                    path_string=path_str,
                    explanation=explanation,
                )
            )
        elif a_class == STATUS_ADEQUATE_OBSERVED_PERFORMANCE:
            prereq_status = PREREQ_ADEQUATE_PREREQUISITE
            explanation = (
                f"{ancestor.name} is a strict prerequisite along '{path_str}', but student performance is adequate "
                f"({a_k_est * 100:.1f}% >= {thresholds.adequate_knowledge_threshold * 100:.1f}%). "
                "This foundational skill does not currently appear to be a blocking gap."
            )
        elif a_class == STATUS_INSUFFICIENT_EVIDENCE:
            prereq_status = PREREQ_INSUFFICIENT_EVIDENCE
            explanation = (
                f"{ancestor.name} is a strict prerequisite along '{path_str}', but has only {a_obs} verified response(s). "
                f"At least {thresholds.min_responses} responses are required to evaluate whether a gap exists. "
                "Do not infer weakness from absence of evidence."
            )
        elif a_class == STATUS_HIGH_UNCERTAINTY:
            prereq_status = PREREQ_HIGH_UNCERTAINTY
            explanation = (
                f"{ancestor.name} is a strict prerequisite along '{path_str}', but posterior uncertainty "
                f"(±{a_unc * 100:.1f}%) exceeds {thresholds.max_uncertainty * 100:.1f}%. "
                "Additional practice responses are required before drawing a conclusion."
            )
        else:
            prereq_status = PREREQ_MODERATE_PREREQUISITE
            explanation = (
                f"{ancestor.name} performance ({a_k_est * 100:.1f}%) is in the intermediate range "
                f"({thresholds.low_knowledge_threshold * 100:.1f}%–{thresholds.adequate_knowledge_threshold * 100:.1f}%). "
                "Not flagged as an acute foundational gap."
            )

        prereqs_evaluated.append(
            PrerequisiteEvaluation(
                skill_id=ancestor.id,
                skill_name=ancestor.name,
                category=ancestor.category,
                relationship_type="STRICT_PREREQUISITE",
                alpha=a_alpha,
                beta=a_beta,
                knowledge_estimate=round(a_k_est, 4) if a_k_est is not None else None,
                uncertainty=round(a_unc, 4) if a_unc is not None else None,
                observed_response_count=a_obs,
                correct_count=a_correct,
                incorrect_count=a_incorrect,
                classification=prereq_status,
                path=path_nodes,
                path_string=path_str,
                explanation=explanation,
            )
        )

    # 4. Formulate overall status and explainable summary
    if target_class == STATUS_INSUFFICIENT_EVIDENCE:
        overall_status = OVERALL_INSUFFICIENT_DATA
        summary = (
            f"Target skill '{target_skill.name}' has insufficient verified response evidence "
            f"({t_obs} response(s) observed, {thresholds.min_responses} required). "
            f"Root Cause Analysis requires baseline practice data on the target skill before diagnosing underlying causes."
        )
    elif len(possible_gaps) > 0:
        overall_status = OVERALL_ANALYSIS_AVAILABLE
        gap_names = ", ".join(g.skill_name for g in possible_gaps)
        summary = (
            f"Identified {len(possible_gaps)} possible foundational gap(s) for '{target_skill.name}': {gap_names}. "
            f"Each candidate is connected via a verified strict prerequisite chain and demonstrates low observed performance "
            f"(estimate < {thresholds.low_knowledge_threshold * 100:.1f}%). Addressing these upstream dependencies may help resolve "
            f"difficulties in {target_skill.name}."
        )
    else:
        overall_status = OVERALL_NO_FOUNDATIONAL_GAP
        if len(strict_ancestors) == 0:
            summary = (
                f"Target skill '{target_skill.name}' has no strict prerequisite ancestors in the curriculum dependency graph. "
                "No foundational gaps could be identified."
            )
        else:
            summary = (
                f"Evaluated {len(strict_ancestors)} strict prerequisite ancestor(s) for '{target_skill.name}'. "
                "None met the criteria for a possible foundational gap (prerequisites either have adequate performance, "
                "intermediate scores, or insufficient evidence)."
            )

    return RootCauseAnalysisResponse(
        target_skill=target_evidence,
        overall_status=overall_status,
        target_evaluation=f"TARGET_SKILL_{target_class}",
        possible_foundational_gaps=possible_gaps,
        prerequisites_evaluated=prereqs_evaluated,
        strict_ancestor_count=len(strict_ancestors),
        thresholds=thresholds,
        summary=summary,
    )
