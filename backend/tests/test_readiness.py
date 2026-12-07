"""
tests/test_readiness.py  —  Phase 15 Readiness Prediction Test Suite

Covers all required scenarios:
  1. Student with sufficient positive evidence -> READY
  2. Student with demonstrated skill gaps -> NEEDS_IMPROVEMENT / NOT_READY
  3. Student with no assessment evidence -> INSUFFICIENT_EVIDENCE / NOT_ASSESSED
  4. Student with resume-only detected skills -> NOT_ASSESSED (never DEMONSTRATED)
  5. Student with partially assessed role skills (< 50% coverage -> INSUFFICIENT_EVIDENCE)
  6. High uncertainty -> INSUFFICIENT_EVIDENCE
  7. Strict prerequisite gaps -> PREREQUISITE_GAP
  8. Different target roles
  9. Missing role skills -> INSUFFICIENT_EVIDENCE
 10. User ownership validation (403 on mismatched X-User-ID)
 11. Consistent deterministic results
 12. No mutation of Skill Twin during readiness calculation
 13. Live PostgreSQL readiness flow verification
"""

import uuid
from decimal import Decimal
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
from app.models.role_skill import RoleSkill
from app.models.skill_state import SkillState
from app.models.student_skill import StudentSkill
from app.models.skill_dependency import SkillDependency
from app.services import readiness_service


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
        yield c
    app.dependency_overrides.clear()


