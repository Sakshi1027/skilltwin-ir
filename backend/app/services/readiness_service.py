"""
app/services/readiness_service.py  —  Phase 15

Explainable, Evidence-Based Readiness Prediction Service.

Design Principles:
  1. Read-Only: Never mutates SkillState (alpha/beta), SkillDependency, or any prior phase data.
  2. Reuses Phase 7 SkillState, Phase 8 SkillDependency (STRICT_PREREQUISITE),
     Phase 9 RCA thresholds, Phase 10 Remediation, Phase 11 Reassessment,
     Phase 13 CodingSubmission, and Phase 14 MockInterview (as separate signal only).
  3. Resume-only skills (StudentSkill.source == 'resume') are NEVER classified as DEMONSTRATED.
  4. Missing evidence is NEVER classified as NEEDS_IMPROVEMENT (it is NOT_ASSESSED / INSUFFICIENT_EVIDENCE).
  5. Separates readiness_estimate, evidence_coverage_pct, and confidence_level.
"""

from __future__ import annotations

from collections import deque
from typing import List, Dict, Set, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.role import Role
from app.models.role_skill import RoleSkill
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.student_skill import StudentSkill
from app.models.skill_dependency import SkillDependency
from app.models.coding import CodingSubmission, STATUS_ACCEPTED
from app.models.reassessment import ReassessmentAttempt
from app.models.remediation import RemediationPlan
from app.models.mock_interview import InterviewSession, INTERVIEW_STATUS_COMPLETED, INTERVIEW_STATUS_EXPIRED
from app.services import root_cause_service
from app.schemas.readiness import (
    PrerequisiteGapDetail,
    SkillReadinessItem,
    MockInterviewSupportingSignal,
    ReassessmentSupportingSignal,
    RecommendedNextAction,
    ReadinessAssessmentResponse,
)


# Reuse Phase 9 RCA thresholds
MIN_OBSERVATIONS = root_cause_service.DEFAULT_MIN_RESPONSES          # 3
ADEQUATE_KNOWLEDGE = root_cause_service.DEFAULT_ADEQUATE_KNOWLEDGE_THRESHOLD  # 0.65
LOW_KNOWLEDGE = root_cause_service.DEFAULT_LOW_KNOWLEDGE_THRESHOLD  # 0.45
MAX_UNCERTAINTY = root_cause_service.DEFAULT_MAX_UNCERTAINTY        # 0.20

# Skill-level classifications
CLASS_DEMONSTRATED = "DEMONSTRATED"
CLASS_NEEDS_IMPROVEMENT = "NEEDS_IMPROVEMENT"
CLASS_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
CLASS_NOT_ASSESSED = "NOT_ASSESSED"
CLASS_PREREQUISITE_GAP = "PREREQUISITE_GAP"

# Overall readiness statuses
READINESS_READY = "READY"
READINESS_DEVELOPING = "DEVELOPING"
READINESS_NOT_READY = "NOT_READY"
READINESS_PARTIAL = "PARTIAL_EVIDENCE"
READINESS_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"


def _find_strict_prerequisite_gaps(
    db: Session,
    target_skill_id: int,
    state_map: Dict[int, SkillState],
    skills_by_id: Dict[int, Skill],
    strict_prereq_map: Dict[int, List[int]],
) -> List[PrerequisiteGapDetail]:
    """
    BFS over STRICT_PREREQUISITE ancestors only (reusing Phase 9 boundary).
    A prerequisite gap is flagged ONLY when the ancestor has sufficient verified
    evidence (n >= MIN_OBSERVATIONS, uncertainty <= MAX_UNCERTAINTY) AND low
    knowledge (< LOW_KNOWLEDGE). Missing prerequisite evidence is NOT a gap.
    """
    gaps: List[PrerequisiteGapDetail] = []
    visited: Set[int] = {target_skill_id}
    queue = deque(strict_prereq_map.get(target_skill_id, []))

    while queue:
        prereq_id = queue.popleft()
        if prereq_id in visited:
            continue
        visited.add(prereq_id)

        st = state_map.get(prereq_id)
        if st is not None:
            n = st.observed_response_count or 0
            k = float(st.knowledge_estimate)
            unc = float(st.uncertainty)
            if n >= MIN_OBSERVATIONS and unc <= MAX_UNCERTAINTY and k < LOW_KNOWLEDGE:
                p_skill = skills_by_id.get(prereq_id)
                p_name = p_skill.name if p_skill else f"Skill {prereq_id}"
                gaps.append(
                    PrerequisiteGapDetail(
                        prerequisite_skill_id=prereq_id,
                        prerequisite_skill_name=p_name,
                        knowledge_estimate=round(k, 3),
                        uncertainty=round(unc, 3),
                        observed_responses=n,
                        reason=(
                            f"Strict prerequisite '{p_name}' has low observed mastery "
                            f"({k * 100:.1f}% across {n} responses)."
                        ),
                    )
                )

        for parent_id in strict_prereq_map.get(prereq_id, []):
            if parent_id not in visited:
                queue.append(parent_id)

    return gaps


