"""
tests/test_mock_interview.py  —  Phase 14 Mock Interview Test Suite

Covers all 25 requirements:
  - Configuration validation (role, interview_type, difficulty, duration, count)
  - Question selection (no duplicates, insufficient availability error, persisted across refresh)
  - Hidden answer/reference protection before submission
  - Answer submission, duplicate submission rejection, unanswered handling
  - Deterministic evaluation, insufficient evidence handling, evaluation failure non-penalty
  - Interview completion, server-side deadline & expiry handling
  - Ownership validation, historical report retrieval
  - Skill Twin evidence eligibility, idempotency, primary-skill attribution
"""

import uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models.user import User
from app.models.role import Role
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.mock_interview import (
    InterviewSession,
    InterviewQuestion,
    InterviewAnswer,
    INTERVIEW_STATUS_IN_PROGRESS,
    INTERVIEW_STATUS_COMPLETED,
    INTERVIEW_STATUS_EXPIRED,
    EVAL_STATUS_EVALUATED,
    EVAL_STATUS_INSUFFICIENT_EVIDENCE,
    EVAL_STATUS_UNANSWERED,
    EVAL_STATUS_FAILED,
)
from app.services import mock_interview_service


SQLALCHEMY_DATABASE_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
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

def _create_user(db, name="Candidate"):
    u = User(name=name, email=f"{uuid.uuid4().hex[:8]}@test.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_role(db, name="Software Engineer"):
    r = Role(name=name, description="SWE Role")
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def _create_skill(db, name=None, category="Programming"):
    s = Skill(name=name or f"Skill_{uuid.uuid4().hex[:6]}", category=category)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_question(
    db,
    skill_ids,
    difficulty="medium",
    correct_answer="Hash map provides O(1) average lookup",
    explanation="A hash table maps keys via a hash function allowing constant average-time lookup.",
):
    q = Question(
        question_text=f"Explain concept {uuid.uuid4().hex[:6]} in detail?",
        question_type="mcq",
        difficulty=difficulty,
        options=["Option A", "Option B", correct_answer] if correct_answer else None,
        correct_answer=correct_answer,
        explanation=explanation,
    )
    db.add(q)
    db.flush()
    for idx, sid in enumerate(skill_ids):
        db.add(QuestionSkill(question_id=q.id, skill_id=sid, weight=1.0 if idx == 0 else 0.5))
    db.commit()
    db.refresh(q)
    return q


def _seed_questions(db, skill_id, count=6, difficulty="medium"):
    return [_create_question(db, [skill_id], difficulty=difficulty) for _ in range(count)]


# ---------------------------------------------------------------------------
# Tests (1 - 24)
# ---------------------------------------------------------------------------

def test_01_valid_interview_creation_and_02_config(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=5, difficulty="easy")

    res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={
            "role_id": r.id,
            "interview_type": "technical",
            "difficulty": "easy",
            "total_questions": 5,
            "duration_minutes": 30,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == INTERVIEW_STATUS_IN_PROGRESS
    assert data["total_questions"] == 5
    assert data["duration_minutes"] == 30
    assert len(data["questions"]) == 5


def test_03_invalid_role_rejected(client, db):
    u = _create_user(db)
    res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={"role_id": 99999, "interview_type": "technical", "difficulty": "easy", "total_questions": 5, "duration_minutes": 30},
    )
    assert res.status_code == 400


def test_04_invalid_interview_type_rejected(client, db):
    u = _create_user(db)
    r = _create_role(db)
    res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={"role_id": r.id, "interview_type": "behavioral_magic", "difficulty": "easy", "total_questions": 5, "duration_minutes": 30},
    )
    assert res.status_code == 400


def test_05_invalid_duration_rejected(client, db):
    u = _create_user(db)
    r = _create_role(db)
    res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={"role_id": r.id, "interview_type": "technical", "difficulty": "easy", "total_questions": 5, "duration_minutes": 1},
    )
    assert res.status_code == 422