def _create_user(db, name="Student"):
    u = User(name=name, email=f"{uuid.uuid4().hex[:8]}@test.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_role(db, name="Software Engineer"):
    r = Role(name=name, description="Role")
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


def _add_role_skill(db, role_id: int, skill_id: int, importance=0.8, required_level=0.65):
    rs = RoleSkill(role_id=role_id, skill_id=skill_id, importance=importance, required_level=required_level)
    db.add(rs)
    db.commit()
    return rs


def _set_skill_state(db, user_id: int, skill_id: int, alpha: float, beta: float, obs: int, unc: float = 0.12):
    k = alpha / (alpha + beta)
    st = SkillState(
        user_id=user_id,
        skill_id=skill_id,
        alpha=Decimal(str(alpha)),
        beta=Decimal(str(beta)),
        knowledge_estimate=Decimal(str(round(k, 6))),
        uncertainty=Decimal(str(unc)),
        observed_response_count=obs,
    )
    db.add(st)
    db.commit()
    return st


# ---------------------------------------------------------------------------
# Tests (1 - 13)
# ---------------------------------------------------------------------------

def test_01_sufficient_positive_evidence_ready(client, db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    s2 = _create_skill(db, "SQL")
    _add_role_skill(db, r.id, s1.id, 0.9, 0.65)
    _add_role_skill(db, r.id, s2.id, 0.8, 0.65)
    _set_skill_state(db, u.id, s1.id, alpha=9.0, beta=2.0, obs=7, unc=0.11)
    _set_skill_state(db, u.id, s2.id, alpha=8.0, beta=2.0, obs=6, unc=0.12)

    res = client.get(f"/api/readiness/{u.id}/{r.id}", headers={"X-User-ID": str(u.id)})
    assert res.status_code == 200
    data = res.json()
    assert data["readiness_status"] == "READY"
    assert data["readiness_estimate"] == 100.0
    assert data["evidence_coverage_pct"] == 100.0
    assert data["confidence_level"] == "HIGH"
    assert data["demonstrated_count"] == 2


def test_02_demonstrated_skill_gaps(db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    s2 = _create_skill(db, "DSA")
    _add_role_skill(db, r.id, s1.id, 0.9, 0.65)
    _add_role_skill(db, r.id, s2.id, 0.9, 0.65)
    _set_skill_state(db, u.id, s1.id, alpha=2.0, beta=8.0, obs=6, unc=0.12)  # K=0.20
    _set_skill_state(db, u.id, s2.id, alpha=2.0, beta=7.0, obs=5, unc=0.13)  # K=0.22

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.readiness_status == "NOT_READY"
    assert res.needs_improvement_count == 2
    assert res.demonstrated_count == 0
    assert res.readiness_estimate < 50.0


def test_03_no_assessment_evidence(db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    s2 = _create_skill(db, "SQL")
    _add_role_skill(db, r.id, s1.id)
    _add_role_skill(db, r.id, s2.id)

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.readiness_status == "INSUFFICIENT_EVIDENCE"
    assert res.readiness_estimate is None
    assert res.evidence_coverage_pct == 0.0
    assert res.not_assessed_count == 2
    assert res.needs_improvement_count == 0  # Missing evidence is NOT a skill gap


def test_04_resume_only_skills_never_demonstrated(db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    _add_role_skill(db, r.id, s1.id)
    db.add(StudentSkill(user_id=u.id, skill_id=s1.id, source="resume"))
    db.commit()

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.demonstrated_count == 0
    assert res.not_assessed_count == 1
    assert res.skill_breakdown[0].classification == "NOT_ASSESSED"
    assert res.skill_breakdown[0].resume_detected is True


def test_05_partially_assessed_below_coverage_threshold(db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "S1")
    s2 = _create_skill(db, "S2")
    s3 = _create_skill(db, "S3")
    _add_role_skill(db, r.id, s1.id)
    _add_role_skill(db, r.id, s2.id)
    _add_role_skill(db, r.id, s3.id)
    _set_skill_state(db, u.id, s1.id, alpha=8.0, beta=2.0, obs=6, unc=0.12)

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.evidence_coverage_pct == pytest.approx(33.3, abs=0.2)
    assert res.readiness_status == "INSUFFICIENT_EVIDENCE"
    assert res.readiness_estimate is None  # < 50% coverage -> no estimate manufactured


def test_06_high_uncertainty_classified_insufficient(db):
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    _add_role_skill(db, r.id, s1.id)
    _set_skill_state(db, u.id, s1.id, alpha=5.0, beta=2.0, obs=3, unc=0.25)  # > 0.20 max uncertainty

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.insufficient_evidence_count == 1
    assert res.skill_breakdown[0].classification == "INSUFFICIENT_EVIDENCE"
    assert res.readiness_status == "INSUFFICIENT_EVIDENCE"


def test_07_strict_prerequisite_gap_detected(db):
    u = _create_user(db)
    r = _create_role(db)
    s_prereq = _create_skill(db, "Arrays")
    s_target = _create_skill(db, "Dynamic Programming")
    _add_role_skill(db, r.id, s_target.id, 0.9, 0.65)

    # Strict prerequisite relationship: Arrays -> Dynamic Programming
    db.add(SkillDependency(prerequisite_skill_id=s_prereq.id, dependent_skill_id=s_target.id, relationship_type="STRICT_PREREQUISITE"))
    db.commit()

    # Arrays has low verified performance; DP has moderate performance
    _set_skill_state(db, u.id, s_prereq.id, alpha=2.0, beta=7.0, obs=5, unc=0.13)  # K=0.22 < 0.45
    _set_skill_state(db, u.id, s_target.id, alpha=5.0, beta=4.0, obs=5, unc=0.15)  # K=0.55

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.prerequisite_gap_count == 1
    assert res.skill_breakdown[0].classification == "PREREQUISITE_GAP"
    assert len(res.foundational_gaps) == 1
    assert res.foundational_gaps[0].prerequisite_skill_name == "Arrays"


def test_08_different_target_roles_evaluated_independently(db):
    u = _create_user(db)
    r_swe = _create_role(db, "SWE")
    r_da = _create_role(db, "Data Analyst")
    s_py = _create_skill(db, "Python")
    s_sql = _create_skill(db, "SQL")
    _add_role_skill(db, r_swe.id, s_py.id, 0.9, 0.65)
    _add_role_skill(db, r_da.id, s_sql.id, 0.9, 0.65)

    _set_skill_state(db, u.id, s_py.id, alpha=9.0, beta=2.0, obs=7, unc=0.11)
    _set_skill_state(db, u.id, s_sql.id, alpha=2.0, beta=8.0, obs=6, unc=0.12)

    res_swe = readiness_service.assess_role_readiness(db, u.id, r_swe.id)
    res_da = readiness_service.assess_role_readiness(db, u.id, r_da.id)
    assert res_swe.readiness_status == "READY"
    assert res_da.readiness_status == "NOT_READY"


def test_09_missing_role_skills_returns_insufficient(db):
    u = _create_user(db)
    r = _create_role(db, "Empty Role")
    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.readiness_status == "INSUFFICIENT_EVIDENCE"
    assert res.total_required_skills == 0
    assert res.readiness_estimate is None


def test_10_ownership_validation_on_readiness_endpoint(client, db):
    u1 = _create_user(db, "Owner")
    u2 = _create_user(db, "Other")
    r = _create_role(db)

    res = client.get(f"/api/readiness/{u1.id}/{r.id}", headers={"X-User-ID": str(u2.id)})
    assert res.status_code == 403


def test_11_deterministic_and_12_no_mutation_of_skill_twin(db):
    u = _create_user(db)
    r = _create_role(db)
    s = _create_skill(db, "Python")
    _add_role_skill(db, r.id, s.id)
    st = _set_skill_state(db, u.id, s.id, alpha=7.0, beta=3.0, obs=6, unc=0.13)

    r1 = readiness_service.assess_role_readiness(db, u.id, r.id)
    r2 = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert r1.model_dump() == r2.model_dump()

    db.refresh(st)
    assert float(st.alpha) == 7.0
    assert float(st.beta) == 3.0
    assert st.observed_response_count == 6


def test_13_live_postgresql_readiness_flow(pg_db):
    """Verify readiness calculation works end-to-end against isolated PostgreSQL test DB."""
    u = _create_user(pg_db, "PgReadinessUser")
    role = _create_role(pg_db, "Software Engineer")
    s_py = _create_skill(pg_db, "Python")
    s_sql = _create_skill(pg_db, "SQL")
    _add_role_skill(pg_db, role.id, s_py.id, importance=0.9, required_level=0.65)
    _add_role_skill(pg_db, role.id, s_sql.id, importance=0.7, required_level=0.60)
    _set_skill_state(pg_db, u.id, s_py.id, alpha=8.0, beta=2.0, obs=6, unc=0.12)
    _set_skill_state(pg_db, u.id, s_sql.id, alpha=7.0, beta=2.0, obs=5, unc=0.14)

    res = readiness_service.assess_role_readiness(pg_db, u.id, role.id)
    assert res.role_name == "Software Engineer"
    assert res.total_required_skills == 2
    assert res.readiness_status == "READY"


def test_14_high_assessed_skill_readiness_with_partial_coverage(db):
    """66.7% coverage with 100% assessed skills must report PARTIAL_EVIDENCE, never READY."""
    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    s2 = _create_skill(db, "SQL")
    s3 = _create_skill(db, "DBMS")
    _add_role_skill(db, r.id, s1.id, 0.9, 0.65)
    _add_role_skill(db, r.id, s2.id, 0.9, 0.65)
    _add_role_skill(db, r.id, s3.id, 0.9, 0.65)

    _set_skill_state(db, u.id, s1.id, alpha=9.0, beta=2.0, obs=7, unc=0.11)
    _set_skill_state(db, u.id, s2.id, alpha=9.0, beta=2.0, obs=7, unc=0.11)

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.evidence_coverage_pct == pytest.approx(66.7, abs=0.2)
    assert res.assessed_skill_readiness == 100.0
    assert res.readiness_estimate == 100.0  # backwards compatibility
    assert res.readiness_status == "PARTIAL_EVIDENCE"


def test_15_one_assessed_and_multiple_unassessed_not_ready(db):
    u = _create_user(db)
    r = _create_role(db)
    skills = [_create_skill(db, f"Skill_{i}") for i in range(4)]
    for s in skills:
        _add_role_skill(db, r.id, s.id, 0.8, 0.65)
    _set_skill_state(db, u.id, skills[0].id, alpha=9.0, beta=2.0, obs=7, unc=0.11)

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res.evidence_coverage_pct == 25.0
    assert res.readiness_status == "INSUFFICIENT_EVIDENCE"
    assert res.assessed_skill_readiness is None
    assert res.not_assessed_count == 3


def test_16_mock_interview_and_coding_do_not_double_count_or_inflate(db):
    from datetime import datetime, timezone, timedelta
    from app.models.mock_interview import InterviewSession, INTERVIEW_STATUS_COMPLETED
    from app.models.coding import CodingQuestion, CodingSubmission, STATUS_ACCEPTED

    u = _create_user(db)
    r = _create_role(db)
    s1 = _create_skill(db, "Python")
    _add_role_skill(db, r.id, s1.id, 0.9, 0.65)
    _set_skill_state(db, u.id, s1.id, alpha=6.0, beta=4.0, obs=6, unc=0.14)  # K = 0.60

    # Add a completed Mock Interview (100% score) -> must NOT inflate assessed_skill_readiness
    now = datetime.now(timezone.utc)
    db.add(
        InterviewSession(
            user_id=u.id, role_id=r.id, interview_type="technical", difficulty="medium",
            total_questions=5, duration_minutes=30, started_at=now, expires_at=now + timedelta(minutes=30),
            completed_at=now, status=INTERVIEW_STATUS_COMPLETED, overall_score=50.0, max_possible_score=50.0,
        )
    )
    # Add a CodingSubmission -> counts shown as metadata, not double-counted in readiness score
    cq = CodingQuestion(
        title="Q", slug=f"q-{uuid.uuid4().hex[:6]}", description="d", difficulty="easy",
        sample_test_cases=[], hidden_test_cases=[], supported_languages=["python"], starter_code={},
    )
    db.add(cq)
    db.flush()
    db.add(
        CodingSubmission(
            user_id=u.id, coding_question_id=cq.id, idempotency_key=uuid.uuid4().hex,
            language="python", source_code="print(1)", status=STATUS_ACCEPTED,
            passed_tests=1, failed_tests=0, total_tests=1, skill_ids=[s1.id],
        )
    )
    db.commit()

    res = readiness_service.assess_role_readiness(db, u.id, r.id)
    expected_readiness = round(min(1.0, 0.60 / 0.65) * 100.0, 1)  # 92.3
    assert res.assessed_skill_readiness == expected_readiness
    assert res.mock_interview_signal.completed_interviews == 1
    assert res.mock_interview_signal.average_score_percentage == 100.0
    assert res.skill_breakdown[0].coding_accepted == 1


def test_17_80_to_99_coverage_not_labelled_ready(db):
    """80% coverage (4/5 assessed at 100%) must NOT be labelled READY; 100% (5/5) is READY."""
    u = _create_user(db)
    r = _create_role(db)
    skills = [_create_skill(db, f"Core_{i}") for i in range(5)]
    for s in skills:
        _add_role_skill(db, r.id, s.id, 0.8, 0.65)

    for s in skills[:4]:
        _set_skill_state(db, u.id, s.id, alpha=9.0, beta=2.0, obs=7, unc=0.11)

    res_80 = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res_80.evidence_coverage_pct == 80.0
    assert res_80.assessed_skill_readiness == 100.0
    assert res_80.readiness_status == "PARTIAL_EVIDENCE"
    assert res_80.readiness_status != "READY"

    # Now assess the 5th skill -> 100% coverage -> READY
    _set_skill_state(db, u.id, skills[4].id, alpha=9.0, beta=2.0, obs=7, unc=0.11)
    res_100 = readiness_service.assess_role_readiness(db, u.id, r.id)
    assert res_100.evidence_coverage_pct == 100.0
    assert res_100.readiness_status == "READY"


def test_18_role_taxonomy_seeding_idempotency_and_no_fake_evidence(db):
    from app.seed import SEED_ROLES, SEED_SKILLS
    from app.seed_role_skills import seed_role_skills

    for rd in SEED_ROLES:
        db.add(Role(**rd))
    for sd in SEED_SKILLS:
        db.add(Skill(**sd))
    db.commit()

    u = _create_user(db)
    first_inserted = seed_role_skills(db)
    assert first_inserted == 24
    # Re-running is idempotent
    second_inserted = seed_role_skills(db)
    assert second_inserted == 0
    # Zero artificial SkillState evidence created
    assert db.query(SkillState).filter(SkillState.user_id == u.id).count() == 0

    swe = db.query(Role).filter(Role.name == "Software Engineer").first()
    mle = db.query(Role).filter(Role.name == "ML Engineer").first()
    da = db.query(Role).filter(Role.name == "Data Analyst").first()

    swe_res = readiness_service.assess_role_readiness(db, u.id, swe.id)
    mle_res = readiness_service.assess_role_readiness(db, u.id, mle.id)
    da_res = readiness_service.assess_role_readiness(db, u.id, da.id)

    assert swe_res.total_required_skills == 9
    assert {"Trees", "Graphs", "Computer Networks"}.issubset({s.skill_name for s in swe_res.skill_breakdown})
    assert mle_res.total_required_skills == 9
    assert {"Machine Learning", "Statistics and Probability", "Deep Learning", "Data Preprocessing", "Model Evaluation"}.issubset(
        {s.skill_name for s in mle_res.skill_breakdown}
    )
    assert da_res.total_required_skills == 6
    assert {"Statistics and Probability", "Data Analysis"}.issubset({s.skill_name for s in da_res.skill_breakdown})


def test_19_new_role_skills_have_complete_mcq_question_coverage(db):
    """All newly added skills + Dynamic Programming have >=3 MCQs across easy/medium/hard, idempotent seeding, and zero SkillState fabrication."""
    from app.models.question import Question
    from app.models.question_skill import QuestionSkill
    from app.seed_questions import seed_questions

    target_skills = [
        "Statistics and Probability",
        "Data Analysis",
        "Data Preprocessing",
        "Model Evaluation",
        "Dynamic Programming",
    ]
    for sname in target_skills:
        _create_skill(db, sname)
    u = _create_user(db)
    db.commit()

    first_stats = seed_questions(db)
    assert first_stats["questions_created"] >= 19
    assert first_stats["mappings_created"] >= 19

    # Idempotent re-run creates 0 duplicates and 0 SkillState rows
    second_stats = seed_questions(db)
    assert second_stats["questions_created"] == 0
    assert second_stats["mappings_created"] == 0
    assert db.query(SkillState).filter(SkillState.user_id == u.id).count() == 0

    for sname in target_skills:
        skill = db.query(Skill).filter(Skill.name == sname).first()
        questions = (
            db.query(Question)
            .join(QuestionSkill, Question.id == QuestionSkill.question_id)
            .filter(QuestionSkill.skill_id == skill.id, Question.question_type == "mcq")
            .all()
        )
        assert len(questions) >= 3, f"Expected >= 3 MCQs for {sname}"
        difficulties = {q.difficulty for q in questions}
        assert {"easy", "medium", "hard"}.issubset(difficulties), f"Missing difficulty tier for {sname}: {difficulties}"
        for q in questions:
            assert isinstance(q.options, list) and len(q.options) == 4
            assert q.correct_answer in q.options
            assert q.explanation and len(q.explanation.strip()) > 10


def test_20_new_skill_questions_api_privacy_and_evaluation(client: TestClient, db):
    """Practice/diagnostic question endpoints serve new skill MCQs without leaking correct_answer or explanation."""
    from app.seed_questions import seed_questions

    stat_skill = _create_skill(db, "Statistics and Probability")
    _create_skill(db, "Data Analysis")
    _create_skill(db, "Data Preprocessing")
    _create_skill(db, "Model Evaluation")
    _create_skill(db, "Dynamic Programming")
    db.commit()

    seed_questions(db)

    res = client.get(f"/questions?skill_id={stat_skill.id}&question_type=mcq")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 4
    for item in items:
        assert "correct_answer" not in item
        assert "explanation" not in item
        assert len(item["options"]) == 4

    # Evaluate wrong answer on first question
    q_id = items[0]["id"]
    from app.models.question import Question
    q_row = db.query(Question).filter(Question.id == q_id).first()
    wrong_opt = next(o for o in q_row.options if o != q_row.correct_answer)

    eval_wrong = client.post(
        f"/questions/{q_id}/evaluate",
        json={"question_id": q_id, "answer_text": wrong_opt, "response_time_seconds": 5},
    )
    assert eval_wrong.status_code == 200
    assert eval_wrong.json()["is_correct"] is False

    eval_right = client.post(
        f"/questions/{q_id}/evaluate",
        json={"question_id": q_id, "answer_text": q_row.correct_answer, "response_time_seconds": 5},
    )
    assert eval_right.status_code == 200
    assert eval_right.json()["is_correct"] is True
    assert eval_right.json()["correct_answer"] == q_row.correct_answer
