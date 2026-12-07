"""
tests/test_skill_extraction.py

Unit tests for:
  - Text cleaning
  - Alias-based skill detection
  - C false-positive prevention
  - C++ detection
  - Explicit C detection in skill-list context
  - Confidence scoring / evidence level discrimination
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.base import Base
from app.models.skill import Skill
from app.utils.text_processing import clean_resume_text
from app.services.skill_extraction_service import extract_skills_from_text

# ---------------------------------------------------------------------------
# In-memory SQLite database for testing
# ---------------------------------------------------------------------------
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="module")
def setup_database():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    skills_data = [
        {"name": "Python",      "category": "Programming"},
        {"name": "FastAPI",     "category": "Web Development"},
        {"name": "PostgreSQL",  "category": "Databases"},
        {"name": "Docker",      "category": "Cloud"},
        {"name": "Git",         "category": "Version Control"},
        {"name": "React",       "category": "Web Development"},
        {"name": "Node.js",     "category": "Web Development"},
        {"name": "MongoDB",     "category": "Databases"},
        {"name": "C",           "category": "Programming"},
        {"name": "C++",         "category": "Programming"},
        {"name": "JavaScript",  "category": "Programming"},
        {"name": "HTML",        "category": "Web Development"},
        {"name": "CSS",         "category": "Web Development"},
    ]

    for s in skills_data:
        db.add(Skill(**s))

    db.commit()
    yield db

    Base.metadata.drop_all(bind=engine)
    db.close()


# ---------------------------------------------------------------------------
# 1. Text cleaning
# ---------------------------------------------------------------------------
def test_text_cleaning():
    raw = "Hello   \t  World \r\n\n\n \n\n Python  "
    cleaned = clean_resume_text(raw)
    assert cleaned == "hello world\n\npython"


# ---------------------------------------------------------------------------
# 2. Normal skill detection
# ---------------------------------------------------------------------------
def test_skill_extraction(setup_database):
    db = setup_database

    text = """
    Developed a backend using Python, FastAPI and PostgreSQL.
    Used Docker and Git for deployment and version control.
    """
    cleaned = clean_resume_text(text)
    skills = extract_skills_from_text(db, cleaned)

    skill_names = [s.name for s in skills]
    assert "Python"     in skill_names
    assert "FastAPI"    in skill_names
    assert "PostgreSQL" in skill_names
    assert "Docker"     in skill_names
    assert "Git"        in skill_names


# ---------------------------------------------------------------------------
# 3. Alias detection
# ---------------------------------------------------------------------------
def test_alias_handling(setup_database):
    db = setup_database

    text = "Experience with Python3, ReactJS, NodeJS, and Mongo DB."
    cleaned = clean_resume_text(text)
    skills = extract_skills_from_text(db, cleaned)

    skill_names = [s.name for s in skills]
    assert "Python"     in skill_names
    assert "React"      in skill_names
    assert "Node.js"    in skill_names
    assert "MongoDB"    in skill_names


# ---------------------------------------------------------------------------
# 4. C false-positive prevention
#    "c" appears everywhere in natural English — must NOT be detected
#    unless it is in an explicit skill-list context.
# ---------------------------------------------------------------------------
def test_c_false_positive_not_detected_in_prose(setup_database):
    """
    The letter 'c' occurs naturally in words like 'creating', 'web', etc.
    The skill 'C' must NOT be extracted from plain prose.
    """
    db = setup_database

    text = "This project involved creating a web application using Python and React."
    cleaned = clean_resume_text(text)
    skills = extract_skills_from_text(db, cleaned)

    skill_names = [s.name for s in skills]

    assert "Python" in skill_names,   "Python should be detected"
    assert "React"  in skill_names,   "React should be detected"
    assert "C"      not in skill_names, "C must NOT be a false positive from prose"


# ---------------------------------------------------------------------------
# 5. Explicit C detection in a skill-list context
# ---------------------------------------------------------------------------
def test_c_detected_in_skill_list(setup_database):
    """
    When 'C' appears in an explicit skill list it MUST be detected.
    """
    db = setup_database

    text = "Technical Skills: C, C++, Python"
    cleaned = clean_resume_text(text)
    skills = extract_skills_from_text(db, cleaned)

    skill_names = [s.name for s in skills]
    assert "C"      in skill_names, "C must be detected in a skill-list context"
    assert "C++"    in skill_names, "C++ must be detected in a skill-list context"
    assert "Python" in skill_names, "Python must be detected"


# ---------------------------------------------------------------------------
# 6. C++ does NOT imply C
# ---------------------------------------------------------------------------
def test_cpp_does_not_imply_c(setup_database):
    """
    A resume that only mentions C++ must NOT produce a hit for C.
    """
    db = setup_database

    text = "Technical Skills: C++, Python"
    cleaned = clean_resume_text(text)
    skills = extract_skills_from_text(db, cleaned)

    skill_names = [s.name for s in skills]
    assert "C++"    in skill_names,     "C++ must be detected"
    assert "Python" in skill_names,     "Python must be detected"
    assert "C"      not in skill_names, "C must NOT be inferred from C++"