def test_06_question_selection_and_07_no_duplicates(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Arrays", category="DSA")
    _create_question(db, [s.id], difficulty="easy")
    _create_question(db, [s.id], difficulty="medium")
    _create_question(db, [s.id], difficulty="hard")
    _create_question(db, [s.id], difficulty="easy")
    _create_question(db, [s.id], difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "dsa", "mixed", 5, 30)
    q_ids = [iq.question_id for iq in interview.interview_questions]
    assert len(q_ids) == 5
    assert len(set(q_ids)) == 5


def test_08_insufficient_question_availability_raises_error(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Graphs", category="DSA")
    _seed_questions(db, s.id, count=2, difficulty="hard")

    res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={"role_id": r.id, "interview_type": "dsa", "difficulty": "hard", "total_questions": 5, "duration_minutes": 30},
    )
    assert res.status_code == 400
    assert "Insufficient questions" in res.json()["detail"]


def test_09_and_19_ownership_validation(client, db):
    u1 = _create_user(db, "Owner")
    u2 = _create_user(db, "Intruder")
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=5, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u1.id, r.id, "technical", "medium", 5, 30)

    assert client.get(f"/api/mock-interviews/{interview.id}", params={"user_id": u2.id}).status_code == 403
    assert client.post(f"/api/mock-interviews/{interview.id}/complete", params={"user_id": u2.id}).status_code == 403
    assert client.get(f"/api/mock-interviews/{interview.id}/report", params={"user_id": u2.id}).status_code == 403


def test_10_session_persistence_after_refresh(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "SQL", category="Databases")
    _seed_questions(db, s.id, count=5, difficulty="easy")

    start_res = client.post(
        "/api/mock-interviews/start",
        params={"user_id": u.id},
        json={"role_id": r.id, "interview_type": "technical", "difficulty": "easy", "total_questions": 5, "duration_minutes": 30},
    ).json()

    # Subsequent GET (browser refresh) returns exact same sequence & questions
    refresh_res = client.get(f"/api/mock-interviews/{start_res['id']}", params={"user_id": u.id}).json()
    assert [q["question_id"] for q in refresh_res["questions"]] == [q["question_id"] for q in start_res["questions"]]


def test_11_answer_submission_and_12_duplicate_rejected(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=5, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "medium", 5, 30)
    iq_id = interview.interview_questions[0].id

    r1 = client.post(
        f"/api/mock-interviews/{interview.id}/answers",
        params={"user_id": u.id},
        json={
            "interview_question_id": iq_id,
            "answer_text": "Hash map provides O(1) average lookup because keys map via a hash function.",
            "is_answered": True,
        },
    )
    assert r1.status_code == 201
    assert r1.json()["evaluation_status"] == EVAL_STATUS_EVALUATED
    assert r1.json()["score"] >= 6.0

    # Duplicate submission / modification rejected
    r2 = client.post(
        f"/api/mock-interviews/{interview.id}/answers",
        params={"user_id": u.id},
        json={"interview_question_id": iq_id, "answer_text": "Changed answer", "is_answered": True},
    )
    assert r2.status_code == 400


def test_13_unanswered_questions_handled_separately(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "OS", category="Operating Systems")
    _seed_questions(db, s.id, count=3, difficulty="easy")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "cs_fundamentals", "easy", 3, 15)
    # Answer only 1 of 3
    iq_id = interview.interview_questions[0].id
    client.post(
        f"/api/mock-interviews/{interview.id}/answers",
        params={"user_id": u.id},
        json={"interview_question_id": iq_id, "answer_text": "Hash map provides O(1) average lookup because of hash function.", "is_answered": True},
    )

    rep = client.post(f"/api/mock-interviews/{interview.id}/complete", params={"user_id": u.id}).json()
    assert rep["answered_count"] == 1
    assert rep["unanswered_count"] == 2
    unanswered_items = [q for q in rep["per_question_evaluations"] if q["evaluation_status"] == EVAL_STATUS_UNANSWERED]
    assert len(unanswered_items) == 2
    assert all(q["score"] is None for q in unanswered_items)


def test_14_and_15_insufficient_evaluation_evidence(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    # Create questions without correct_answer or explanation
    for _ in range(3):
        _create_question(db, [s.id], difficulty="easy", correct_answer=None, explanation=None)

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    iq_id = interview.interview_questions[0].id
    ans = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iq_id, "Some thoughtful explanation here.", is_answered=True
    )
    assert ans.evaluation_status == EVAL_STATUS_INSUFFICIENT_EVIDENCE
    assert ans.score is None
    assert ans.skill_twin_eligible is False


