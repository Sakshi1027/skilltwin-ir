"""
tests/test_remediation.py  —  Phase 10

Comprehensive test suite for Personalized Remediation Engine.

Uses an in-memory SQLite database via StaticPool.
Covers all 20 required test cases:
 1. Generate plan with identified foundational gaps (HIGH priority assigned)
 2. Generate plan with adequate prerequisites (LOW priority revision assigned)
 3. Generate plan for an isolated skill with no prerequisites
 4. Prerequisite activities respect topological dependency order (prerequisites before target)
 5. Activities assigned correct priorities (HIGH for gaps, MEDIUM for target, LOW for revision)
 6. Activities correctly map to available practice questions
 7. Skill with no questions in question bank still generates CONCEPT_REVIEW without error
 8. Activity status transition: NOT_STARTED -> IN_PROGRESS sets started_at
 9. Activity status transition: IN_PROGRESS -> COMPLETED sets completed_at
10. Activity status transition: to SKIPPED sets completed_at
11. Invalid activity status transitions rejected (e.g. COMPLETED -> NOT_STARTED)
12. Plan progress calculation updates accurately with activity completions
13. Plan status auto-transitions to IN_PROGRESS upon first activity completion/start
14. Plan status auto-transitions to COMPLETED when all activities are completed/skipped
15. Manual plan status update (e.g. to ABANDONED) succeeds
16. Invalid plan status transition rejected
17. User ownership validation: cross-user access/updates raise PermissionError / 403
18. Historical plans are preserved when generating new plans
19. Re-generating a plan for the same skill creates a new independent plan
20. Skill Twin Bayesian parameters (alpha, beta, knowledge_estimate) are NOT mutated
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
    PLAN_NOT_STARTED, PLAN_IN_PROGRESS, PLAN_COMPLETED, PLAN_ABANDONED,
    ACTIVITY_NOT_STARTED, ACTIVITY_IN_PROGRESS, ACTIVITY_COMPLETED, ACTIVITY_SKIPPED,
    TYPE_CONCEPT_REVIEW, TYPE_GUIDED_PRACTICE, TYPE_QUESTION_PRACTICE, TYPE_REVISION,
    PRIORITY_HIGH, PRIORITY_MEDIUM, PRIORITY_LOW,
)
from app.services import remediation_service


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
# Helpers
# ---------------------------------------------------------------------------
_counter = 0

def _next_id():
    global _counter
    _counter += 1
    return _counter


def _create_user(db, name="RemStudent"):
    cid = _next_id()
    u = User(name=f"{name}_{cid}", email=f"rem_{cid}@example.com")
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


def _create_session(db, user_id):
    s = AssessmentSession(user_id=user_id, assessment_type="practice", status="completed")
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_question(db, difficulty="easy"):
    q = Question(
        question_text=f"Question {_next_id()}",
        question_type="mcq",
        difficulty=difficulty,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


def _record_response(db, session_id, skill_id, is_correct, difficulty="easy"):
    q = _create_question(db, difficulty=difficulty)
    qs = QuestionSkill(question_id=q.id, skill_id=skill_id, weight=1.0)
    db.add(qs)
    db.commit()
    resp = Response(
        assessment_session_id=session_id,
        question_id=q.id,
        answer_text="answer",
        is_correct=is_correct,
        is_answered=True,
        response_time_seconds=10,
    )
    db.add(resp)
    db.commit()
    db.refresh(resp)
    return q


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_generate_plan_with_foundational_gaps(db):
    """Case 1: Plan assigns HIGH priority to strict prereqs with low performance."""
    u = _create_user(db)
    prereq = _create_skill(db, "FoundationalPython", "Programming Language")
    target = _create_skill(db, "TargetFastAPI", "Web Development")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    sess = _create_session(db, u.id)
    # Prereq has low performance (1/5 correct -> k ~ 0.33, N=5)
    _setup_skill_state(db, u.id, prereq.id, alpha=3.0, beta=6.0, observed_count=5)
    _record_response(db, sess.id, prereq.id, is_correct=False)
    _record_response(db, sess.id, prereq.id, is_correct=False)
    _record_response(db, sess.id, prereq.id, is_correct=False)

    # Target has low performance (0/3 correct -> k ~ 0.28, N=3)
    _setup_skill_state(db, u.id, target.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)

    assert plan.user_id == u.id
    assert plan.target_skill_id == target.id
    assert plan.status == PLAN_NOT_STARTED
    assert plan.total_activities > 0

    # Prereq activities must have HIGH priority
    prereq_activities = [a for a in plan.activities if a.skill_id == prereq.id]
    assert len(prereq_activities) > 0
    assert all(a.priority == PRIORITY_HIGH for a in prereq_activities)

    # Target activities must have MEDIUM priority
    target_activities = [a for a in plan.activities if a.skill_id == target.id]
    assert len(target_activities) > 0
    assert all(a.priority == PRIORITY_MEDIUM for a in target_activities)


def test_generate_plan_with_adequate_prerequisites(db):
    """Case 2: Prerequisite with adequate performance receives LOW priority revision."""
    u = _create_user(db)
    prereq = _create_skill(db, "AdequateSQL", "Database")
    target = _create_skill(db, "AdvancedDB", "Database")
    _create_edge(db, prereq.id, target.id, REL_STRICT)

    sess = _create_session(db, u.id)
    # Prereq has adequate performance (k >= 0.65, N=5)
    _setup_skill_state(db, u.id, prereq.id, alpha=6.0, beta=2.0, observed_count=4)
    _record_response(db, sess.id, prereq.id, is_correct=True)
    _record_response(db, sess.id, prereq.id, is_correct=True)
    _record_response(db, sess.id, prereq.id, is_correct=True)

    # Target has low performance
    _setup_skill_state(db, u.id, target.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)

    prereq_activities = [a for a in plan.activities if a.skill_id == prereq.id]
    assert len(prereq_activities) > 0
    assert all(a.priority == PRIORITY_LOW for a in prereq_activities)
    assert all(a.activity_type == TYPE_REVISION for a in prereq_activities)


def test_generate_plan_isolated_skill(db):
    """Case 3: Skill with no prerequisites generates valid plan without error."""
    u = _create_user(db)
    isolated = _create_skill(db, "IsolatedSkill", "General")

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, isolated.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, isolated.id, is_correct=False)
    _record_response(db, sess.id, isolated.id, is_correct=False)
    _record_response(db, sess.id, isolated.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, isolated.id)

    assert plan is not None
    assert plan.target_skill_id == isolated.id
    assert all(a.skill_id == isolated.id for a in plan.activities)


def test_topological_dependency_ordering(db):
    """Case 4: Activities respect topological order: A -> B -> C means A before B before C."""
    u = _create_user(db)
    skill_a = _create_skill(db, "TopoA", "DSA")
    skill_b = _create_skill(db, "TopoB", "DSA")
    skill_c = _create_skill(db, "TopoC", "DSA")

    _create_edge(db, skill_a.id, skill_b.id, REL_STRICT)
    _create_edge(db, skill_b.id, skill_c.id, REL_STRICT)

    sess = _create_session(db, u.id)
    for sid in [skill_a.id, skill_b.id, skill_c.id]:
        _setup_skill_state(db, u.id, sid, alpha=2.0, beta=5.0, observed_count=3)
        _record_response(db, sess.id, sid, is_correct=False)
        _record_response(db, sess.id, sid, is_correct=False)
        _record_response(db, sess.id, sid, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, skill_c.id)

    # Check order of first appearance of each skill
    seen_skills = []
    for a in plan.activities:
        if a.skill_id not in seen_skills:
            seen_skills.append(a.skill_id)

    assert seen_skills.index(skill_a.id) < seen_skills.index(skill_b.id)
    assert seen_skills.index(skill_b.id) < seen_skills.index(skill_c.id)


def test_activity_priority_assignment(db):
    """Case 5: Gaps get HIGH, target gets MEDIUM, adequate get LOW."""
    u = _create_user(db)
    weak_prereq = _create_skill(db, "PrioWeakPrereq", "Prog")
    good_prereq = _create_skill(db, "PrioGoodPrereq", "Prog")
    target = _create_skill(db, "PrioTarget", "Web")

    _create_edge(db, weak_prereq.id, target.id, REL_STRICT)
    _create_edge(db, good_prereq.id, target.id, REL_STRICT)

    sess = _create_session(db, u.id)
    # Weak prereq (k < 0.45, N=3)
    _setup_skill_state(db, u.id, weak_prereq.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)

    # Good prereq (k >= 0.65, N=4)
    _setup_skill_state(db, u.id, good_prereq.id, alpha=6.0, beta=2.0, observed_count=4)
    _record_response(db, sess.id, good_prereq.id, is_correct=True)
    _record_response(db, sess.id, good_prereq.id, is_correct=True)
    _record_response(db, sess.id, good_prereq.id, is_correct=True)

    # Target (low performance)
    _setup_skill_state(db, u.id, target.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)
    _record_response(db, sess.id, target.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)

    for a in plan.activities:
        if a.skill_id == weak_prereq.id:
            assert a.priority == PRIORITY_HIGH
        elif a.skill_id == target.id:
            assert a.priority == PRIORITY_MEDIUM
        elif a.skill_id == good_prereq.id:
            assert a.priority == PRIORITY_LOW


def test_questions_mapped_to_activities(db):
    """Case 6: Practice questions from question bank are mapped to activities."""
    u = _create_user(db)
    skill = _create_skill(db, "QMappedSkill", "Prog")

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, skill.id, alpha=2.0, beta=5.0, observed_count=3)
    q1 = _record_response(db, sess.id, skill.id, is_correct=False)
    q2 = _record_response(db, sess.id, skill.id, is_correct=False)
    q3 = _record_response(db, sess.id, skill.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, skill.id)

    question_activities = [a for a in plan.activities if a.activity_type == TYPE_QUESTION_PRACTICE]
    assert len(question_activities) > 0
    assigned_q_ids = {a.question_id for a in question_activities}
    assert assigned_q_ids.issubset({q1.id, q2.id, q3.id})


def test_skill_without_questions_generates_concept_review(db):
    """Case 7: Skill with no question bank entries still creates CONCEPT_REVIEW without error."""
    u = _create_user(db)
    skill = _create_skill(db, "NoQSkill", "Prog")

    # Has skill state but NO questions linked via QuestionSkill
    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, skill.id, alpha=2.0, beta=5.0, observed_count=3)

    plan = remediation_service.generate_remediation_plan(db, u.id, skill.id)

    assert plan is not None
    assert len(plan.activities) > 0
    concept_reviews = [a for a in plan.activities if a.activity_type == TYPE_CONCEPT_REVIEW]
    assert len(concept_reviews) > 0
    # No question practice activities since no questions exist
    assert all(a.question_id is None for a in plan.activities)


def test_activity_status_transition_start(db):
    """Case 8: NOT_STARTED -> IN_PROGRESS sets started_at timestamp."""
    u = _create_user(db)
    s = _create_skill(db, "TransStartSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    act = plan.activities[0]
    assert act.status == ACTIVITY_NOT_STARTED
    assert act.started_at is None

    updated = remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_IN_PROGRESS)
    assert updated.status == ACTIVITY_IN_PROGRESS
    assert updated.started_at is not None


def test_activity_status_transition_complete(db):
    """Case 9: IN_PROGRESS -> COMPLETED sets completed_at timestamp."""
    u = _create_user(db)
    s = _create_skill(db, "TransCompleteSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    act = plan.activities[0]
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_IN_PROGRESS)

    completed = remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)
    assert completed.status == ACTIVITY_COMPLETED
    assert completed.completed_at is not None


def test_activity_status_transition_skip(db):
    """Case 10: Transition to SKIPPED sets completed_at timestamp."""
    u = _create_user(db)
    s = _create_skill(db, "TransSkipSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    act = plan.activities[0]
    skipped = remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_SKIPPED)
    assert skipped.status == ACTIVITY_SKIPPED
    assert skipped.completed_at is not None


def test_invalid_activity_status_transition(db):
    """Case 11: Invalid transitions (e.g. COMPLETED -> NOT_STARTED) are rejected with ValueError."""
    u = _create_user(db)
    s = _create_skill(db, "InvalidTransSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    act = plan.activities[0]
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_IN_PROGRESS)
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)

    # Trying to move back to NOT_STARTED
    with pytest.raises(ValueError, match="Invalid activity status transition"):
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_NOT_STARTED)

    # Invalid status string
    with pytest.raises(ValueError, match="Invalid activity status"):
        remediation_service.update_activity_status(db, act.id, u.id, "NON_EXISTENT_STATUS")


def test_plan_progress_calculation(db):
    """Case 12: Progress percentage accurately matches completed / total."""
    u = _create_user(db)
    s = _create_skill(db, "ProgressSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    total = plan.total_activities
    assert total > 0
    assert remediation_service.calculate_plan_progress(plan) == 0.0

    # Complete one activity
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_IN_PROGRESS)
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_COMPLETED)

    db.refresh(plan)
    expected_pct = round((1 / total) * 100, 1)
    assert remediation_service.calculate_plan_progress(plan) == expected_pct


def test_plan_auto_transition_in_progress(db):
    """Case 13: Plan status auto-transitions to IN_PROGRESS upon first activity action."""
    u = _create_user(db)
    weak_prereq = _create_skill(db, "ProgPrereq")
    target = _create_skill(db, "AutoInProgSkill")
    _create_edge(db, weak_prereq.id, target.id, REL_STRICT)

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, weak_prereq.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)

    assert plan.status == PLAN_NOT_STARTED
    assert plan.total_activities > 1

    # First test: setting an activity to IN_PROGRESS transitions plan to IN_PROGRESS
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_IN_PROGRESS)
    db.refresh(plan)
    assert plan.status == PLAN_IN_PROGRESS

    # Completing one activity (out of >1) keeps plan IN_PROGRESS
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_COMPLETED)
    db.refresh(plan)
    assert plan.status == PLAN_IN_PROGRESS


def test_plan_auto_transition_completed(db):
    """Case 14: Plan status auto-transitions to COMPLETED when all activities are done."""
    u = _create_user(db)
    s = _create_skill(db, "AutoCompSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    for act in plan.activities:
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_IN_PROGRESS)
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)

    db.refresh(plan)
    assert plan.status == PLAN_COMPLETED
    assert plan.completed_activities == plan.total_activities


def test_plan_manual_status_update(db):
    """Case 15: Manual plan status update (e.g. to ABANDONED) succeeds."""
    u = _create_user(db)
    s = _create_skill(db, "ManualStatusSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    updated = remediation_service.update_plan_status(db, plan.id, u.id, PLAN_ABANDONED)
    assert updated.status == PLAN_ABANDONED


def test_invalid_plan_status_transition(db):
    """Case 16: Invalid plan status transition rejected with ValueError."""
    u = _create_user(db)
    s = _create_skill(db, "InvalidPlanTransSkill")
    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    remediation_service.update_plan_status(db, plan.id, u.id, PLAN_IN_PROGRESS)
    remediation_service.update_plan_status(db, plan.id, u.id, PLAN_COMPLETED)

    # Trying to move from COMPLETED back to NOT_STARTED
    with pytest.raises(ValueError, match="Invalid plan status transition"):
        remediation_service.update_plan_status(db, plan.id, u.id, PLAN_NOT_STARTED)


def test_user_ownership_validation(client, db):
    """Case 17: User cannot access or update another user's plan (403 Forbidden)."""
    user_a = _create_user(db, "OwnerA")
    user_b = _create_user(db, "OwnerB")
    s = _create_skill(db, "OwnershipSkill")

    plan_a = remediation_service.generate_remediation_plan(db, user_a.id, s.id)

    # User B tries to GET User A's plan
    res = client.get(f"/api/remediation/plans/{plan_a.id}", headers={"X-User-ID": str(user_b.id)})
    assert res.status_code == 403

    # User B tries to PATCH User A's activity
    res = client.patch(
        f"/api/remediation/activities/{plan_a.activities[0].id}",
        json={"status": "IN_PROGRESS"},
        headers={"X-User-ID": str(user_b.id)},
    )
    assert res.status_code == 403

    # User B tries to PATCH User A's plan status
    res = client.patch(
        f"/api/remediation/plans/{plan_a.id}/status",
        json={"status": "ABANDONED"},
        headers={"X-User-ID": str(user_b.id)},
    )
    assert res.status_code == 403