def assess_role_readiness(
    db: Session,
    user_id: int,
    role_id: int,
) -> ReadinessAssessmentResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User {user_id} not found.")

    role = db.query(Role).filter(Role.id == role_id).first()
    if role is None:
        raise ValueError(f"Role {role_id} not found.")

    role_skills = (
        db.query(RoleSkill, Skill)
        .join(Skill, RoleSkill.skill_id == Skill.id)
        .filter(RoleSkill.role_id == role_id)
        .order_by(RoleSkill.importance.desc(), Skill.id.asc())
        .all()
    )

    if not role_skills:
        return ReadinessAssessmentResponse(
            user_id=user_id,
            role_id=role_id,
            role_name=role.name,
            readiness_status=READINESS_INSUFFICIENT,
            assessed_skill_readiness=None,
            readiness_estimate=None,
            evidence_coverage_pct=0.0,
            confidence_level="INSUFFICIENT",
            average_uncertainty=None,
            total_required_skills=0,
            demonstrated_count=0,
            needs_improvement_count=0,
            insufficient_evidence_count=0,
            not_assessed_count=0,
            prerequisite_gap_count=0,
            explanations=[
                f"Target role '{role.name}' has no required skills configured yet; readiness cannot be assessed."
            ],
            mock_interview_signal=MockInterviewSupportingSignal(),
            reassessment_signal=ReassessmentSupportingSignal(),
        )

    # Load all read-only evidence sources
    skills_by_id = {s.id: s for s in db.query(Skill).all()}
    state_map = {
        st.skill_id: st
        for st in db.query(SkillState).filter(SkillState.user_id == user_id).all()
    }
    resume_skill_ids = {
        ss.skill_id
        for ss in db.query(StudentSkill)
        .filter(StudentSkill.user_id == user_id, StudentSkill.source == "resume")
        .all()
    }

    strict_edges = (
        db.query(SkillDependency)
        .filter(SkillDependency.relationship_type == "STRICT_PREREQUISITE")
        .all()
    )
    strict_prereq_map: Dict[int, List[int]] = {}
    for edge in strict_edges:
        # prerequisite_skill_id -> dependent_skill_id
        strict_prereq_map.setdefault(edge.dependent_skill_id, []).append(edge.prerequisite_skill_id)

    # Coding submission counts per skill
    coding_subs = db.query(CodingSubmission).filter(CodingSubmission.user_id == user_id).all()
    coding_attempts_by_skill: Dict[int, int] = {}
    coding_accepted_by_skill: Dict[int, int] = {}
    for sub in coding_subs:
        for sid in (sub.skill_ids or []):
            coding_attempts_by_skill[sid] = coding_attempts_by_skill.get(sid, 0) + 1
            if sub.status == STATUS_ACCEPTED:
                coding_accepted_by_skill[sid] = coding_accepted_by_skill.get(sid, 0) + 1

    # Classify each required role skill
    skill_items: List[SkillReadinessItem] = []
    all_foundational_gaps: Dict[int, PrerequisiteGapDetail] = {}

    demonstrated_cnt = 0
    needs_imp_cnt = 0
    insufficient_cnt = 0
    not_assessed_cnt = 0
    prereq_gap_cnt = 0

    sufficient_items: List[Tuple[RoleSkill, SkillState, str]] = []
    uncertainties: List[float] = []

    for rs, skill in role_skills:
        st = state_map.get(skill.id)
        n = st.observed_response_count if st else 0
        k = float(st.knowledge_estimate) if st else None
        unc = float(st.uncertainty) if st else None
        has_resume = skill.id in resume_skill_ids

        prereq_gaps = _find_strict_prerequisite_gaps(
            db, skill.id, state_map, skills_by_id, strict_prereq_map
        )
        for pg in prereq_gaps:
            all_foundational_gaps[pg.prerequisite_skill_id] = pg

        req_threshold = max(ADEQUATE_KNOWLEDGE, float(rs.required_level or ADEQUATE_KNOWLEDGE))

        if st is None or n == 0:
            if prereq_gaps:
                classification = CLASS_PREREQUISITE_GAP
                prereq_gap_cnt += 1
                expl = (
                    f"Not yet directly assessed, and strict prerequisite gap(s) detected "
                    f"({', '.join(g.prerequisite_skill_name for g in prereq_gaps)})."
                )
            else:
                classification = CLASS_NOT_ASSESSED
                not_assessed_cnt += 1
                expl = (
                    "Detected on resume only; no verified assessment evidence yet."
                    if has_resume
                    else "No verified assessment evidence recorded for this skill."
                )
        elif n < MIN_OBSERVATIONS or (unc is not None and unc > MAX_UNCERTAINTY):
            if prereq_gaps:
                classification = CLASS_PREREQUISITE_GAP
                prereq_gap_cnt += 1
                expl = (
                    f"Insufficient direct evidence ({n}/{MIN_OBSERVATIONS} responses, "
                    f"uncertainty ±{(unc or 0)*100:.1f}%) with verified prerequisite gap(s)."
                )
            else:
                classification = CLASS_INSUFFICIENT_EVIDENCE
                insufficient_cnt += 1
                expl = (
                    f"Insufficient evidence or high uncertainty ({n} responses, "
                    f"±{(unc or 0)*100:.1f}% > ±{MAX_UNCERTAINTY*100:.0f}% max). Needs more practice."
                )
        else:
            # Sufficient verified evidence (n >= MIN_OBSERVATIONS and unc <= MAX_UNCERTAINTY)
            uncertainties.append(unc)
            if prereq_gaps and (k is not None and k < req_threshold):
                classification = CLASS_PREREQUISITE_GAP
                prereq_gap_cnt += 1
                sufficient_items.append((rs, st, classification))
                expl = (
                    f"Mastery ({k*100:.1f}%) is below required {req_threshold*100:.0f}% and "
                    f"strict prerequisite gap(s) exist."
                )
            elif k is not None and k >= req_threshold:
                if prereq_gaps:
                    # Target skill passed threshold, but strict prerequisite gap remains notable
                    classification = CLASS_PREREQUISITE_GAP
                    prereq_gap_cnt += 1
                    sufficient_items.append((rs, st, classification))
                    expl = (
                        f"Direct mastery is {k*100:.1f}%, but a strict prerequisite gap "
                        f"({', '.join(g.prerequisite_skill_name for g in prereq_gaps)}) affects readiness."
                    )
                else:
                    classification = CLASS_DEMONSTRATED
                    demonstrated_cnt += 1
                    sufficient_items.append((rs, st, classification))
                    expl = (
                        f"Demonstrated mastery ({k*100:.1f}% >= {req_threshold*100:.0f}% required) "
                        f"across {n} verified observations."
                    )
            else:
                classification = CLASS_NEEDS_IMPROVEMENT
                needs_imp_cnt += 1
                sufficient_items.append((rs, st, classification))
                expl = (
                    f"Observed mastery ({(k or 0)*100:.1f}%) is below target requirement "
                    f"({req_threshold*100:.0f}%) across {n} observations."
                )

        skill_items.append(
            SkillReadinessItem(
                skill_id=skill.id,
                skill_name=skill.name,
                category=skill.category,
                importance=float(rs.importance),
                required_level=float(rs.required_level),
                classification=classification,
                knowledge_estimate=round(k, 3) if k is not None else None,
                uncertainty=round(unc, 3) if unc is not None else None,
                observed_responses=n,
                resume_detected=has_resume,
                coding_attempts=coding_attempts_by_skill.get(skill.id, 0),
                coding_accepted=coding_accepted_by_skill.get(skill.id, 0),
                prerequisite_gaps=prereq_gaps,
                explanation=expl,
            )
        )

    total_req = len(role_skills)
    coverage_pct = round((len(sufficient_items) / total_req) * 100.0, 1) if total_req > 0 else 0.0
    avg_unc = round(sum(uncertainties) / len(uncertainties), 4) if uncertainties else None

    # Readiness estimate computed ONLY when coverage >= 50%
    explanations: List[str] = []
    if len(sufficient_items) == 0 or coverage_pct < 50.0:
        readiness_status = READINESS_INSUFFICIENT
        assessed_skill_readiness: Optional[float] = None
        confidence_level = "INSUFFICIENT"
        explanations.append(
            f"Only {len(sufficient_items)} of {total_req} required skills ({coverage_pct}%) have sufficient "
            f"verified evidence (at least 50% coverage is required for an assessed-skill readiness score)."
        )
    else:
        total_weight = sum(max(0.1, float(rs.importance)) for rs, _, _ in sufficient_items)
        weighted_sum = 0.0
        for rs, st, _ in sufficient_items:
            w = max(0.1, float(rs.importance))
            req_lvl = max(0.01, float(rs.required_level or ADEQUATE_KNOWLEDGE))
            ratio = min(1.0, float(st.knowledge_estimate) / req_lvl)
            weighted_sum += w * ratio

        assessed_skill_readiness = round((weighted_sum / total_weight) * 100.0, 1)

        if coverage_pct >= 80.0 and (avg_unc is not None and avg_unc <= 0.15):
            confidence_level = "HIGH"
        elif coverage_pct >= 50.0 and (avg_unc is not None and avg_unc <= MAX_UNCERTAINTY):
            confidence_level = "MODERATE"
        else:
            confidence_level = "LOW"

        if prereq_gap_cnt > 0:
            readiness_status = READINESS_NOT_READY if assessed_skill_readiness < 65.0 else READINESS_DEVELOPING
            explanations.append(
                f"{prereq_gap_cnt} required skill(s) are affected by verified strict prerequisite gaps."
            )
        elif coverage_pct < 80.0:
            readiness_status = READINESS_PARTIAL
            explanations.append(
                f"Partial evidence ({coverage_pct}% coverage): assessed-skill readiness is {assessed_skill_readiness}% "
                f"across {len(sufficient_items)}/{total_req} skills, but {total_req - len(sufficient_items)} skill(s) still lack sufficient evidence."
            )
        elif coverage_pct < 100.0:
            # 80%..99% coverage: cannot be labelled fully READY while required role skills remain unassessed
            if assessed_skill_readiness >= 80.0 and needs_imp_cnt == 0:
                readiness_status = READINESS_PARTIAL
                explanations.append(
                    f"Strong assessed-skill readiness ({assessed_skill_readiness}%) across {len(sufficient_items)}/{total_req} skills "
                    f"({coverage_pct}% coverage); full READY status requires assessing all remaining required skills."
                )
            elif assessed_skill_readiness >= 55.0:
                readiness_status = READINESS_DEVELOPING
                explanations.append(
                    f"Developing readiness ({assessed_skill_readiness}%) across {len(sufficient_items)}/{total_req} assessed skills ({coverage_pct}% coverage)."
                )
            else:
                readiness_status = READINESS_NOT_READY
                explanations.append(
                    f"Assessed-skill readiness ({assessed_skill_readiness}%) indicates significant skill gaps relative to role requirements."
                )
        elif assessed_skill_readiness >= 80.0 and needs_imp_cnt == 0:
            readiness_status = READINESS_READY
            explanations.append(
                f"Strong verified evidence across 100% of required skills with no identified gaps."
            )
        elif assessed_skill_readiness >= 55.0:
            readiness_status = READINESS_DEVELOPING
            explanations.append(
                f"Developing readiness ({assessed_skill_readiness}%) across all {total_req} required skills."
            )
        else:
            readiness_status = READINESS_NOT_READY
            explanations.append(
                f"Assessed-skill readiness ({assessed_skill_readiness}%) indicates significant skill gaps relative to role requirements."
            )

    if not_assessed_cnt > 0 or insufficient_cnt > 0:
        explanations.append(
            f"{not_assessed_cnt} skill(s) have not been assessed and {insufficient_cnt} have insufficient/high-uncertainty evidence."
        )

    # Supporting signals (read-only, separate from Bayesian readiness)
    interviews = (
        db.query(InterviewSession)
        .filter(
            InterviewSession.user_id == user_id,
            InterviewSession.status.in_([INTERVIEW_STATUS_COMPLETED, INTERVIEW_STATUS_EXPIRED]),
        )
        .all()
    )
    pct_scores = [
        (iv.overall_score / iv.max_possible_score) * 100.0
        for iv in interviews
        if iv.overall_score is not None and iv.max_possible_score
    ]
    mock_signal = MockInterviewSupportingSignal(
        completed_interviews=len(interviews),
        average_score_percentage=round(sum(pct_scores) / len(pct_scores), 1) if pct_scores else None,
    )

    reassessments = (
        db.query(ReassessmentAttempt)
        .filter(ReassessmentAttempt.user_id == user_id)
        .order_by(ReassessmentAttempt.id.desc())
        .all()
    )
    reassess_signal = ReassessmentSupportingSignal(
        total_attempts=len(reassessments),
        latest_outcome=reassessments[0].overall_comparison_status if reassessments else None,
        latest_delta=(reassessments[0].results_summary or {}).get("overall_delta") if reassessments else None,
    )

    # Recommended next actions based on existing capabilities
    actions: List[RecommendedNextAction] = []
    if not_assessed_cnt > 0 or insufficient_cnt > 0:
        actions.append(
            RecommendedNextAction(
                action_type="DIAGNOSTIC",
                title="Complete Diagnostic / Practice Assessments",
                description=f"Assess the {not_assessed_cnt + insufficient_cnt} unassessed or low-evidence skill(s) to increase coverage.",
                route="/diagnostic",
            )
        )
    for item in skill_items:
        if item.classification in (CLASS_NEEDS_IMPROVEMENT, CLASS_PREREQUISITE_GAP) and len(actions) < 4:
            actions.append(
                RecommendedNextAction(
                    action_type="REMEDIATION",
                    skill_id=item.skill_id,
                    skill_name=item.skill_name,
                    title=f"Remediate {item.skill_name}",
                    description=f"Run Root Cause Analysis and generate a personalized remediation plan for {item.skill_name}.",
                    route="/remediation",
                )
            )
    if not actions:
        actions.append(
            RecommendedNextAction(
                action_type="PRACTICE",
                title="Maintain Mastery with Timed & Coding Practice",
                description="Continue timed practice and coding challenges to keep skills sharp.",
                route="/timed-practice",
            )
        )

    return ReadinessAssessmentResponse(
        user_id=user_id,
        role_id=role_id,
        role_name=role.name,
        readiness_status=readiness_status,
        assessed_skill_readiness=assessed_skill_readiness,
        readiness_estimate=assessed_skill_readiness,
        evidence_coverage_pct=coverage_pct,
        confidence_level=confidence_level,
        average_uncertainty=avg_unc,
        total_required_skills=total_req,
        demonstrated_count=demonstrated_cnt,
        needs_improvement_count=needs_imp_cnt,
        insufficient_evidence_count=insufficient_cnt,
        not_assessed_count=not_assessed_cnt,
        prerequisite_gap_count=prereq_gap_cnt,
        skill_breakdown=skill_items,
        foundational_gaps=list(all_foundational_gaps.values()),
        explanations=explanations,
        recommended_actions=actions,
        mock_interview_signal=mock_signal,
        reassessment_signal=reassess_signal,
    )