def test_16_complete_and_17_18_deadline_expiration(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=3, difficulty="easy")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    # Force expiry on server
    interview.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()

    # Submitting after deadline is rejected and finalizes interview as EXPIRED
    iq_id = interview.interview_questions[0].id
    res = client.post(
        f"/api/mock-interviews/{interview.id}/answers",
        params={"user_id": u.id},
        json={"interview_question_id": iq_id, "answer_text": "Too late", "is_answered": True},
    )
    assert res.status_code == 400
    assert "EXPIRED" in res.json()["detail"]

    db.refresh(interview)
    assert interview.status == INTERVIEW_STATUS_EXPIRED


def test_20_historical_report_retrieval_and_list(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=3, difficulty="easy")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    client.post(f"/api/mock-interviews/{interview.id}/complete", params={"user_id": u.id})

    hist = client.get("/api/mock-interviews", params={"user_id": u.id}).json()
    assert len(hist) == 1
    assert hist[0]["id"] == interview.id
    assert hist[0]["status"] == INTERVIEW_STATUS_COMPLETED

    rep = client.get(f"/api/mock-interviews/{interview.id}/report", params={"user_id": u.id})
    assert rep.status_code == 200
    assert rep.json()["interview_id"] == interview.id


def test_21_hidden_reference_answer_protection_before_submission(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    for _ in range(3):
        _create_question(db, [s.id], difficulty="easy", correct_answer="SECRET_KEY_42", explanation="SECRET_EXP_99")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    res = client.get(f"/api/mock-interviews/{interview.id}", params={"user_id": u.id})
    assert res.status_code == 200
    assert "SECRET_KEY_42" not in res.text
    assert "SECRET_EXP_99" not in res.text


def test_22_and_23_mock_interview_never_updates_skill_twin_and_preserves_analytics(db):
    """
    Verifies that high-scoring, low-scoring, contradictory, and borderline EVALUATED
    interview answers NEVER increment SkillState alpha or beta, even on reprocessing,
    while interview scores, feedback, and report analytics remain persisted.
    """
    from decimal import Decimal
    u = _create_user(db)
    r = _create_role(db)
    s_primary = _create_skill(db, "Hashing", category="DSA")
    s_secondary = _create_skill(db, "Arrays", category="DSA")

    # Pre-seed SkillState to verify neither alpha nor beta changes from prior (2.0, 2.0)
    st_primary = SkillState(
        user_id=u.id,
        skill_id=s_primary.id,
        alpha=Decimal("2.0"),
        beta=Decimal("2.0"),
        knowledge_estimate=Decimal("0.5"),
        uncertainty=Decimal("0.223607"),
        observed_response_count=0,
    )
    db.add(st_primary)
    db.commit()

    q_high = _create_short_answer_question(db, s_primary.id, difficulty="medium")
    q_low = _create_short_answer_question(db, s_primary.id, difficulty="medium")
    q_contra = _create_short_answer_question(db, s_primary.id, difficulty="medium")
    q_border = _create_short_answer_question(db, s_primary.id, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "dsa", "medium", 4, 30)
    iqs = {iq.question_id: iq.id for iq in interview.interview_questions}

    # 1. High-scoring EVALUATED answer -> does NOT increment alpha
    ans_high = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iqs[q_high.id],
        "Chaining uses linked lists per bucket while open addressing probes alternative slots in the array for O(1) average lookup under low load factor.",
        is_answered=True,
    )
    assert ans_high.evaluation_status == EVAL_STATUS_EVALUATED
    assert ans_high.score is not None and ans_high.score >= 7.0
    assert ans_high.skill_twin_eligible is False
    assert ans_high.skill_twin_processed is False

    # 2. Low-scoring EVALUATED answer -> does NOT increment beta
    ans_low = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iqs[q_low.id],
        "Completely unrelated explanation about databases and web servers.",
        is_answered=True,
    )
    assert ans_low.evaluation_status == EVAL_STATUS_EVALUATED
    assert ans_low.score == 0.0
    assert ans_low.skill_twin_eligible is False
    assert ans_low.skill_twin_processed is False

    # 3. Contradictory answer -> does NOT increment beta
    ans_contra = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iqs[q_contra.id],
        "A hash table does not use chaining and never uses open addressing or buckets.",
        is_answered=True,
    )
    assert ans_contra.evaluation_metadata["contradiction_detected"] is True
    assert ans_contra.skill_twin_eligible is False

    # 4. Borderline answer -> does NOT update either parameter
    ans_border = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iqs[q_border.id],
        "Chaining handles collisions using buckets when keys collide in a table.",
        is_answered=True,
    )
    assert ans_border.skill_twin_eligible is False

    # 5. Reprocessing ans_high or retrieving report never touches SkillState
    mock_interview_service.apply_interview_answer_to_skill_twin(db, u.id, q_high.id, ans_high)
    mock_interview_service.complete_mock_interview(db, interview.id, u.id)
    rep = mock_interview_service.get_mock_interview_report(db, interview.id, u.id)

    db.refresh(st_primary)
    assert float(st_primary.alpha) == 2.0
    assert float(st_primary.beta) == 2.0
    assert st_primary.observed_response_count == 0
    assert db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s_secondary.id).first() is None

    # 6. Interview scores and feedback remain persisted and available in report
    assert rep.overall_score is not None
    assert rep.answered_count == 4
    assert len(rep.per_question_evaluations) == 4
    assert "evaluation_criteria" not in rep.model_dump_json()


