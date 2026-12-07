"""
tests/test_root_cause.py  —  Phase 9

Comprehensive test suite for Explainable Root Cause Analysis (RCA).

Uses an in-memory SQLite database via StaticPool.
Covers all 18 required test cases:
 1. Target skill with adequate evidence (N >= 3, estimate >= 0.65)
 2. Target skill with low observed performance (N >= 3, estimate < 0.45, uncertainty <= 0.20)
 3. Strict prerequisite with low observed performance flagged as POSSIBLE_FOUNDATIONAL_GAP
 4. Strict prerequisite with adequate performance classified as ADEQUATE_PREREQUISITE
 5. Prerequisite with insufficient evidence (N < 3) classified as INSUFFICIENT_EVIDENCE
 6. Prerequisite with high uncertainty (uncertainty > 0.20) classified as HIGH_UNCERTAINTY
 7. RECOMMENDED_FOUNDATION relationship is NOT traversed during RCA
 8. RELATED_SKILL relationship is NOT traversed during RCA
 9. Multiple possible foundational gaps correctly identified and returned
10. No foundational gap identified when all strict prerequisites are adequate
11. Prerequisite path generation (e.g. A -> B -> C) correctly formed
12. Deterministic results across repeated executions
13. User ownership validation returns 404 for unknown user
14. RCA read-only safety: Bayesian alpha, beta, and estimates are NOT mutated
15. Skipped responses (is_answered=False) are NOT counted as incorrect attempts
16. Resume-detected skills without assessment responses are NOT treated as performance evidence
17. Skill with no prerequisites (isolated node) handled gracefully
18. Target skill not found returns 404
"""

import math
import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models.user import User
from app.models.skill import Skill
from app.models.skill_dependency import SkillDependency
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.assessment import AssessmentSession
from app.models.response import Response
from app.models.skill_state import SkillState
from app.models.student_skill import StudentSkill
from app.services import root_cause_service
from app.services.root_cause_service import (
    get_skill_response_counts,
    classify_skill_performance,
    find_strict_prerequisite_path,
    run_root_cause_analysis,
    STATUS_LOW_OBSERVED_PERFORMANCE,
    STATUS_ADEQUATE_OBSERVED_PERFORMANCE,
    STATUS_INSUFFICIENT_EVIDENCE,
    STATUS_HIGH_UNCERTAINTY,
    PREREQ_POSSIBLE_FOUNDATIONAL_GAP,
    PREREQ_ADEQUATE_PREREQUISITE,
    PREREQ_INSUFFICIENT_EVIDENCE,
    PREREQ_HIGH_UNCERTAINTY,
    OVERALL_NO_FOUNDATIONAL_GAP,
    OVERALL_ANALYSIS_AVAILABLE,
)
from app.schemas.root_cause import RcaThresholds

# Relationship type string constants (stored as plain strings in DB)
REL_STRICT = "STRICT_PREREQUISITE"
REL_RECOMMENDED = "RECOMMENDED_FOUNDATION"
REL_RELATED = "RELATED_SKILL"

# ---------------------------------------------------------------------------
# In-memory SQLite engine
# ---------------------------------------------------------------------------
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="module", autouse=True)
def create_tables():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db):
    def override():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Seed Helpers
# ---------------------------------------------------------------------------

_user_counter = 0


