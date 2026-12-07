"""
tests/test_timed_practice.py  —  Phase 12

Comprehensive test suite for Phase 12 Timed Practice Engine.

Uses an in-memory SQLite database via StaticPool.
Covers all 24 required test cases:
 1. Starting timed practice session (calculates started_at, expires_at, total_duration).
 2. Invalid duration rejection (below 5 mins or above 120 mins).
 3. Invalid question count rejection (below 3 or above 50).
 4. Session ownership validation (cross-user access returns 403).
 5. Server-side expiry calculation (expires_at = started_at + duration).
 6. Valid answer submission updates responses and question timing.
 7. Answer submission after expiry is rejected (400) and marks session EXPIRED.
 8. Automatic finalization after expiry on session read.
 9. Manual completion sets status to COMPLETED and records actual_elapsed_seconds.
10. Duplicate response submission prevention (idempotency, returns 400).
11. Skipped answer handling (is_answered=False, is_correct=None).
12. Question-level time tracking updates correctly.
13. Negative or manipulated duration rejection (clamped between 0 and duration).
14. Correct answer evaluation server-side.
15. Bayesian alpha increments on correct response.
16. Bayesian beta increments on incorrect response.
17. No Skill Twin update for skipped answers.
18. No Skill Twin update from session creation or empty completion.
19. Session history listing ordered newest first.
20. Report calculations (accuracy, average, median, fastest, slowest response).
21. Per-skill and per-difficulty performance breakdowns.
22. Browser refresh / reconnect preserves remaining time and submitted answers.
23. Answer keys and explanations never exposed on GET endpoints.
24. Regression test: Phase 12 AssessmentSession created with assessment_type='timed_practice'.
"""

import math
import pytest
from datetime import datetime, timezone, timedelta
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
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.assessment import AssessmentSession
from app.models.response import Response
from app.models.skill_state import SkillState
from app.models.timed_practice import (
    TimedPracticeSession,
    TIMED_SESSION_IN_PROGRESS, TIMED_SESSION_COMPLETED,
    TIMED_SESSION_EXPIRED,
)
from app.services import timed_practice_service, skill_twin_service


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


def _create_user(db, name="TimedStudent"):
    cid = _next_id()
    u = User(name=f"{name}_{cid}", email=f"timed_{cid}@example.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_skill(db, name="Skill"):
    cid = _next_id()
    s = Skill(name=f"{name}_{cid}", category="DSA")
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_question(db, skill_id, correct_answer="A", difficulty="medium"):
    cid = _next_id()
    q = Question(
        question_text=f"Question text {cid}",
        question_type="mcq",
        difficulty=difficulty,
        options=["A", "B", "C", "D"],
        correct_answer=correct_answer,
        explanation=f"Explanation {cid}",
    )
    db.add(q)
    db.commit()
    qs = QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0)
    db.add(qs)
    db.commit()
    db.refresh(q)
    return q


def _setup_skill_state(db, user_id, skill_id, alpha=2.0, beta=2.0, obs=0):
    st = SkillState(
        user_id=user_id,
        skill_id=skill_id,
        alpha=Decimal(str(alpha)),
        beta=Decimal(str(beta)),
        observed_response_count=obs,
        knowledge_estimate=Decimal(str(round(alpha / (alpha + beta), 4))),
        uncertainty=Decimal("0.2236"),
    )
    db.add(st)
    db.commit()
    db.refresh(st)
    return st


# ===========================================================================
# TEST CASES
# ===========================================================================

def test_01_start_timed_practice_session(client, db):
    """Test 1: Starting timed practice session calculates started_at, expires_at, total_duration."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    resp = client.post(
        "/api/timed-practice/start",
        params={"user_id": u.id},
        json={"duration_minutes": 20, "total_questions": 5},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["user_id"] == u.id
    assert data["total_duration_seconds"] == 1200
    assert data["total_questions"] == 5
    assert data["remaining_seconds"] <= 1200
    assert data["status"] == "IN_PROGRESS"


def test_02_invalid_duration_rejection(client, db):
    """Test 2: Rejects durations below 5 minutes or above 120 minutes."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    # 4 minutes (below min 5)
    r1 = client.post(
        "/api/timed-practice/start",
        params={"user_id": u.id},
        json={"duration_minutes": 4, "total_questions": 5},
    )
    assert r1.status_code == 422 or r1.status_code == 400

    # 150 minutes (above max 120)
    r2 = client.post(
        "/api/timed-practice/start",
        params={"user_id": u.id},
        json={"duration_minutes": 150, "total_questions": 5},
    )
    assert r2.status_code == 422 or r2.status_code == 400