def test_24_evaluation_failure_does_not_penalize_student(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=3, difficulty="easy")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    iq = interview.interview_questions[0]

    def broken_eval(**kwargs):
        raise RuntimeError("Evaluator service crashed")

    ans = mock_interview_service.submit_interview_answer(
        db, interview.id, u.id, iq.id, "Valid student answer", is_answered=True, evaluator_fn=broken_eval
    )
    assert ans.evaluation_status == EVAL_STATUS_FAILED
    assert ans.score is None
    assert ans.skill_twin_eligible is False
    assert db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first() is None


# ---------------------------------------------------------------------------
# Evaluation Quality & Descriptive Question Audit Tests (25 - 34)
# ---------------------------------------------------------------------------

def _create_short_answer_question(db, skill_id: int, difficulty="medium"):
    q = Question(
        question_text="Explain how a hash table handles collisions with chaining vs open addressing.",
        question_type="short_answer",
        difficulty=difficulty,
        options=None,
        correct_answer="Chaining uses linked lists per bucket while open addressing probes alternative slots in the array.",
        explanation="Both achieve O(1) average lookup under low load factor.",
        evaluation_criteria={
            "key_concepts": ["chaining", "open", "addressing", "buckets", "o(1)", "load", "factor"],
            "synonyms": {
                "linear probing": "open addressing",
                "constant time": "o(1)",
                "linked list": "chaining",
            },
            "problem_solving_applicable": True,
        },
    )
    db.add(q)
    db.flush()
    db.add(QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0))
    db.commit()
    db.refresh(q)
    return q


def test_25_keyword_stuffing_flagged_and_not_rewarded(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "Hashing", category="DSA")
    q = _create_short_answer_question(db, s.id)

    stuffed = "chaining chaining chaining buckets buckets o(1) o(1) open addressing open addressing open addressing"
    res = evaluate_interview_answer(q, stuffed, is_answered=True, skill_names=["Hashing"])
    assert res.evaluation_metadata["keyword_stuffing_detected"] is True
    assert res.feedback["explanation_quality"] == 0.0
    assert res.evaluation_status == "PARTIALLY_ASSESSABLE"


def test_26_correct_answer_with_alternative_wording_via_synonyms(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "Hashing", category="DSA")
    q = _create_short_answer_question(db, s.id)

    alt_ans = (
        "When collisions happen, a linked list per slot or linear probing inside the array "
        "maintains constant time average lookup because load factor stays bounded."
    )
    res = evaluate_interview_answer(q, alt_ans, is_answered=True, skill_names=["Hashing"])
    assert res.evaluation_status == EVAL_STATUS_EVALUATED
    assert res.score >= 7.0


def test_27_irrelevant_long_answer_scores_zero(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "Hashing", category="DSA")
    q = _create_short_answer_question(db, s.id)

    irrelevant = (
        "The weather today is sunny and pleasant with gentle breezes blowing across the green valley. "
        "Many people enjoy walking in the park during the afternoon while listening to music."
    )
    res = evaluate_interview_answer(q, irrelevant, is_answered=True, skill_names=["Hashing"])
    assert res.feedback["technical_correctness"] == 0.0
    assert res.feedback["explanation_quality"] == 0.0
    assert res.score == 0.0


def test_28_contradictory_answer_penalized(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "Hashing", category="DSA")
    q = _create_short_answer_question(db, s.id)

    contradictory = (
        "A hash table does not use chaining and never uses open addressing or buckets; "
        "it cannot achieve o(1) lookup."
    )
    res = evaluate_interview_answer(q, contradictory, is_answered=True, skill_names=["Hashing"])
    assert res.evaluation_metadata["contradiction_detected"] is True
    assert res.feedback["technical_correctness"] == 0.0
    assert res.score == 0.0


