"""
Phase 3 Tests — Student Onboarding & Profile

Tests the complete onboarding workflow:
  1. Create user
  2. Create student profile
  3. Retrieve profile
  4. Retrieve available roles
  5. Assign role to user
  6. Retrieve user's active role
  7. Update profile
  8. Duplicate email → 409
  9. Invalid role assignment → 404

Usage:
    cd backend
    .\.venv\Scripts\Activate.ps1
    pytest tests/test_onboarding.py -v
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models import (  # noqa: F401 — import all models so tables are created
    User, StudentProfile, Role, Skill, RoleSkill, Resume,
    StudentRole, StudentSkill, AssessmentSession, Response,
    SkillState, Recommendation,
)

# ---------------------------------------------------------------------------
# In-memory SQLite DB for testing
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
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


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
# Seed a role we can use in tests
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def seed_role():
    """Create a role in the test DB so we can assign it to a student."""
    db = TestingSessionLocal()
    try:
        role = db.query(Role).filter(Role.name == "Software Engineer").first()
        if not role:
            role = Role(name="Software Engineer", description="Prepare for SWE interviews")
            db.add(role)
            db.commit()
            db.refresh(role)
        return role.id
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test data
# ---------------------------------------------------------------------------
USER_PAYLOAD = {
    "name": "Priya Sharma",
    "email": "priya.test@example.com",
}

PROFILE_PAYLOAD = {
    "education": "BE Computer Science",
    "college": "RV College of Engineering",
    "graduation_year": 2027,
    "experience_level": "Intermediate",
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestOnboardingWorkflow:

    def test_01_create_user(self, client):
        """Test 1 — Create a new user."""
        response = client.post("/users", json=USER_PAYLOAD)
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["name"] == USER_PAYLOAD["name"]
        assert data["email"] == USER_PAYLOAD["email"]
        assert "id" in data
        # Stash user_id for subsequent tests via module-level storage
        TestOnboardingWorkflow._user_id = data["id"]

    def test_02_create_student_profile(self, client):
        """Test 2 — Create a student profile for the user."""
        user_id = TestOnboardingWorkflow._user_id
        payload = {**PROFILE_PAYLOAD, "user_id": user_id}
        response = client.post("/profiles", json=payload, headers={"X-User-ID": str(user_id)})
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["user_id"] == user_id
        assert data["college"] == PROFILE_PAYLOAD["college"]
        assert data["experience_level"] == PROFILE_PAYLOAD["experience_level"]

    def test_03_retrieve_student_profile(self, client):
        """Test 3 — Retrieve the student's profile."""
        user_id = TestOnboardingWorkflow._user_id
        response = client.get(f"/profiles/{user_id}", headers={"X-User-ID": str(user_id)})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["user_id"] == user_id
        assert data["education"] == PROFILE_PAYLOAD["education"]
        assert data["graduation_year"] == PROFILE_PAYLOAD["graduation_year"]

    def test_04_retrieve_available_roles(self, client, seed_role):
        """Test 4 — Retrieve available roles from the backend."""
        response = client.get("/roles")
        assert response.status_code == 200, response.text
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        names = [r["name"] for r in data]
        assert "Software Engineer" in names

    def test_05_assign_role_to_user(self, client, seed_role):
        """Test 5 — Assign a role to the student."""
        user_id = TestOnboardingWorkflow._user_id
        role_id = seed_role
        response = client.post(
            f"/users/{user_id}/roles",
            json={"role_id": role_id},
            headers={"X-User-ID": str(user_id)},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["user_id"] == user_id
        assert data["role_id"] == role_id
        assert data["is_active"] is True

    def test_06_retrieve_user_active_role(self, client):
        """Test 6 — Retrieve the user's active role."""
        user_id = TestOnboardingWorkflow._user_id
        response = client.get(f"/users/{user_id}/roles", headers={"X-User-ID": str(user_id)})
        assert response.status_code == 200, response.text
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        active = [r for r in data if r["is_active"]]
        assert len(active) == 1

    def test_07_update_profile(self, client):
        """Test 7 — Update the student profile."""
        user_id = TestOnboardingWorkflow._user_id
        update_payload = {
            "education": "MTech Computer Science",
            "experience_level": "Advanced",
            "graduation_year": 2028,
        }
        response = client.put(
            f"/profiles/{user_id}",
            json=update_payload,
            headers={"X-User-ID": str(user_id)},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["education"] == "MTech Computer Science"
        assert data["experience_level"] == "Advanced"
        assert data["graduation_year"] == 2028

    def test_08_duplicate_email_returns_409(self, client):
        """Test 8 — Duplicate email registration returns 409 Conflict."""
        response = client.post("/users", json=USER_PAYLOAD)
        assert response.status_code == 409, response.text
        detail = response.json().get("detail", "")
        assert "already exists" in detail.lower() or "409" in str(response.status_code)

    def test_09_invalid_role_returns_404(self, client):
        """Test 9 — Assigning a non-existent role returns 404 Not Found."""
        user_id = TestOnboardingWorkflow._user_id
        response = client.post(
            f"/users/{user_id}/roles",
            json={"role_id": 99999},
            headers={"X-User-ID": str(user_id)},
        )
        assert response.status_code == 404, response.text

    def test_10_get_user_returns_created_user(self, client):
        """Test 10 — GET /users/{user_id} returns the created user correctly."""
        user_id = TestOnboardingWorkflow._user_id
        response = client.get(f"/users/{user_id}", headers={"X-User-ID": str(user_id)})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["id"] == user_id
        assert data["name"] == USER_PAYLOAD["name"]
        assert data["email"] == USER_PAYLOAD["email"]

    def test_11_invalid_experience_level_returns_422(self, client):
        """Test 11 — Invalid experience_level returns 422 Unprocessable Entity."""
        user_id = TestOnboardingWorkflow._user_id
        payload = {
            "user_id": user_id,
            "experience_level": "Expert",  # not valid
            "education": "BE",
            "college": "IIT",
            "graduation_year": 2025,
        }
        # The user already has a profile from test_02, but this validates the
        # Pydantic schema before the service is even called
        response = client.post("/profiles", json=payload, headers={"X-User-ID": str(user_id)})
        assert response.status_code == 422, response.text