def test_historical_plans_preserved(db):
    """Case 18: Generating a second plan preserves the first plan completely."""
    u = _create_user(db)
    s1 = _create_skill(db, "HistSkill1")
    s2 = _create_skill(db, "HistSkill2")

    plan1 = remediation_service.generate_remediation_plan(db, u.id, s1.id)
    plan2 = remediation_service.generate_remediation_plan(db, u.id, s2.id)

    plans = remediation_service.get_user_plans(db, u.id)
    plan_ids = [p.id for p in plans]

    assert plan1.id in plan_ids
    assert plan2.id in plan_ids
    assert len(plans) == 2


def test_regenerate_same_skill_creates_new_plan(db):
    """Case 19: Re-generating a plan for the same skill creates an independent new plan."""
    u = _create_user(db)
    s = _create_skill(db, "RegenSkill")

    plan1 = remediation_service.generate_remediation_plan(db, u.id, s.id)
    plan2 = remediation_service.generate_remediation_plan(db, u.id, s.id)

    assert plan1.id != plan2.id
    plans = remediation_service.get_user_plans(db, u.id)
    assert len(plans) == 2


def test_skill_twin_parameters_not_mutated(db):
    """Case 20: Remediation plan generation and activity completion do NOT alter Bayesian alpha/beta."""
    u = _create_user(db)
    s = _create_skill(db, "NoMutationSkill")

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)

    state_before = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    alpha_before = float(state_before.alpha)
    beta_before = float(state_before.beta)
    k_before = float(state_before.knowledge_estimate)

    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)

    for act in plan.activities:
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_IN_PROGRESS)
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)

    db.refresh(state_before)
    assert float(state_before.alpha) == alpha_before
    assert float(state_before.beta) == beta_before
    assert float(state_before.knowledge_estimate) == k_before


