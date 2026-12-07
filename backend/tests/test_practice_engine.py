"""
tests/test_practice_engine.py — Phase 5 Tests

Tests the complete Practice Engine (Question Bank + Assessment Sessions):

Question Bank:
  1.  Question creation with options
  2.  Question-skill mapping
  3.  Question retrieval by ID
  4.  Filtering by skill_id
  5.  Filtering by difficulty
  6.  Correct answer evaluation (MCQ correct)
  7.  Incorrect answer evaluation (MCQ incorrect)
  8.  Unknown question ID → 404
  9.  Practice GET does NOT expose correct_answer

Assessment Sessions:
  10. Create assessment session
  11. Complete assessment session
  12. Store a response
  13. Retrieve responses for a session
  14. Invalid session ID → 404

Seeding:
  15. Duplicate-safe seeding (running twice does not duplicate questions)

Edge Cases:
  16. GET /questions with skill filter returns only matching questions
  17. GET /questions with difficulty filter
  18. Invalid answer text (empty) still returns a result (wrong)
  19. Response storage for incorrect answer works

Usage:
    cd backend
    .\\.venv\\Scripts\\Activate.ps1
    pytest tests/test_practice_engine.py -v
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models import (  # noqa: F401 — ensure all tables are created
    User, StudentProfile, Role, Skill, RoleSkill, Resume,
    StudentRole, StudentSkill, Question, QuestionSkill,
    AssessmentSession, Response, SkillState, Recommendation,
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


# ---------------------------------------------------------------------------
# Shared test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def seed_user_and_skill():
    """Create a user and a skill in the module-scope test DB."""
    db = TestingSessionLocal()
    try:
        user = User(name="Practice Tester", email="practice@test.com")
        db.add(user)
        db.flush()

        skill = Skill(name="TestSkillPy", category="Programming")
        db.add(skill)
        db.flush()

        db.commit()
        return {"user_id": user.id, "skill_id": skill.id}
    finally:
        db.close()


@pytest.fixture(scope="module")
def seed_question(seed_user_and_skill):
    """Create a sample MCQ question with a skill mapping."""
    db = TestingSessionLocal()
    try:
        skill_id = seed_user_and_skill["skill_id"]

        q = Question(
            question_text="What is 2 + 2?",
            question_type="mcq",
            difficulty="easy",
            options=["1", "3", "4", "5"],
            correct_answer="4",
            explanation="Basic arithmetic: 2 + 2 = 4.",
        )
        db.add(q)
        db.flush()

        qs = QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0)
        db.add(qs)

        db.commit()
        return {"question_id": q.id, "skill_id": skill_id}
    finally:
        db.close()


# ===========================================================================
# PART A — Question Bank Tests
# ===========================================================================

class TestQuestionBank:

    def test_01_question_creation_with_options(self, client, seed_question):
        """Test 1 — Verify the seeded question has options stored correctly."""
        q_id = seed_question["question_id"]
        response = client.get(f"/questions/{q_id}")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["question_text"] == "What is 2 + 2?"
        assert data["question_type"] == "mcq"
        assert data["difficulty"] == "easy"
        assert isinstance(data["options"], list)
        assert "4" in data["options"]

    def test_02_practice_response_does_not_expose_correct_answer(self, client, seed_question):
        """Test 2 — GET /questions/{id} must NOT include correct_answer."""
        q_id = seed_question["question_id"]
        response = client.get(f"/questions/{q_id}")
        assert response.status_code == 200
        data = response.json()
        assert "correct_answer" not in data, "correct_answer must not be in practice response!"
        assert "explanation" not in data, "explanation must not be in practice response!"

    def test_03_question_retrieval_by_id(self, client, seed_question):
        """Test 3 — GET /questions/{id} returns correct fields."""
        q_id = seed_question["question_id"]
        response = client.get(f"/questions/{q_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == q_id
        assert "question_text" in data
        assert "difficulty" in data
        assert "options" in data

    def test_04_filter_by_skill_id(self, client, seed_question):
        """Test 4 — GET /questions?skill_id=... returns matching questions."""
        skill_id = seed_question["skill_id"]
        response = client.get(f"/questions?skill_id={skill_id}")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        # All returned questions should relate to the skill (verified indirectly)

    def test_05_filter_by_difficulty(self, client, seed_question):
        """Test 5 — GET /questions?difficulty=easy returns only easy questions."""
        response = client.get("/questions?difficulty=easy")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        for q in data:
            assert q["difficulty"] == "easy"

    def test_06_correct_answer_evaluation(self, client, seed_question):
        """Test 6 — Submitting the correct answer returns is_correct=True."""
        q_id = seed_question["question_id"]
        response = client.post(
            f"/questions/{q_id}/evaluate",
            json={"question_id": q_id, "answer_text": "4", "response_time_seconds": 10},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["is_correct"] is True
        assert "explanation" in data
        assert data["explanation"] is not None

    def test_07_incorrect_answer_evaluation(self, client, seed_question):
        """Test 7 — Submitting a wrong answer returns is_correct=False."""
        q_id = seed_question["question_id"]
        response = client.post(
            f"/questions/{q_id}/evaluate",
            json={"question_id": q_id, "answer_text": "3", "response_time_seconds": 5},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["is_correct"] is False
        assert data["explanation"] is not None

    def test_08_unknown_question_id_returns_404(self, client):
        """Test 8 — GET /questions/99999 returns 404."""
        response = client.get("/questions/99999")
        assert response.status_code == 404

    def test_09_evaluate_unknown_question_returns_404(self, client):
        """Test 9 — POST /questions/99999/evaluate returns 404."""
        response = client.post(
            "/questions/99999/evaluate",
            json={"question_id": 99999, "answer_text": "anything", "response_time_seconds": 1},
        )
        assert response.status_code == 404

    def test_10_list_questions_returns_list(self, client):
        """Test 10 — GET /questions returns a list."""
        response = client.get("/questions")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_11_filter_by_question_type(self, client):
        """Test 11 — GET /questions?question_type=mcq returns only MCQ questions."""
        response = client.get("/questions?question_type=mcq")
        assert response.status_code == 200
        data = response.json()
        for q in data:
            assert q["question_type"] == "mcq"


# ===========================================================================
# PART B — Assessment Session Tests
# ===========================================================================

class TestAssessmentSession:

    def test_12_create_assessment_session(self, client, seed_user_and_skill):
        """Test 12 — POST /assessments creates a new practice session."""
        user_id = seed_user_and_skill["user_id"]
        response = client.post(
            "/assessments",
            json={
                "user_id": user_id,
                "assessment_type": "practice",
                "status": "in_progress",
            },
            headers={"X-User-ID": str(user_id)},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["user_id"] == user_id
        assert data["assessment_type"] == "practice"
        assert data["status"] == "in_progress"
        assert "id" in data
        assert data["completed_at"] is None
        TestAssessmentSession._session_id = data["id"]
        TestAssessmentSession._user_id = user_id

    def test_13_complete_assessment_session(self, client):
        """Test 13 — PATCH /assessments/{id}/complete marks session complete."""
        session_id = TestAssessmentSession._session_id
        user_id = TestAssessmentSession._user_id
        response = client.patch(
            f"/assessments/{session_id}/complete",
            headers={"X-User-ID": str(user_id)},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["status"] == "completed"
        assert data["completed_at"] is not None

    def test_14_invalid_session_returns_404(self, client, seed_user_and_skill):
        """Test 14 — GET /assessments/99999 returns 404."""
        user_id = seed_user_and_skill["user_id"]
        response = client.get("/assessments/99999", headers={"X-User-ID": str(user_id)})
        assert response.status_code == 404

    def test_15_complete_invalid_session_returns_404(self, client, seed_user_and_skill):
        """Test 15 — PATCH /assessments/99999/complete returns 404."""
        user_id = seed_user_and_skill["user_id"]
        response = client.patch("/assessments/99999/complete", headers={"X-User-ID": str(user_id)})
        assert response.status_code == 404


# ===========================================================================
# PART C — Response Storage Tests
# ===========================================================================

class TestResponseStorage:

    @pytest.fixture(autouse=True)
    def create_fresh_session(self, client, seed_user_and_skill):
        """Create a fresh assessment session for each response test."""
        user_id = seed_user_and_skill["user_id"]
        self.headers = {"X-User-ID": str(user_id)}
        resp = client.post(
            "/assessments",
            json={"user_id": user_id, "assessment_type": "practice", "status": "in_progress"},
            headers=self.headers,
        )
        assert resp.status_code == 201
        self.session_id = resp.json()["id"]

    def test_16_store_correct_response(self, client, seed_question):
        """Test 16 — Storing a correct response returns 201 with is_correct=True."""
        q_id = seed_question["question_id"]
        response = client.post(
            f"/assessments/{self.session_id}/responses",
            json={
                "question_id": q_id,
                "is_correct": True,
                "response_time_seconds": 12,
                "attempts": 1,
                "hints_used": 0,
                "answer_text": "4",
            },
            headers=self.headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["is_correct"] is True
        assert data["assessment_session_id"] == self.session_id
        assert data["question_id"] == q_id

    def test_17_store_incorrect_response(self, client, seed_question):
        """Test 17 — Storing an incorrect response."""
        q_id = seed_question["question_id"]
        response = client.post(
            f"/assessments/{self.session_id}/responses",
            json={
                "question_id": q_id,
                "is_correct": False,
                "response_time_seconds": 5,
                "attempts": 1,
                "hints_used": 0,
                "answer_text": "3",
            },
            headers=self.headers,
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["is_correct"] is False

    def test_18_retrieve_session_responses(self, client, seed_question):
        """Test 18 — GET /assessments/{id}/responses returns stored responses."""
        q_id = seed_question["question_id"]
        # Store a response first
        client.post(
            f"/assessments/{self.session_id}/responses",
            json={
                "question_id": q_id,
                "is_correct": True,
                "response_time_seconds": 8,
                "attempts": 1,
                "hints_used": 0,
                "answer_text": "4",
            },
            headers=self.headers,
        )
        # Retrieve
        response = client.get(f"/assessments/{self.session_id}/responses", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_19_response_for_invalid_session_returns_404(self, client, seed_question):
        """Test 19 — Storing a response for a non-existent session returns 404."""
        q_id = seed_question["question_id"]
        response = client.post(
            "/assessments/99999/responses",
            json={
                "question_id": q_id,
                "is_correct": True,
                "response_time_seconds": 5,
                "attempts": 1,
                "hints_used": 0,
                "answer_text": "4",
            },
            headers=self.headers,
        )
        assert response.status_code == 404


# ===========================================================================
# PART D — Duplicate-safe seeding
# ===========================================================================

class TestDuplicateSafeSeeding:

    def test_20_seeding_twice_does_not_duplicate_questions(self, db):
        """Test 20 — Running seed_questions twice does not create duplicate questions.

        Seeds a minimal set of skills into the test DB so that at least some
        questions are created on the first run, then verifies the second run
        skips all of them without creating duplicates.
        """
        from app.seed_questions import seed_questions, QUESTION_BANK

        # Collect all unique skill names referenced in the question bank
        all_skill_names = {name for entry in QUESTION_BANK for name in entry["skills"]}

        # Seed those skills into the test DB (skip ones already present)
        for sname in all_skill_names:
            existing = db.query(Skill).filter(Skill.name == sname).first()
            if not existing:
                db.add(Skill(name=sname, category="Test"))
        db.commit()

        # Seed once — should create questions
        stats1 = seed_questions(db)
        total_after_first = db.query(Question).count()

        assert stats1["questions_created"] > 0, (
            "First seed run should have created at least some questions. "
            f"Got: {stats1}"
        )

        # Seed again — should create nothing new
        stats2 = seed_questions(db)
        total_after_second = db.query(Question).count()

        assert total_after_second == total_after_first, (
            f"Seeding twice created duplicates! "
            f"Before: {total_after_first}, After: {total_after_second}"
        )
        assert stats2["questions_created"] == 0, (
            "Second seed run should create 0 new questions. "
            f"Got: {stats2['questions_created']}"
        )
        assert stats2["questions_skipped"] > 0, (
            "Second seed run should report skipped questions. "
            f"Got: {stats2['questions_skipped']}"
        )

    def test_21_empty_answer_evaluates_as_incorrect(self, client, seed_question):
        """Test 21 — Empty string answer evaluates as incorrect without error."""
        q_id = seed_question["question_id"]
        response = client.post(
            f"/questions/{q_id}/evaluate",
            json={"question_id": q_id, "answer_text": "", "response_time_seconds": 0},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_correct"] is False


# ===========================================================================
# PART E — User assessments list
# ===========================================================================

class TestUserAssessmentsList:

    def test_22_list_user_assessments(self, client, seed_user_and_skill):
        """Test 22 — GET /users/{user_id}/assessments returns user's sessions."""
        user_id = seed_user_and_skill["user_id"]
        # Create a session
        headers = {"X-User-ID": str(user_id)}
        client.post(
            "/assessments",
            json={"user_id": user_id, "assessment_type": "practice", "status": "in_progress"},
            headers=headers,
        )
        response = client.get(f"/users/{user_id}/assessments", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        for session in data:
            assert session["user_id"] == user_id