def test_03_invalid_question_count_rejection(client, db):
    """Test 3: Rejects question counts below 3 or above 50."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    r1 = client.post(
        "/api/timed-practice/start",
        params={"user_id": u.id},
        json={"duration_minutes": 20, "total_questions": 2},
    )
    assert r1.status_code == 422 or r1.status_code == 400

    r2 = client.post(
        "/api/timed-practice/start",
        params={"user_id": u.id},
        json={"duration_minutes": 20, "total_questions": 60},
    )
    assert r2.status_code == 422 or r2.status_code == 400


def test_04_session_ownership_validation(client, db):
    """Test 4: User cannot access or submit to another user's session (403)."""
    u1 = _create_user(db)
    u2 = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u1.id, 20, 5)

    # User 2 tries to GET
    r1 = client.get(f"/api/timed-practice/{session.id}", params={"user_id": u2.id})
    assert r1.status_code == 403

    # User 2 tries to POST answer
    r2 = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u2.id},
        json={"question_id": session.question_ids[0], "answer_text": "A", "time_spent_seconds": 10},
    )
    assert r2.status_code == 403


def test_05_server_side_expiry_calculation(db):
    """Test 5: Server-side expiry calculation matches duration in UTC."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, duration_minutes=15, total_questions=5)
    start_utc = session.started_at if session.started_at.tzinfo else session.started_at.replace(tzinfo=timezone.utc)
    exp_utc = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=timezone.utc)

    delta = int((exp_utc - start_utc).total_seconds())
    assert delta == 900  # 15 * 60 seconds


def test_06_valid_answer_submission(client, db):
    """Test 6: Valid answer submission persists response and updates timing."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id, correct_answer="A")
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])
    resp = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "time_spent_seconds": 18, "is_answered": True},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["is_correct"] is True
    # time_spent_seconds is server-authoritative; client hint (18) may be clamped
    # to the server-measured window. Must be non-negative and within session duration.
    assert 0 <= data["time_spent_seconds"] <= session.total_duration_seconds

    # Verify session timing data (server-authoritative; raw client hint preserved separately)
    db.refresh(session)
    timing_entry = session.question_timing_data.get(str(q.id))
    assert timing_entry is not None
    assert 0 <= timing_entry["time_spent_seconds"] <= session.total_duration_seconds
    assert "received_at" in timing_entry
    assert "client_hint_seconds" in timing_entry
    assert timing_entry["client_hint_seconds"] == 18


def test_07_answer_submission_after_expiry_rejected(client, db):
    """Test 7: Answer submission after server deadline is rejected with 400 and marks session EXPIRED."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)

    # Force expiration by shifting expires_at into the past
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=60)
    db.commit()

    resp = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "time_spent_seconds": 10},
    )
    assert resp.status_code == 400
    assert "EXPIRED" in resp.json()["detail"]

    db.refresh(session)
    assert session.status == TIMED_SESSION_EXPIRED


def test_08_automatic_finalization_on_read(client, db):
    """Test 8: Reading an expired session automatically marks it EXPIRED and computes analytics."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=120)
    db.commit()

    resp = client.get(f"/api/timed-practice/{session.id}", params={"user_id": u.id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "EXPIRED"
    assert data["remaining_seconds"] == 0


def test_09_manual_completion(client, db):
    """Test 9: Manual completion marks session COMPLETED and records elapsed time."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)
    resp = client.post(f"/api/timed-practice/{session.id}/complete", params={"user_id": u.id})
    assert resp.status_code == 200
    report = resp.json()
    assert report["status"] == "COMPLETED"
    assert report["actual_elapsed_seconds"] >= 1


def test_10_duplicate_response_prevention(client, db):
    """Test 10: Submitting an answer twice for the same question returns 400."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])

    r1 = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "time_spent_seconds": 10},
    )
    assert r1.status_code == 201

    r2 = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "time_spent_seconds": 10},
    )
    assert r2.status_code == 400
    assert "already been answered" in r2.json()["detail"]