# ---------------------------------------------------------------------------
# Check 1 & Check 2 Audit Tests
# ---------------------------------------------------------------------------

def test_target_skill_insufficient_evidence_with_prereq_gap(db, client):
    """
    Check 1 Test: Target skill has ZERO responses, while strict prerequisite
    has a verified possible foundational gap (N=5, k < 0.45, uncertainty <= 0.20).
    Verifies:
      - Target skill is not described as confirmed weak.
      - Target activities emphasize diagnostic baseline assessment.
      - Prerequisite gap receives HIGH priority.
      - Prerequisite activities are ordered before target activities.
      - API response includes target_evidence_status = 'INSUFFICIENT_EVIDENCE'.
    """
    u = _create_user(db, "Check1Student")
    weak_prereq = _create_skill(db, "VerifiedPrereqGap", "DSA")
    target = _create_skill(db, "ZeroEvidenceTarget", "DSA")
    _create_edge(db, weak_prereq.id, target.id, REL_STRICT)

    # Prereq has low performance with verified evidence (1 correct, 4 incorrect)
    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, weak_prereq.id, alpha=3.0, beta=6.0, observed_count=5)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)

    # Target skill has ZERO responses (no skill state or observed_count=0)
    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)

    # Verify prerequisite activities have HIGH priority
    prereq_acts = [a for a in plan.activities if a.skill_id == weak_prereq.id]
    assert len(prereq_acts) > 0
    assert all(a.priority == PRIORITY_HIGH for a in prereq_acts)

    # Verify target activities do NOT have HIGH priority and describe baseline assessment
    target_acts = [a for a in plan.activities if a.skill_id == target.id]
    assert len(target_acts) > 0
    assert all(a.priority != PRIORITY_HIGH for a in target_acts)
    assert any("Baseline" in a.title or "Diagnostic" in a.title for a in target_acts)
    assert any("baseline" in a.description.lower() for a in target_acts)

    # Verify DAG order: prereq activities before target activities
    first_prereq_idx = min(a.order_index for a in prereq_acts)
    first_target_idx = min(a.order_index for a in target_acts)
    assert first_prereq_idx < first_target_idx

    # Verify API response contains target evidence status
    res = client.get(f"/api/remediation/plans/{plan.id}", headers={"X-User-ID": str(u.id)})
    assert res.status_code == 200
    plan_data = res.json()
    assert plan_data["target_evidence_status"] == "INSUFFICIENT_EVIDENCE"
    assert "diagnostic assessment" in plan_data["target_diagnostic_message"].lower()


