"""
tests/test_reassessment.py  —  Phase 11

Comprehensive test suite for Phase 11: Reassessment and Progress Tracking.

Uses an in-memory SQLite database via StaticPool.
Matches exact project models and conventions from test_remediation.py.
Covers all 24 required test cases:
 1. Starting reassessment from an eligible remediation plan.
 2. Rejecting unauthorized plan access (403).
 3. Rejecting start on an unstarted plan (400).
 4. Selecting questions for the correct skills.
 5. Avoiding duplicate questions in one session.
 6. Prioritizing unattempted questions over previously answered questions.
 7. Handling insufficient question-bank content gracefully (error explanation).
 8. Baseline snapshot correctness (alpha, beta, knowledge_estimate, uncertainty, obs count).
 9. Baseline immutability (does not mutate after new responses arrive).
10. Insufficient baseline evidence flagged as INSUFFICIENT_EVIDENCE.
11. Correct answer evaluation server-side.
12. Incorrect answer evaluation server-side.
13. Skipped answers excluded from incorrect counts.
14. Bayesian alpha increments on correct response.
15. Bayesian beta increments on incorrect response.
16. Duplicate response submission idempotency.
17. Skill Twin parameters do NOT change when reassessment is generated.
18. Skill Twin parameters do NOT change when assessment is merely completed without responses.
19. Multiple reassessment attempts for the same plan increment attempt_number.
20. Historical reports remain immutable across subsequent attempts.
21. Before-and-after comparison calculation (delta K, delta uncertainty).
22. Status assignment: ESTIMATED_IMPROVEMENT when delta K >= +0.05.
23. Status assignment: INSUFFICIENT_COMPARISON_EVIDENCE when baseline insufficient.
24. Answer keys never exposed on GET /{id} endpoint.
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
from app.models.remediation import (
    RemediationPlan, RemediationActivity,
    PLAN_NOT_STARTED, PLAN_IN_PROGRESS, PLAN_COMPLETED,
    ACTIVITY_NOT_STARTED, ACTIVITY_IN_PROGRESS, ACTIVITY_COMPLETED,
    PRIORITY_HIGH, PRIORITY_MEDIUM, TYPE_QUESTION_PRACTICE,
)
from app.models.reassessment import ReassessmentAttempt
from app.services import reassessment_service, skill_twin_service


REL_STRICT = "STRICT_PREREQUISITE"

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
        orig_request = c.request

        def request_with_dev_id(method, url, **kwargs):
            headers = dict(kwargs.pop("headers", None) or {})
            if "X-User-ID" not in headers:
                uid = (kwargs.get("params") or {}).get("user_id")
                if uid is None and "user_id=" in str(url):
                    from urllib.parse import parse_qs, urlparse
                    uid = (parse_qs(urlparse(str(url)).query).get("user_id") or [None])[0]
                if uid is not None:
                    headers["X-User-ID"] = str(uid)
            kwargs["headers"] = headers
            return orig_request(method, url, **kwargs)

        c.request = request_with_dev_id
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_counter = 0

def _next_id():
    global _counter
    _counter += 1
    return _counter


def _create_user(db, name="ReassStudent"):
    cid = _next_id()
    u = User(name=f"{name}_{cid}", email=f"reass_{cid}@example.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_skill(db, name, category="TestCat"):
    cid = _next_id()
    s = Skill(name=f"{name}_{cid}", category=category)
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
    total = alpha + beta
    k = alpha / total
    var = (alpha * beta) / (total ** 2 * (total + 1))
    return k, math.sqrt(var)


def _setup_skill_state(db, user_id, skill_id, alpha, beta, observed_count):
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


def _create_question(db, correct_answer="A", difficulty="easy", options=None):
    cid = _next_id()
    if options is None:
        options = ["A", "B", "C", "D"]
    q = Question(
        question_text=f"Question text {cid}",
        question_type="mcq",
        difficulty=difficulty,
        options=options,
        correct_answer=correct_answer,
        explanation=f"Explanation for question {cid}",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


def _create_question_for_skill(db, skill_id, correct_answer="A", difficulty="easy"):
    q = _create_question(db, correct_answer=correct_answer, difficulty=difficulty)
    qs = QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0)
    db.add(qs)
    db.commit()
    return q


def _create_remediation_plan(db, user_id, target_skill_id, prereq_skill_id=None, status=PLAN_IN_PROGRESS):
    plan = RemediationPlan(
        user_id=user_id,
        target_skill_id=target_skill_id,
        status=status,
        total_activities=2 if prereq_skill_id else 1,
        completed_activities=1 if status == PLAN_IN_PROGRESS else (2 if status == PLAN_COMPLETED else 0),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)

    seq = 1
    if prereq_skill_id:
        act1 = RemediationActivity(
            plan_id=plan.id,
            skill_id=prereq_skill_id,
            activity_type=TYPE_QUESTION_PRACTICE,
            title="Prerequisite Activity",
            priority=PRIORITY_HIGH,
            status=ACTIVITY_COMPLETED if status in [PLAN_IN_PROGRESS, PLAN_COMPLETED] else ACTIVITY_NOT_STARTED,
            order_index=seq,
            estimated_duration_minutes=15,
        )
        db.add(act1)
        seq += 1

    act2 = RemediationActivity(
        plan_id=plan.id,
        skill_id=target_skill_id,
        activity_type=TYPE_QUESTION_PRACTICE,
        title="Target Activity",
        priority=PRIORITY_MEDIUM,
        status=ACTIVITY_COMPLETED if status == PLAN_COMPLETED else ACTIVITY_NOT_STARTED,
        order_index=seq,
        estimated_duration_minutes=15,
    )
    db.add(act2)
    db.commit()
    db.refresh(plan)
    return plan


# ===========================================================================
# TEST CASES
# ===========================================================================

def test_01_start_reassessment_eligible_plan(client, db):
    """Test 1: Starting reassessment from an eligible remediation plan."""
    u = _create_user(db)
    s1 = _create_skill(db, "PrereqSkill")
    s2 = _create_skill(db, "TargetSkill")
    _create_edge(db, s1.id, s2.id)
    _setup_skill_state(db, u.id, s1.id, 4.0, 2.0, 4)
    _setup_skill_state(db, u.id, s2.id, 2.0, 1.0, 1)

    _create_question_for_skill(db, s1.id)
    _create_question_for_skill(db, s1.id)
    _create_question_for_skill(db, s2.id)

    plan = _create_remediation_plan(db, u.id, s2.id, s1.id, status=PLAN_IN_PROGRESS)

    resp = client.post(
        f"/api/reassessment/plans/{plan.id}/start",
        params={"user_id": u.id},
        json={"target_question_count": 4},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["remediation_plan_id"] == plan.id
    assert data["user_id"] == u.id
    assert data["attempt_number"] == 1
    assert data["total_questions"] >= 2
    assert "baseline_snapshot" in data


def test_02_reject_unauthorized_plan_access(client, db):
    """Test 2: Rejecting unauthorized plan access (403)."""
    u1 = _create_user(db)
    u2 = _create_user(db)
    s = _create_skill(db, "SkillA")
    plan = _create_remediation_plan(db, u1.id, s.id, status=PLAN_IN_PROGRESS)

    resp = client.post(
        f"/api/reassessment/plans/{plan.id}/start",
        params={"user_id": u2.id},
        json={"target_question_count": 4},
    )
    assert resp.status_code == 403
    assert "does not own plan" in resp.json()["detail"]


def test_03_reject_start_unstarted_plan(client, db):
    """Test 3: Rejecting start on an unstarted plan with 0 progress (400)."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_NOT_STARTED)

    resp = client.post(
        f"/api/reassessment/plans/{plan.id}/start",
        params={"user_id": u.id},
        json={},
    )
    assert resp.status_code == 400
    assert "not been started" in resp.json()["detail"].lower()