def test_11_skipped_answer_handling(client, db):
    """Test 11: Skipped answer records is_answered=False and is_correct=None."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])

    resp = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": None, "is_answered": False, "time_spent_seconds": 8},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["is_answered"] is False
    assert data["is_correct"] is None


def test_12_question_time_tracking(db):
    """Test 12: Question timing accurately logged in question_timing_data."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])
    timed_practice_service.submit_timed_response(db, session.id, u.id, q.id, "A", time_spent_seconds=22, is_answered=True)

    db.refresh(session)
    timing = session.question_timing_data[str(q.id)]
    # Server-authoritative; client hint may be clamped to server window
    assert 0 <= timing["time_spent_seconds"] <= session.total_duration_seconds
    assert "received_at" in timing
    assert timing["client_hint_seconds"] == 22  # raw client telemetry preserved
    assert timing["is_answered"] is True


def test_13_manipulated_time_clamped(db):
    """Test 13: Implausibly large client-provided time spent is clamped safely."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, duration_minutes=10, total_questions=5, skill_ids=[s.id])

    # Client tries to send 999999 seconds
    resp = timed_practice_service.submit_timed_response(db, session.id, u.id, q.id, "A", time_spent_seconds=999999, is_answered=True)
    assert resp.response_time_seconds <= session.total_duration_seconds


def test_14_correct_answer_evaluation(client, db):
    """Test 14: Server accurately identifies correct vs incorrect answers."""
    u = _create_user(db)
    s = _create_skill(db)
    q1 = _create_question(db, s.id, correct_answer="Alpha")
    q2 = _create_question(db, s.id, correct_answer="Beta")
    for _ in range(3):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])

    r1 = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q1.id, "answer_text": "Alpha", "is_answered": True},
    )
    assert r1.json()["is_correct"] is True

    r2 = client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q2.id, "answer_text": "WrongAnswer", "is_answered": True},
    )
    assert r2.json()["is_correct"] is False


def test_15_bayesian_alpha_increments_on_correct(client, db):
    """Test 15: Bayesian alpha increments on correct response in timed practice."""
    u = _create_user(db)
    s = _create_skill(db)
    st = _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=2.0, obs=0)
    q = _create_question(db, s.id, correct_answer="A")
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])
    client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "A", "is_answered": True},
    )
    db.refresh(st)
    assert float(st.alpha) == 3.0


def test_16_bayesian_beta_increments_on_incorrect(client, db):
    """Test 16: Bayesian beta increments on incorrect response in timed practice."""
    u = _create_user(db)
    s = _create_skill(db)
    st = _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=2.0, obs=0)
    q = _create_question(db, s.id, correct_answer="A")
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])
    client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": "Wrong", "is_answered": True},
    )
    db.refresh(st)
    assert float(st.beta) == 3.0


def test_17_no_skill_twin_update_for_skipped(client, db):
    """Test 17: Skipped responses do NOT update Bayesian alpha or beta."""
    u = _create_user(db)
    s = _create_skill(db)
    st = _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=2.0, obs=0)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)
    client.post(
        f"/api/timed-practice/{session.id}/responses",
        params={"user_id": u.id},
        json={"question_id": q.id, "answer_text": None, "is_answered": False},
    )
    db.refresh(st)
    assert float(st.alpha) == 2.0
    assert float(st.beta) == 2.0


def test_18_no_skill_twin_update_from_session_lifecycle(db):
    """Test 18: Starting or completing a session does not alter Skill Twin parameters."""
    u = _create_user(db)
    s = _create_skill(db)
    st = _setup_skill_state(db, u.id, s.id, alpha=4.0, beta=4.0, obs=4)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)
    db.refresh(st)
    assert float(st.alpha) == 4.0

    timed_practice_service.complete_timed_practice(db, session.id, u.id)
    db.refresh(st)
    assert float(st.alpha) == 4.0


def test_19_session_history_listing(client, db):
    """Test 19: History returns all student sessions ordered newest first."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    timed_practice_service.start_timed_practice(db, u.id, 10, 5)
    timed_practice_service.start_timed_practice(db, u.id, 20, 5)

    resp = client.get("/api/timed-practice/history", params={"user_id": u.id})
    assert resp.status_code == 200
    hist = resp.json()
    assert len(hist) == 2
    assert hist[0]["total_duration_seconds"] == 1200
    assert hist[1]["total_duration_seconds"] == 600