def test_skipped_activities_do_not_count_as_completed(db):
    """
    Check 2 Test: SKIPPED activities do NOT count as completed activities.
    Progress percentage uses completed activities only.
    """
    u = _create_user(db, "SkipProgressUser")
    s = _create_skill(db, "SkipProgressSkill")

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)
    total = plan.total_activities
    assert total >= 2

    # Skip first activity
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_SKIPPED)
    db.refresh(plan)

    # Skipped activity must NOT count as completed
    assert plan.completed_activities == 0
    assert remediation_service.calculate_plan_progress(plan) == 0.0

    # Complete second activity
    remediation_service.update_activity_status(db, plan.activities[1].id, u.id, ACTIVITY_IN_PROGRESS)
    remediation_service.update_activity_status(db, plan.activities[1].id, u.id, ACTIVITY_COMPLETED)
    db.refresh(plan)

    # Completed activities count must be exactly 1
    assert plan.completed_activities == 1
    expected_pct = round((1 / total) * 100, 1)
    assert remediation_service.calculate_plan_progress(plan) == expected_pct


def test_plan_not_completed_if_any_activity_skipped_or_incomplete(db):
    """
    Check 2 Test: A plan is NOT automatically marked COMPLETED if any
    activity is skipped or incomplete.
    """
    u = _create_user(db, "IncompletePlanUser")
    weak_prereq = _create_skill(db, "IncompPrereq")
    target = _create_skill(db, "IncompTarget")
    _create_edge(db, weak_prereq.id, target.id, REL_STRICT)

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, weak_prereq.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)
    _record_response(db, sess.id, weak_prereq.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, target.id)
    assert plan.total_activities >= 2

    # Skip the first activity
    remediation_service.update_activity_status(db, plan.activities[0].id, u.id, ACTIVITY_SKIPPED)

    # Complete all remaining activities
    for act in plan.activities[1:]:
        remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)

    db.refresh(plan)
    # Plan must NOT be marked COMPLETED because one activity was skipped
    assert plan.status == PLAN_IN_PROGRESS
    assert plan.status != PLAN_COMPLETED


def test_repeated_completion_requests_do_not_corrupt_progress(db):
    """
    Check 2 Test: Repeated completion requests on the same activity
    are idempotent and do not corrupt progress or completed_activities count.
    """
    u = _create_user(db, "RepeatCompUser")
    s = _create_skill(db, "RepeatCompSkill")

    sess = _create_session(db, u.id)
    _setup_skill_state(db, u.id, s.id, alpha=2.0, beta=5.0, observed_count=3)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)
    _record_response(db, sess.id, s.id, is_correct=False)

    plan = remediation_service.generate_remediation_plan(db, u.id, s.id)
    act = plan.activities[0]

    # First completion
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)
    db.refresh(plan)
    assert plan.completed_activities == 1

    # Second completion request (duplicate/retry)
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)
    db.refresh(plan)
    assert plan.completed_activities == 1

    # Third completion request
    remediation_service.update_activity_status(db, act.id, u.id, ACTIVITY_COMPLETED)
    db.refresh(plan)
    assert plan.completed_activities == 1