def test_04_selecting_questions_for_correct_skills(db):
    """Test 4: Questions selected exclusively map to skills addressed in the plan."""
    u = _create_user(db)
    s1 = _create_skill(db, "PrereqSkill")
    s2 = _create_skill(db, "TargetSkill")
    _create_edge(db, s1.id, s2.id)
    _setup_skill_state(db, u.id, s1.id, 4.0, 2.0, 4)
    _setup_skill_state(db, u.id, s2.id, 2.0, 1.0, 1)

    _create_question_for_skill(db, s1.id)
    _create_question_for_skill(db, s2.id)

    # Question for an unrelated skill
    s_other = _create_skill(db, "UnrelatedSkill")
    q_other = _create_question_for_skill(db, s_other.id)

    plan = _create_remediation_plan(db, u.id, s2.id, s1.id, status=PLAN_IN_PROGRESS)

    attempt, questions = reassessment_service.start_reassessment(
        db=db,
        plan_id=plan.id,
        user_id=u.id,
        target_question_count=4,
    )
    addressed_skill_ids = {s1.id, s2.id}
    for q in questions:
        mappings = db.query(QuestionSkill).filter(
            QuestionSkill.question_id == q.id,
            QuestionSkill.skill_id.in_(addressed_skill_ids),
        ).all()
        assert len(mappings) > 0
        assert q.id != q_other.id