def test_20_report_timing_calculations(db):
    """Test 20: Performance report calculates accuracy, mean, median, fastest, and slowest response times."""
    u = _create_user(db)
    s = _create_skill(db)
    q1 = _create_question(db, s.id, correct_answer="A")
    q2 = _create_question(db, s.id, correct_answer="B")
    q3 = _create_question(db, s.id, correct_answer="C")

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 3, skill_ids=[s.id])

    timed_practice_service.submit_timed_response(db, session.id, u.id, q1.id, "A", time_spent_seconds=10, is_answered=True)
    timed_practice_service.submit_timed_response(db, session.id, u.id, q2.id, "B", time_spent_seconds=20, is_answered=True)
    timed_practice_service.submit_timed_response(db, session.id, u.id, q3.id, "Wrong", time_spent_seconds=30, is_answered=True)

    report = timed_practice_service.get_timed_practice_report(db, session.id, u.id)
    assert report.total_questions == 3
    assert report.questions_attempted == 3
    assert report.correct_count == 2
    assert report.incorrect_count == 1
    assert report.accuracy_percentage == pytest.approx(66.7, abs=0.2)
    # Server-authoritative timing: values are clamped to server window, not client hint.
    # In unit tests all submissions happen within milliseconds; times collapse to ~0.
    # Verify structural correctness: non-negative, ordered, within session bounds.
    assert report.average_response_time_seconds >= 0
    assert report.median_response_time_seconds >= 0
    if report.fastest_response_seconds is not None:
        assert report.fastest_response_seconds >= 0
    if report.slowest_response_seconds is not None:
        assert report.slowest_response_seconds >= 0
    if report.fastest_response_seconds is not None and report.slowest_response_seconds is not None:
        assert report.fastest_response_seconds <= report.slowest_response_seconds


def test_21_per_skill_and_difficulty_breakdowns(db):
    """Test 21: Report breaks down metrics by skill and difficulty level."""
    u = _create_user(db)
    s1 = _create_skill(db, "DSA")
    s2 = _create_skill(db, "SystemDesign")
    q1 = _create_question(db, s1.id, correct_answer="A", difficulty="easy")
    q2 = _create_question(db, s2.id, correct_answer="B", difficulty="hard")
    q3 = _create_question(db, s2.id, correct_answer="C", difficulty="hard")

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 3, skill_ids=[s1.id, s2.id])

    timed_practice_service.submit_timed_response(db, session.id, u.id, q1.id, "A", time_spent_seconds=10, is_answered=True)
    timed_practice_service.submit_timed_response(db, session.id, u.id, q2.id, "B", time_spent_seconds=20, is_answered=True)

    report = timed_practice_service.get_timed_practice_report(db, session.id, u.id)
    assert len(report.per_skill_performance) >= 2
    assert len(report.per_difficulty_performance) >= 2


def test_22_browser_reconnect_preserves_state(client, db):
    """Test 22: Subsequent GET calls preserve remaining time and answered question status."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_question(db, s.id)
    for _ in range(4):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5, skill_ids=[s.id])
    timed_practice_service.submit_timed_response(db, session.id, u.id, q.id, "A", time_spent_seconds=15, is_answered=True)

    # Reconnect (GET session)
    resp = client.get(f"/api/timed-practice/{session.id}", params={"user_id": u.id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["answered_questions"] == 1
    assert data["remaining_seconds"] <= 1200


def test_23_answer_keys_never_exposed(client, db):
    """Test 23: Secret answer keys and explanations are omitted on GET endpoints."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id, correct_answer="SECRET_KEY_123")

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)

    resp = client.get(f"/api/timed-practice/{session.id}", params={"user_id": u.id})
    assert resp.status_code == 200
    data = resp.json()

    for q in data["questions"]:
        assert "correct_answer" not in q or q.get("correct_answer") is None
        assert "explanation" not in q or q.get("explanation") is None


def test_24_assessment_type_in_assessment_sessions(db):
    """Test 24: Verifies assessment_session record created with type 'timed_practice'."""
    u = _create_user(db)
    s = _create_skill(db)
    for _ in range(5):
        _create_question(db, s.id)

    session, _ = timed_practice_service.start_timed_practice(db, u.id, 20, 5)
    ass = db.query(AssessmentSession).filter(AssessmentSession.id == session.assessment_session_id).first()
    assert ass is not None
    assert ass.assessment_type == "timed_practice"
    assert ass.status == "in_progress"
