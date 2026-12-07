import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models import (
    User, Skill, Question, QuestionSkill
)

# ---------------------------------------------------------------------------
# In-memory SQLite database for tests
# ---------------------------------------------------------------------------
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def seed_diagnostic_data():
    db = TestingSessionLocal()
    try:
        user = User(name="Diagnostic User", email="diag@test.com")
        db.add(user)
        db.flush()

        skill = Skill(name="TestSkillDiag", category="Programming")
        db.add(skill)
        db.flush()

        q = Question(
            question_text="What is 5 + 5?",
            question_type="mcq",
            difficulty="easy",
            options=["5", "10", "15"],
            correct_answer="10",
            explanation="5 + 5 = 10",
        )
        db.add(q)
        db.flush()

        qs = QuestionSkill(question_id=q.id, skill_id=skill.id, weight=1.0)
        db.add(qs)
        
        db.commit()
        return {"user_id": user.id, "skill_id": skill.id, "question_id": q.id}
    finally:
        db.close()


def test_start_diagnostic_creates_session(client, seed_diagnostic_data):
    user_id = seed_diagnostic_data["user_id"]
    headers = {"X-User-ID": str(user_id)}
    response = client.post("/assessments/diagnostic/start", json={"user_id": user_id}, headers=headers)
    assert response.status_code == 201, response.text
    data = response.json()
    assert "assessment_session" in data
    assert "questions" in data
    assert data["assessment_session"]["assessment_type"] == "diagnostic"
    
    # Check no correct_answer exposed
    for q in data["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q

def test_diagnostic_submission_and_completion(client, seed_diagnostic_data):
    user_id = seed_diagnostic_data["user_id"]
    headers = {"X-User-ID": str(user_id)}
    response = client.post("/assessments/diagnostic/start", json={"user_id": user_id}, headers=headers)
    assert response.status_code == 201
    data = response.json()
    session_id = data["assessment_session"]["id"]
    questions = data["questions"]
    
    # Submit an answer
    q_id = questions[0]["id"]
    res = client.post(
        f"/assessments/{session_id}/responses",
        json={
            "question_id": q_id,
            "is_correct": False,
            "response_time_seconds": 15,
            "attempts": 1,
            "hints_used": 0,
            "answer_text": "10"
        },
        headers=headers,
    )
    assert res.status_code == 201
    
    # Complete
    res_comp = client.patch(f"/assessments/{session_id}/complete", json={"status": "completed"}, headers=headers)
    assert res_comp.status_code == 200
    
    # Cannot submit after completion
    res_fail = client.post(
        f"/assessments/{session_id}/responses",
        json={
            "question_id": q_id,
            "is_correct": False,
            "response_time_seconds": 15,
            "attempts": 1,
            "hints_used": 0,
            "answer_text": "5"
        },
        headers=headers,
    )
    assert res_fail.status_code == 400
    
    # Results
    res_results = client.get(f"/assessments/{session_id}/diagnostic/results", headers=headers)
    assert res_results.status_code == 200
    results_data = res_results.json()
    assert results_data["total_questions"] == 1
    assert "performance_by_skill" in results_data
    # Should evaluate as correct because answer_text matches "10"
    assert results_data["correct_count"] == 1


def test_practice_session_allows_open_question_bank_while_diagnostic_fails_closed(pg_db):
    from fastapi.testclient import TestClient
    from app.database import get_db
    from app.main import app
    from app.models.assessment import AssessmentSession

    def override_get_db():
        yield pg_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    user = User(email="practice_reg@example.com", name="Practice Reg")
    pg_db.add(user)
    skill = Skill(name="Queues", category="DSA")
    pg_db.add(skill)
    pg_db.flush()

    q1 = Question(
        question_text="Q1?",
        question_type="mcq",
        difficulty="medium",
        options=["A", "B", "C", "D"],
        correct_answer="A",
    )
    q2 = Question(
        question_text="Q2?",
        question_type="mcq",
        difficulty="medium",
        options=["A", "B", "C", "D"],
        correct_answer="A",
    )
    pg_db.add_all([q1, q2])
    pg_db.flush()
    pg_db.add_all([
        QuestionSkill(question_id=q1.id, skill_id=skill.id, weight=1.0),
        QuestionSkill(question_id=q2.id, skill_id=skill.id, weight=1.0),
    ])
    pg_db.commit()

    headers = {"X-User-ID": str(user.id)}

    # 1. Practice session scoped with question_ids=[q1.id] accepts q1.id and rejects unselected q2.id
    prac = client.post("/assessments", json={"user_id": user.id, "assessment_type": "practice", "question_ids": [q1.id]}, headers=headers)
    assert prac.status_code == 201
    prac_id = prac.json()["id"]
    resp = client.post(
        f"/assessments/{prac_id}/responses",
        json={"question_id": q1.id, "is_correct": True, "response_time_seconds": 5, "attempts": 1, "hints_used": 0, "answer_text": "A"},
        headers=headers,
    )
    assert resp.status_code == 201

    bad_prac = client.post(
        f"/assessments/{prac_id}/responses",
        json={"question_id": q2.id, "is_correct": True, "response_time_seconds": 5, "attempts": 1, "hints_used": 0, "answer_text": "A"},
        headers=headers,
    )
    assert bad_prac.status_code == 400
    assert bad_prac.json()["detail"] == "Question does not belong to this assessment session"

    # 2. Diagnostic session with scoped question_ids=[q1.id] rejects q2.id
    diag = AssessmentSession(user_id=user.id, assessment_type="diagnostic", status="in_progress", question_ids=[q1.id])
    pg_db.add(diag)
    pg_db.commit()
    bad = client.post(
        f"/assessments/{diag.id}/responses",
        json={"question_id": q2.id, "is_correct": True, "response_time_seconds": 5, "attempts": 1, "hints_used": 0, "answer_text": "A"},
        headers=headers,
    )
    assert bad.status_code == 400
    assert bad.json()["detail"] == "Question does not belong to this assessment session"

    app.dependency_overrides.clear()