def test_05_avoiding_duplicate_questions_in_session(db):
    """Test 5: Avoiding duplicate questions in one reassessment session."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 3.0, 3.0, 4)
    for _ in range(5):
        _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, questions = reassessment_service.start_reassessment(
        db=db,
        plan_id=plan.id,
        user_id=u.id,
        target_question_count=5,
    )
    q_ids = [q.id for q in questions]
    assert len(q_ids) == len(set(q_ids))


def test_06_prioritizing_unattempted_questions(db):
    """Test 6: Prioritizing unattempted questions over previously answered questions."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 3.0, 3.0, 4)

    q_prior = _create_question_for_skill(db, s.id)
    q_fresh1 = _create_question_for_skill(db, s.id)
    q_fresh2 = _create_question_for_skill(db, s.id)

    # Mark q_prior as previously answered
    sess = AssessmentSession(user_id=u.id, assessment_type="practice", status="completed")
    db.add(sess)
    db.commit()
    resp = Response(
        assessment_session_id=sess.id,
        question_id=q_prior.id,
        is_correct=True,
        is_answered=True,
        response_time_seconds=10,
    )
    db.add(resp)
    db.commit()

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, questions = reassessment_service.start_reassessment(
        db=db,
        plan_id=plan.id,
        user_id=u.id,
        target_question_count=2,
    )
    selected_ids = {q.id for q in questions}
    # Unattempted fresh questions must be preferred
    assert q_prior.id not in selected_ids or len(selected_ids) >= 3


def test_07_insufficient_question_bank_graceful(db):
    """Test 7: Handling insufficient question-bank content gracefully with clear error."""
    u = _create_user(db)
    empty_skill = _create_skill(db, "EmptySkill")
    plan = _create_remediation_plan(db, u.id, empty_skill.id, status=PLAN_COMPLETED)

    with pytest.raises(ValueError) as excinfo:
        reassessment_service.start_reassessment(
            db=db,
            plan_id=plan.id,
            user_id=u.id,
        )
    assert "No suitable questions found in the question bank" in str(excinfo.value)


def test_08_baseline_snapshot_correctness(db):
    """Test 8: Baseline snapshot correctness (alpha, beta, knowledge_estimate, uncertainty, obs count)."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, alpha=4.0, beta=2.0, observed_count=4)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    snap = attempt.baseline_snapshot[str(s.id)]
    assert float(snap["alpha"]) == 4.0
    assert float(snap["beta"]) == 2.0
    assert float(snap["knowledge_estimate"]) == pytest.approx(0.6667, abs=1e-3)
    assert float(snap["uncertainty"]) == pytest.approx(0.1782, abs=1e-3)
    assert snap["observed_response_count"] == 4
    assert snap["evidence_status"] == "AVAILABLE"


def test_09_baseline_immutability(db):
    """Test 9: Baseline immutability (does not mutate after new responses arrive)."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    orig_val = dict(attempt.baseline_snapshot[str(s.id)])

    # Direct mutation of skill state in DB
    st = db.query(SkillState).filter_by(user_id=u.id, skill_id=s.id).first()
    st.alpha = Decimal("10.0")
    st.knowledge_estimate = Decimal("0.90")
    db.commit()

    db.refresh(attempt)
    assert float(attempt.baseline_snapshot[str(s.id)]["alpha"]) == float(orig_val["alpha"])
    assert float(attempt.baseline_snapshot[str(s.id)]["knowledge_estimate"]) == float(orig_val["knowledge_estimate"])


def test_10_insufficient_baseline_evidence_flagged(db):
    """Test 10: Insufficient baseline evidence flagged as INSUFFICIENT_EVIDENCE."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    # Only 1 observation (< 3)
    _setup_skill_state(db, u.id, s.id, 2.0, 1.0, 1)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    snap = attempt.baseline_snapshot[str(s.id)]
    assert snap["observed_response_count"] == 1
    assert snap["evidence_status"] == "INSUFFICIENT_EVIDENCE"


def test_11_correct_answer_evaluation(client, db):
    """Test 11: Correct answer evaluated server-side."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    q = _create_question_for_skill(db, s.id, correct_answer="A")

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp = client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "is_answered": True},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["is_correct"] is True
    assert data["is_answered"] is True


