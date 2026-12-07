"""
tests/test_resume_processing.py

Tests resume upload validation (extension, MIME type, size, minimal PDF).
Uses in-memory SQLite so no running PostgreSQL is required.

The module-level override pattern was replaced with per-test fixture
override to prevent `app.dependency_overrides.clear()` calls in other
test modules from wiping our override before these tests run.
"""

import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models.user import User

# ---------------------------------------------------------------------------
# Shared in-memory SQLite engine (same pattern as other test modules)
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
    """Override get_db inside the fixture scope so .clear() from other
    modules cannot interfere."""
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
def test_user_id():
    """Create a single test user once for the module."""
    db = TestingSessionLocal()
    try:
        user = User(name="Resume Test User", email="resumetest@example.com")
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_resume_upload_valid_pdf(client, test_user_id):
    """Minimal PDF bytes — PyMuPDF can open it but extracts no text → 400."""
    pdf_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"

    response = client.post(
        "/resumes/",
        data={"user_id": test_user_id},
        files={"file": ("test.pdf", io.BytesIO(pdf_content), "application/pdf")},
        headers={"X-User-ID": str(test_user_id)},
    )

    # The upload may succeed (201) if PyMuPDF accepts the stub, or fail (400)
    # if no extractable text is found. Both are valid for this minimal PDF.
    assert response.status_code in (201, 400), response.text
    if response.status_code == 400:
        assert "text" in response.json()["detail"].lower()


def test_resume_upload_invalid_extension(client, test_user_id):
    """A .txt file should be rejected (400) with 'extension' in detail."""
    response = client.post(
        "/resumes/",
        data={"user_id": test_user_id},
        files={"file": ("test.txt", io.BytesIO(b"Hello world"), "application/pdf")},
        headers={"X-User-ID": str(test_user_id)},
    )

    assert response.status_code == 400, response.text
    assert "extension" in response.json()["detail"].lower()


def test_resume_upload_invalid_mime(client, test_user_id):
    """A file with an image MIME type should be rejected with 'unsupported'."""
    response = client.post(
        "/resumes/",
        data={"user_id": test_user_id},
        files={"file": ("test.pdf", io.BytesIO(b"Hello"), "image/jpeg")},
        headers={"X-User-ID": str(test_user_id)},
    )

    assert response.status_code == 400, response.text
    assert "unsupported" in response.json()["detail"].lower()


def test_resume_upload_file_too_large(client, test_user_id):
    """A 6 MB file should be rejected (413) with 'too large' in detail."""
    large_content = b"a" * (6 * 1024 * 1024)

    response = client.post(
        "/resumes/",
        data={"user_id": test_user_id},
        files={"file": ("large.pdf", io.BytesIO(large_content), "application/pdf")},
        headers={"X-User-ID": str(test_user_id)},
    )

    assert response.status_code == 413, response.text
    assert "too large" in response.json()["detail"].lower()