def _create_user(db, name="TestStudent"):
    global _user_counter
    _user_counter += 1
    u = User(name=name, email=f"{name.lower().replace(' ', '_')}_{_user_counter}@example.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


_skill_counter = 0


def _create_skill(db, name, category="TestCat"):
    global _skill_counter
    _skill_counter += 1
    s = Skill(name=f"{name}_{_skill_counter}", category=category)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_edge(db, prereq_id, dep_id, rel_type=REL_STRICT):
    edge = SkillDependency(
        prerequisite_skill_id=prereq_id,
        dependent_skill_id=dep_id,
        relationship_type=rel_type,
        importance=1.0,
    )
    db.add(edge)
    db.commit()
    db.refresh(edge)
    return edge


def _compute_k_unc(alpha: float, beta: float):
    """Replicate the internal _compute_knowledge helper from skill_twin_service."""
    total = alpha + beta
    k = alpha / total
    var = (alpha * beta) / (total ** 2 * (total + 1))
    return k, math.sqrt(var)


def _setup_skill_state(db, user_id, skill_id, alpha, beta, observed_count):
    """Create a SkillState row with correctly computed knowledge_estimate and uncertainty."""
    k_est, unc = _compute_k_unc(alpha, beta)
    state = SkillState(
        user_id=user_id,
        skill_id=skill_id,
        alpha=Decimal(str(alpha)),
        beta=Decimal(str(beta)),
        observed_response_count=observed_count,
        knowledge_estimate=Decimal(str(round(k_est, 4))),
        uncertainty=Decimal(str(round(unc, 4))),
    )
    db.add(state)
    db.commit()
    db.refresh(state)
    return state


def _create_session(db, user_id):
    s = AssessmentSession(user_id=user_id, assessment_type="practice", status="completed")
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_question(db):
    q = Question(
        question_text="Sample question",
        question_type="mcq",
        difficulty="easy",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


def _record_response(db, session_id, skill_id, is_correct, is_answered=True):
    q = _create_question(db)
    qs = QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0)
    db.add(qs)
    db.commit()
    resp = Response(
        assessment_session_id=session_id,
        question_id=q.id,
        answer_text="answer",
        is_correct=is_correct,
        is_answered=is_answered,
        response_time_seconds=10,
    )
    db.add(resp)
    db.commit()
    db.refresh(resp)
    return resp


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_01_classify_adequate_performance():
    """1. Adequate evidence (N >= 3, estimate >= 0.65) classified as ADEQUATE_OBSERVED_PERFORMANCE."""
    thresholds = RcaThresholds()
    # alpha=7, beta=3 -> mean=0.70 >= 0.65; n=6 >= 3; unc ~= 0.138 <= 0.20
    alpha, beta = 7.0, 3.0
    k_est, unc = _compute_k_unc(alpha, beta)
    cls, note = classify_skill_performance(6, k_est, unc, thresholds)
    assert cls == STATUS_ADEQUATE_OBSERVED_PERFORMANCE
    assert k_est >= 0.65
    assert unc <= 0.20


def test_02_classify_low_observed_performance():
    """2. Low performance (N >= 3, estimate < 0.45, uncertainty <= 0.20) classified correctly."""
    thresholds = RcaThresholds()
    # alpha=2, beta=8 -> mean=0.20 < 0.45; n=6 >= 3; unc ~= 0.121 <= 0.20
    alpha, beta = 2.0, 8.0
    k_est, unc = _compute_k_unc(alpha, beta)
    cls, note = classify_skill_performance(6, k_est, unc, thresholds)
    assert cls == STATUS_LOW_OBSERVED_PERFORMANCE
    assert k_est < 0.45
    assert unc <= 0.20


def test_03_strict_prereq_low_perf_flagged_as_gap(db):
    """3. Strict prereq with low performance is flagged as POSSIBLE_FOUNDATIONAL_GAP."""
    user = _create_user(db, "GapTestUser")
    prereq = _create_skill(db, "Foundation")
    target = _create_skill(db, "Advanced")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    _setup_skill_state(db, user.id, prereq.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, target.id, alpha=3.0, beta=7.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert res.overall_status == OVERALL_ANALYSIS_AVAILABLE
    assert len(res.possible_foundational_gaps) == 1
    gap = res.possible_foundational_gaps[0]
    assert gap.skill_id == prereq.id
    # Path string must contain both skill names
    assert prereq.name in gap.path_string
    assert target.name in gap.path_string


def test_04_strict_prereq_adequate_perf_not_a_gap(db):
    """4. Strict prereq with adequate performance classified as ADEQUATE_PREREQUISITE, not a gap."""
    user = _create_user(db, "AdequatePrereqUser")
    prereq = _create_skill(db, "Solid")
    target = _create_skill(db, "Dependent")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    # Prereq has strong evidence (mean=0.80)
    _setup_skill_state(db, user.id, prereq.id, alpha=8.0, beta=2.0, observed_count=6)
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert len(res.possible_foundational_gaps) == 0
    prereq_eval = next(p for p in res.prerequisites_evaluated if p.skill_id == prereq.id)
    assert prereq_eval.classification == PREREQ_ADEQUATE_PREREQUISITE


def test_05_prereq_insufficient_evidence(db):
    """5. Prerequisite with N < 3 classified as INSUFFICIENT_EVIDENCE, not flagged as gap."""
    user = _create_user(db, "SparsePrereqUser")
    prereq = _create_skill(db, "Sparse")
    target = _create_skill(db, "NeedsMoreData")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    # N = 1 (< 3)
    _setup_skill_state(db, user.id, prereq.id, alpha=2.0, beta=3.0, observed_count=1)
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert len(res.possible_foundational_gaps) == 0
    eval_item = next(p for p in res.prerequisites_evaluated if p.skill_id == prereq.id)
    assert eval_item.classification == PREREQ_INSUFFICIENT_EVIDENCE


def test_06_prereq_high_uncertainty(db):
    """6. Prerequisite with uncertainty > 0.20 classified as HIGH_UNCERTAINTY, not flagged as gap."""
    user = _create_user(db, "UncertainPrereqUser")
    prereq = _create_skill(db, "Uncertain")
    target = _create_skill(db, "NeedsMorePractice")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    # alpha=2, beta=2, n=3 -> unc = sqrt(4/(16*5)) ~= 0.2236 > 0.20
    alpha, beta = 2.0, 2.0
    k_est, unc = _compute_k_unc(alpha, beta)
    assert unc > 0.20, f"Precondition failed: unc={unc}"
    _setup_skill_state(db, user.id, prereq.id, alpha=alpha, beta=beta, observed_count=3)
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert len(res.possible_foundational_gaps) == 0
    eval_item = next(p for p in res.prerequisites_evaluated if p.skill_id == prereq.id)
    assert eval_item.classification == PREREQ_HIGH_UNCERTAINTY


def test_07_recommended_foundation_not_traversed(db):
    """7. RECOMMENDED_FOUNDATION relationship is NOT traversed during RCA."""
    user = _create_user(db, "RecNotTraversedUser")
    rec_skill = _create_skill(db, "HTMLForReact")
    target_skill = _create_skill(db, "ReactApp")
    _create_edge(db, rec_skill.id, target_skill.id, REL_RECOMMENDED)

    # Recommended skill has low performance — but should NOT be reported as a gap
    _setup_skill_state(db, user.id, rec_skill.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, target_skill.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target_skill.id)
    assert len(res.prerequisites_evaluated) == 0
    assert len(res.possible_foundational_gaps) == 0
    assert res.overall_status == OVERALL_NO_FOUNDATIONAL_GAP


def test_08_related_skill_not_traversed(db):
    """8. RELATED_SKILL relationship is NOT traversed during RCA."""
    user = _create_user(db, "RelatedNotTraversedUser")
    rel_skill = _create_skill(db, "DockerBasics")
    target_skill = _create_skill(db, "KubernetesBasics")
    _create_edge(db, rel_skill.id, target_skill.id, REL_RELATED)

    _setup_skill_state(db, user.id, rel_skill.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, target_skill.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target_skill.id)
    assert len(res.prerequisites_evaluated) == 0
    assert len(res.possible_foundational_gaps) == 0


def test_09_multiple_foundational_gaps(db):
    """9. Multiple possible foundational gaps correctly identified and returned."""
    user = _create_user(db, "MultiGapUser")
    root_a = _create_skill(db, "ProgrammingBasics")
    root_b = _create_skill(db, "MathLogic")
    target = _create_skill(db, "Algorithms")

    _create_edge(db, root_a.id, target.id, REL_STRICT)
    _create_edge(db, root_b.id, target.id, REL_STRICT)

    # Both prerequisites have low performance
    _setup_skill_state(db, user.id, root_a.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, root_b.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert res.overall_status == OVERALL_ANALYSIS_AVAILABLE
    assert len(res.possible_foundational_gaps) == 2
    gap_ids = {g.skill_id for g in res.possible_foundational_gaps}
    assert gap_ids == {root_a.id, root_b.id}


def test_10_no_foundational_gap_when_prereqs_adequate(db):
    """10. No foundational gap identified when all strict prerequisites are adequate."""
    user = _create_user(db, "NoGapUser")
    prereq = _create_skill(db, "StrongFoundation")
    target = _create_skill(db, "WeakTarget")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    # Prereq is strong
    _setup_skill_state(db, user.id, prereq.id, alpha=8.0, beta=2.0, observed_count=6)
    # Target is weak
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user_id=user.id, target_skill_id=target.id)
    assert res.overall_status == OVERALL_NO_FOUNDATIONAL_GAP
    assert len(res.possible_foundational_gaps) == 0
    assert len(res.prerequisites_evaluated) == 1
    assert "does not appear to stem from deficiencies" in res.summary or \
           "adequate performance" in res.summary or \
           "None met the criteria" in res.summary


def test_11_prerequisite_path_generation(db):
    """11. Prerequisite path generation (A -> B -> C) correctly formed."""
    # Create a linear chain: A -> B -> C
    skill_a = _create_skill(db, "BasicsA")
    skill_b = _create_skill(db, "IntermediateB")
    skill_c = _create_skill(db, "AdvancedC")

    _create_edge(db, skill_a.id, skill_b.id, REL_STRICT)
    _create_edge(db, skill_b.id, skill_c.id, REL_STRICT)

    path_nodes, path_str = find_strict_prerequisite_path(db, skill_a.id, skill_c.id)

    # Path must contain all 3 nodes in order
    assert len(path_nodes) == 3
    assert path_nodes[0].skill_id == skill_a.id
    assert path_nodes[1].skill_id == skill_b.id
    assert path_nodes[2].skill_id == skill_c.id
    assert path_nodes[0].skill_name == skill_a.name
    assert "→" in path_str
    assert skill_a.name in path_str
    assert skill_c.name in path_str


def test_12_deterministic_results(db):
    """12. Deterministic results across repeated executions."""
    user = _create_user(db, "DeterministicUser")
    prereq = _create_skill(db, "DetPrereq")
    target = _create_skill(db, "DetTarget")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    _setup_skill_state(db, user.id, prereq.id, alpha=2.0, beta=8.0, observed_count=6)
    _setup_skill_state(db, user.id, target.id, alpha=2.0, beta=8.0, observed_count=6)

    res1 = run_root_cause_analysis(db, user.id, target.id)
    res2 = run_root_cause_analysis(db, user.id, target.id)

    assert res1.overall_status == res2.overall_status
    assert len(res1.possible_foundational_gaps) == len(res2.possible_foundational_gaps)
    assert res1.summary == res2.summary
    if res1.possible_foundational_gaps:
        assert res1.possible_foundational_gaps[0].skill_id == res2.possible_foundational_gaps[0].skill_id


def test_13_user_ownership_404(client):
    """13. Unknown development user identity returns 401."""
    resp = client.get("/root-cause/1", headers={"X-User-ID": "999999"})
    assert resp.status_code == 401
    assert "unknown" in resp.json()["detail"].lower()


def test_14_bayesian_params_not_mutated_by_rca(db):
    """14. RCA read-only safety: Bayesian alpha, beta, estimates are NOT mutated."""
    user = _create_user(db, "NoMutationUser")
    prereq = _create_skill(db, "SafetyPrereq")
    target = _create_skill(db, "SafetyTarget")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    p_state = _setup_skill_state(db, user.id, prereq.id, alpha=2.0, beta=8.0, observed_count=6)
    t_state = _setup_skill_state(db, user.id, target.id, alpha=3.0, beta=7.0, observed_count=6)

    alpha_p_before = p_state.alpha
    beta_p_before = p_state.beta
    k_p_before = p_state.knowledge_estimate

    run_root_cause_analysis(db, user.id, target.id)

    db.refresh(p_state)
    db.refresh(t_state)

    # None of the Bayesian parameters should change
    assert p_state.alpha == alpha_p_before
    assert p_state.beta == beta_p_before
    assert p_state.knowledge_estimate == k_p_before


def test_15_skipped_responses_not_counted(db):
    """15. Skipped responses (is_answered=False) are NOT counted as incorrect."""
    user = _create_user(db, "SkippedResponseUser")
    skill = _create_skill(db, "SkillWithSkips")

    session = _create_session(db, user.id)

    # 1 correct + 1 skipped
    _record_response(db, session.id, skill.id, is_correct=True, is_answered=True)
    _record_response(db, session.id, skill.id, is_correct=False, is_answered=False)

    correct, incorrect = get_skill_response_counts(db, user.id, skill.id)
    assert correct == 1
    assert incorrect == 0  # Skipped must NOT count as incorrect


def test_16_resume_skills_not_performance_evidence(db):
    """16. Resume-detected skills without assessment responses are NOT treated as evidence."""
    user = _create_user(db, "ResumeOnlyUser")
    skill = _create_skill(db, "ResumeOnlySkill")

    # Add as student skill (resume detected) but no assessment responses
    ss = StudentSkill(user_id=user.id, skill_id=skill.id, source="resume")
    db.add(ss)
    db.commit()

    # No SkillState created — the service should handle absence gracefully
    correct, incorrect = get_skill_response_counts(db, user.id, skill.id)
    assert correct == 0
    assert incorrect == 0

    # classify_skill_performance with 0 observations must return INSUFFICIENT_EVIDENCE
    cls, note = classify_skill_performance(0, None, None, RcaThresholds())
    assert cls == STATUS_INSUFFICIENT_EVIDENCE


def test_17_isolated_skill_no_prerequisites(db):
    """17. Skill with no prerequisites handled gracefully — no gaps, no errors."""
    user = _create_user(db, "IsolatedSkillUser")
    isolated = _create_skill(db, "IsolatedSkill")
    _setup_skill_state(db, user.id, isolated.id, alpha=2.0, beta=8.0, observed_count=6)

    res = run_root_cause_analysis(db, user.id, isolated.id)
    assert res.overall_status == OVERALL_NO_FOUNDATIONAL_GAP
    assert len(res.prerequisites_evaluated) == 0
    assert len(res.possible_foundational_gaps) == 0
    assert res.strict_ancestor_count == 0


def test_18_target_skill_not_found_404(client, db):
    """18. Target skill not found returns 404."""
    user = _create_user(db, "ValidUserForSkill404")
    resp = client.get("/root-cause/999999", headers={"X-User-ID": str(user.id)})
    assert resp.status_code == 404
    detail = resp.json()["detail"].lower()
    assert "target skill" in detail or "not found" in detail