def test_12_incorrect_answer_evaluation(client, db):
    """Test 12: Incorrect answer evaluated server-side."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    q = _create_question_for_skill(db, s.id, correct_answer="A")

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp = client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "B", "is_answered": True},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["is_correct"] is False


def test_13_skipped_answers_excluded_from_incorrect(client, db):
    """Test 13: Skipped answers excluded from incorrect counts and do not update Bayesian params."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st_before = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    alpha_before = float(st_before.alpha)
    beta_before = float(st_before.beta)
    obs_before = st_before.observed_response_count

    q = _create_question_for_skill(db, s.id, correct_answer="A")
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp = client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": None, "is_answered": False},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["is_answered"] is False
    assert data["is_correct"] is None

    db.refresh(st_before)
    assert float(st_before.alpha) == alpha_before
    assert float(st_before.beta) == beta_before
    assert st_before.observed_response_count == obs_before


def test_14_bayesian_alpha_increments_on_correct(client, db):
    """Test 14: Bayesian alpha increments on correct response."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    alpha_before = float(st.alpha)

    q = _create_question_for_skill(db, s.id, correct_answer="A")
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "is_answered": True},
    )
    db.refresh(st)
    assert float(st.alpha) == pytest.approx(alpha_before + 1.0, abs=1e-3)


def test_15_bayesian_beta_increments_on_incorrect(client, db):
    """Test 15: Bayesian beta increments on incorrect response."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    beta_before = float(st.beta)

    q = _create_question_for_skill(db, s.id, correct_answer="A")
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "B", "is_answered": True},
    )
    db.refresh(st)
    assert float(st.beta) == pytest.approx(beta_before + 1.0, abs=1e-3)


def test_16_duplicate_response_submission_idempotency(client, db):
    """Test 16: Duplicate response submission returns 400 and does not re-apply Bayesian update."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)

    q = _create_question_for_skill(db, s.id, correct_answer="A")
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp1 = client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "is_answered": True},
    )
    assert resp1.status_code == 201

    db.refresh(st)
    alpha_after_first = float(st.alpha)

    resp2 = client.post(
        f"/api/reassessment/{attempt.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "is_answered": True},
    )
    assert resp2.status_code == 400
    assert "already been answered" in resp2.json()["detail"].lower()

    db.refresh(st)
    assert float(st.alpha) == alpha_after_first


def test_17_skill_twin_not_mutated_on_reassessment_generation(db):
    """Test 17: Skill Twin parameters do NOT change when reassessment is generated."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st_before = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    k_before = float(st_before.knowledge_estimate)
    u_before = float(st_before.uncertainty)

    _create_question_for_skill(db, s.id)
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    reassessment_service.start_reassessment(db, plan.id, u.id)

    db.refresh(st_before)
    assert float(st_before.knowledge_estimate) == k_before
    assert float(st_before.uncertainty) == u_before


def test_18_skill_twin_not_mutated_on_empty_completion(client, db):
    """Test 18: Skill Twin parameters do NOT change when assessment is completed without responses."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    st_before = _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    alpha_before = float(st_before.alpha)

    _create_question_for_skill(db, s.id)
    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp = client.post(
        f"/api/reassessment/{attempt.id}/complete",
        params={"user_id": u.id},
    )
    assert resp.status_code == 200

    db.refresh(st_before)
    assert float(st_before.alpha) == alpha_before


def test_19_multiple_attempts_increment_attempt_number(db):
    """Test 19: Multiple reassessment attempts for the same plan increment attempt_number."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    _create_question_for_skill(db, s.id)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    att1, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    assert att1.attempt_number == 1
    reassessment_service.complete_reassessment(db, att1.id, u.id)

    att2, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    assert att2.attempt_number == 2