def test_29_empty_and_very_short_answers(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "Hashing", category="DSA")
    q = _create_short_answer_question(db, s.id)

    r_empty = evaluate_interview_answer(q, "   ", is_answered=True)
    assert r_empty.evaluation_status == EVAL_STATUS_UNANSWERED
    assert r_empty.score is None

    r_short = evaluate_interview_answer(q, "arrays", is_answered=True)
    assert r_short.evaluation_status == EVAL_STATUS_INSUFFICIENT_EVIDENCE
    assert r_short.score is None


def test_30_short_answer_selection_prioritized_and_hidden_criteria_protected(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Hashing", category="DSA")
    _seed_questions(db, s.id, count=3, difficulty="medium")
    sa = _create_short_answer_question(db, s.id, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "dsa", "medium", 3, 30)
    res = client.get(f"/api/mock-interviews/{interview.id}", params={"user_id": u.id})
    assert res.status_code == 200
    questions = res.json()["questions"]
    assert questions[0]["question_id"] == sa.id
    assert questions[0]["question_type"] == "short_answer"
    assert "evaluation_criteria" not in res.text


def test_31_unsupported_question_types_excluded(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python", category="Programming")
    _seed_questions(db, s.id, count=3, difficulty="easy")

    unsupported = Question(
        question_text="Unsupported audio question",
        question_type="audio_only",
        difficulty="easy",
        correct_answer="N/A",
    )
    db.add(unsupported)
    db.flush()
    db.add(QuestionSkill(question_id=unsupported.id, skill_id=s.id, weight=1.0))
    db.commit()

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "technical", "easy", 3, 15)
    selected_ids = {iq.question_id for iq in interview.interview_questions}
    assert unsupported.id not in selected_ids


def test_32_borderline_lexical_score_does_not_update_skill_twin(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Hashing", category="DSA")
    for _ in range(3):
        _create_short_answer_question(db, s.id, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "dsa", "medium", 3, 30)
    iq = interview.interview_questions[0]

    # Partial answer hitting only 2 concepts -> borderline (~4.5/10), should NOT penalize Skill Twin beta
    partial = "Chaining handles collisions using buckets when keys collide in a table."
    ans = mock_interview_service.submit_interview_answer(db, interview.id, u.id, iq.id, partial, is_answered=True)
    assert ans.evaluation_status == EVAL_STATUS_EVALUATED
    assert ans.skill_twin_eligible is False
    assert db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first() is None


def test_33_non_applicable_problem_solving_scales_max_score_to_8(db):
    from app.services.interview_evaluator import evaluate_interview_answer
    s = _create_skill(db, "OOP", category="OOP")
    q = Question(
        question_text="What is method overloading?",
        question_type="short_answer",
        difficulty="easy",
        correct_answer="Method overloading uses the same name with different parameter signatures at compile time.",
        explanation="Resolved at compile time.",
        evaluation_criteria={
            "key_concepts": ["overloading", "parameter", "compile"],
            "problem_solving_applicable": False,
        },
    )
    db.add(q)
    db.flush()
    db.add(QuestionSkill(question_id=q.id, skill_id=s.id, weight=1.0))
    db.commit()

    res = evaluate_interview_answer(
        q,
        "Method overloading uses the same method name with different parameter signatures at compile time.",
        is_answered=True,
    )
    assert res.max_score == 8.0
    assert res.feedback["problem_solving_approach"] is None


def test_34_short_answer_not_selected_for_incompatible_interview_type(db):
    """Verify DSA interviews do not select Operating Systems short_answer questions."""
    u = _create_user(db)
    r = _create_role(db)
    s_dsa = _create_skill(db, "Hashing", category="DSA")
    s_os = _create_skill(db, "Operating Systems", category="Operating Systems")

    _seed_questions(db, s_dsa.id, count=3, difficulty="medium")
    q_os_sa = _create_short_answer_question(db, s_os.id, difficulty="medium")

    interview = mock_interview_service.start_mock_interview(db, u.id, r.id, "dsa", "medium", 3, 30)
    selected_ids = {iq.question_id for iq in interview.interview_questions}
    assert q_os_sa.id not in selected_ids