def test_20_historical_reports_remain_immutable(client, db):
    """Test 20: Historical reports remain immutable across subsequent attempts."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    _create_question_for_skill(db, s.id)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    att1, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    reassessment_service.complete_reassessment(db, att1.id, u.id)

    resp1 = client.get(f"/api/reassessment/{att1.id}", params={"user_id": u.id})
    assert resp1.status_code == 200
    report1_data = resp1.json()

    # Mutate skill state heavily
    st = db.query(SkillState).filter_by(user_id=u.id, skill_id=s.id).first()
    st.knowledge_estimate = Decimal("0.999")
    st.uncertainty = Decimal("0.001")
    db.commit()

    att2, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    reassessment_service.complete_reassessment(db, att2.id, u.id)

    resp1_again = client.get(f"/api/reassessment/{att1.id}", params={"user_id": u.id})
    assert resp1_again.status_code == 200
    assert resp1_again.json()["baseline_snapshot"] == report1_data["baseline_snapshot"]


def test_21_before_after_comparison_calculation(db):
    """Test 21: Before-and-after comparison calculation (delta K, delta uncertainty)."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    q1 = _create_question_for_skill(db, s.id, correct_answer="A")
    q2 = _create_question_for_skill(db, s.id, correct_answer="A")

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    reassessment_service.submit_reassessment_response(
        db, attempt.id, u.id, q1.id, "A", is_answered=True
    )
    reassessment_service.submit_reassessment_response(
        db, attempt.id, u.id, q2.id, "A", is_answered=True
    )

    completed_attempt = reassessment_service.complete_reassessment(db, attempt.id, u.id)
    report = reassessment_service.get_comparison_report(db, completed_attempt.id, u.id)

    arr_comp = next(c for c in report.skills_evaluated if c.skill_id == s.id)
    assert arr_comp.delta_knowledge_estimate > 0
    assert arr_comp.delta_uncertainty < 0
    assert arr_comp.reassessment_correct == 2


def test_22_status_estimated_improvement(db):
    """Test 22: Status assignment: ESTIMATED_IMPROVEMENT when delta K >= +0.05."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    # Start with lower knowledge: 2.0 / 4.0 -> k = 0.333
    _setup_skill_state(db, u.id, s.id, 2.0, 4.0, 4)
    q1 = _create_question_for_skill(db, s.id, correct_answer="A")
    q2 = _create_question_for_skill(db, s.id, correct_answer="A")
    q3 = _create_question_for_skill(db, s.id, correct_answer="A")

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    for q in [q1, q2, q3]:
        reassessment_service.submit_reassessment_response(
            db, attempt.id, u.id, q.id, "A", is_answered=True
        )

    completed_attempt = reassessment_service.complete_reassessment(db, attempt.id, u.id)
    report = reassessment_service.get_comparison_report(db, completed_attempt.id, u.id)

    comp = next(c for c in report.skills_evaluated if c.skill_id == s.id)
    assert comp.delta_knowledge_estimate >= 0.05
    assert comp.comparison_status == "ESTIMATED_IMPROVEMENT"
    assert "improvement" in comp.interpretation.lower()


def test_23_status_insufficient_comparison_evidence(db):
    """Test 23: Status assignment: INSUFFICIENT_COMPARISON_EVIDENCE when baseline insufficient."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    # Only 1 observation -> INSUFFICIENT_EVIDENCE baseline
    _setup_skill_state(db, u.id, s.id, 2.0, 1.0, 1)
    _create_question_for_skill(db, s.id)

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)
    completed_attempt = reassessment_service.complete_reassessment(db, attempt.id, u.id)
    report = reassessment_service.get_comparison_report(db, completed_attempt.id, u.id)

    comp = next(c for c in report.skills_evaluated if c.skill_id == s.id)
    assert comp.comparison_status == "INSUFFICIENT_COMPARISON_EVIDENCE"
    assert "insufficient" in comp.interpretation.lower()


def test_24_answer_keys_never_exposed(client, db):
    """Test 24: Answer keys and explanations are never exposed on GET /{id} endpoint."""
    u = _create_user(db)
    s = _create_skill(db, "SkillA")
    _setup_skill_state(db, u.id, s.id, 4.0, 2.0, 4)
    _create_question_for_skill(db, s.id, correct_answer="SECRET_A")

    plan = _create_remediation_plan(db, u.id, s.id, status=PLAN_IN_PROGRESS)
    attempt, _ = reassessment_service.start_reassessment(db, plan.id, u.id)

    resp = client.get(f"/api/reassessment/{attempt.id}", params={"user_id": u.id})
    assert resp.status_code == 200
    data = resp.json()

    for q in data["questions"]:
        assert "correct_answer" not in q or q.get("correct_answer") is None
        assert "explanation" not in q or q.get("explanation") is None
