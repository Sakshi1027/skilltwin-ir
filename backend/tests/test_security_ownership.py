"""
Phase 16 — Step 2B: PostgreSQL Ownership & Development Identity Security Tests

Uses isolated PostgreSQL fixtures (`pg_db`, `pg_client`) against `skilltwin_test`.
Verifies the development-only X-User-ID identity contract and resource-level
ownership isolation across all user-scoped routers.
"""

import io
import uuid
from datetime import datetime, timedelta, timezone

from app.models.assessment import AssessmentSession
from app.models.coding import CodingQuestion, CodingSubmission
from app.models.mock_interview import InterviewQuestion, InterviewSession
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.reassessment import ReassessmentAttempt
from app.models.remediation import RemediationActivity, RemediationPlan
from app.models.resume import Resume
from app.models.role import Role
from app.models.role_skill import RoleSkill
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.student_profile import StudentProfile
from app.models.timed_practice import TimedPracticeSession
from app.models.user import User


def _seed_two_users_and_resources(pg_db):
    """Create two distinct users (A and B) plus realistic resources owned by User B."""
    user_a = User(name="User A", email=f"usera_{uuid.uuid4().hex[:8]}@test.com")
    user_b = User(name="User B", email=f"userb_{uuid.uuid4().hex[:8]}@test.com")
    pg_db.add_all([user_a, user_b])
    pg_db.commit()
    pg_db.refresh(user_a)
    pg_db.refresh(user_b)

    role = Role(name=f"Role_{uuid.uuid4().hex[:6]}", description="Test role")
    skill = Skill(name=f"Skill_{uuid.uuid4().hex[:6]}", category="Programming")
    other_skill = Skill(name=f"OtherSkill_{uuid.uuid4().hex[:6]}", category="Databases")
    pg_db.add_all([role, skill, other_skill])
    pg_db.commit()
    pg_db.refresh(role)
    pg_db.refresh(skill)
    pg_db.refresh(other_skill)

    pg_db.add(RoleSkill(role_id=role.id, skill_id=skill.id, importance=0.9, required_level=0.65))

    profile_b = StudentProfile(
        user_id=user_b.id,
        education="B.Tech",
        college="Test Univ",
        graduation_year=2026,
        experience_level="Intermediate",
    )
    resume_b = Resume(
        user_id=user_b.id,
        file_name="user_b_resume.pdf",
        file_path="/tmp/user_b_resume.pdf",
        raw_text="Python SQL",
    )
    q_role = Question(
        question_text="What is 2+2?",
        question_type="mcq",
        difficulty="easy",
        options=["3", "4", "5", "6"],
        correct_answer="4",
        explanation="Basic math.",
    )
    q_unrelated = Question(
        question_text="Unrelated question?",
        question_type="mcq",
        difficulty="easy",
        options=["A", "B", "C", "D"],
        correct_answer="A",
        explanation="Unrelated.",
    )
    q_short = Question(
        question_text="Explain polymorphism.",
        question_type="short_answer",
        difficulty="medium",
        correct_answer="Objects of different classes respond to the same interface.",
        explanation="Core OOP concept.",
    )
    pg_db.add_all([profile_b, resume_b, q_role, q_unrelated, q_short])
    pg_db.commit()
    pg_db.refresh(resume_b)
    pg_db.refresh(q_role)
    pg_db.refresh(q_unrelated)
    pg_db.refresh(q_short)

    pg_db.add(QuestionSkill(question_id=q_role.id, skill_id=skill.id, weight=1.0))
    pg_db.add(QuestionSkill(question_id=q_unrelated.id, skill_id=other_skill.id, weight=1.0))
    pg_db.add(QuestionSkill(question_id=q_short.id, skill_id=skill.id, weight=1.0))

    skill_state_b = SkillState(
        user_id=user_b.id,
        skill_id=skill.id,
        alpha=5.0,
        beta=2.0,
        knowledge_estimate=5.0 / 7.0,
        uncertainty=0.14,
        observed_response_count=5,
    )
    session_b = AssessmentSession(
        user_id=user_b.id,
        role_id=role.id,
        assessment_type="diagnostic",
        question_ids=[q_role.id],
        status="started",
    )
    plan_b = RemediationPlan(
        user_id=user_b.id,
        target_skill_id=skill.id,
        status="NOT_STARTED",
    )
    cq = CodingQuestion(
        slug=f"sec-q-{uuid.uuid4().hex[:6]}",
        title="Print 1",
        description="Print 1",
        difficulty="easy",
        supported_languages=["python"],
        starter_code={"python": "print(1)"},
        sample_test_cases=[{"input": "", "expected_output": "1"}],
        hidden_test_cases=[{"input": "", "expected_output": "1"}],
        time_limit_seconds=2.0,
        memory_limit_mb=256,
        is_active=True,
    )
    pg_db.add_all([skill_state_b, session_b, plan_b, cq])
    pg_db.commit()
    pg_db.refresh(session_b)
    pg_db.refresh(plan_b)
    pg_db.refresh(cq)

    act_b = RemediationActivity(
        plan_id=plan_b.id,
        skill_id=skill.id,
        activity_type="CONCEPT_REVIEW",
        title="Review basics",
        description="Review",
        priority="HIGH",
        order_index=0,
        status="NOT_STARTED",
    )
    sub_b = CodingSubmission(
        user_id=user_b.id,
        coding_question_id=cq.id,
        language="python",
        source_code="print(1)",
        status="ACCEPTED",
        idempotency_key=uuid.uuid4().hex,
        request_fingerprint=uuid.uuid4().hex,
    )
    reassess_session_b = AssessmentSession(
        user_id=user_b.id,
        role_id=role.id,
        assessment_type="reassessment",
        status="started",
    )
    tp_assessment_b = AssessmentSession(
        user_id=user_b.id,
        role_id=role.id,
        assessment_type="timed_practice",
        status="started",
    )
    interview_b = InterviewSession(
        user_id=user_b.id,
        role_id=role.id,
        interview_type="technical",
        difficulty="medium",
        total_questions=1,
        duration_minutes=15,
        status="IN_PROGRESS",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    pg_db.add_all([act_b, sub_b, reassess_session_b, tp_assessment_b, interview_b])
    pg_db.commit()
    pg_db.refresh(act_b)
    pg_db.refresh(sub_b)
    pg_db.refresh(reassess_session_b)
    pg_db.refresh(tp_assessment_b)
    pg_db.refresh(interview_b)

    reassess_b = ReassessmentAttempt(
        user_id=user_b.id,
        remediation_plan_id=plan_b.id,
        assessment_session_id=reassess_session_b.id,
        target_skill_id=skill.id,
        attempt_number=1,
        status="IN_PROGRESS",
        baseline_snapshot={str(skill.id): {"knowledge": 0.5}},
        question_ids=[q_role.id],
    )
    tp_b = TimedPracticeSession(
        user_id=user_b.id,
        assessment_session_id=tp_assessment_b.id,
        total_questions=1,
        question_ids=[q_role.id],
        total_duration_seconds=300,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=300),
        status="IN_PROGRESS",
    )
    iq_b = InterviewQuestion(
        interview_id=interview_b.id,
        question_id=q_short.id,
        sequence_number=1,
    )
    pg_db.add_all([reassess_b, tp_b, iq_b])
    pg_db.commit()
    pg_db.refresh(reassess_b)
    pg_db.refresh(tp_b)
    pg_db.refresh(iq_b)

    return {
        "user_a": user_a,
        "user_b": user_b,
        "role": role,
        "skill": skill,
        "other_skill": other_skill,
        "resume_b": resume_b,
        "q_role": q_role,
        "q_unrelated": q_unrelated,
        "session_b": session_b,
        "plan_b": plan_b,
        "act_b": act_b,
        "reassess_b": reassess_b,
        "tp_b": tp_b,
        "cq": cq,
        "sub_b": sub_b,
        "interview_b": interview_b,
        "iq_b": iq_b,
    }


def test_public_onboarding_login_and_catalogs_accessible_without_header(pg_client, pg_db):
    data = _seed_two_users_and_resources(pg_db)

    # Public onboarding & login
    reg = pg_client.post(
        "/users",
        json={"name": "New Student", "email": f"new_{uuid.uuid4().hex[:6]}@test.com"},
    )
    assert reg.status_code == 201

    login = pg_client.post("/auth/login", json={"email": data["user_a"].email})
    assert login.status_code == 200
    assert login.json()["id"] == data["user_a"].id

    # Public catalogs
    assert pg_client.get("/roles").status_code == 200
    assert pg_client.get("/skills").status_code == 200
    assert pg_client.get("/questions").status_code == 200
    assert pg_client.get("/skill-dependencies").status_code == 200
    assert pg_client.get("/api/coding/languages").status_code == 200
    assert pg_client.get(f"/api/coding/questions/{data['cq'].id}").status_code == 200


def test_missing_and_invalid_identity_header_rejected(pg_client, pg_db):
    data = _seed_two_users_and_resources(pg_db)
    uid_b = data["user_b"].id

    # Missing X-User-ID -> 401 across all protected routers
    protected_gets = [
        f"/users/{uid_b}",
        f"/profiles/{uid_b}",
        f"/resumes/{data['resume_b'].id}",
        f"/assessments/{data['session_b'].id}",
        f"/skill-twin/{uid_b}",
        f"/skill-dependencies/student/{uid_b}",
        f"/api/root-cause/{data['skill'].id}?user_id={uid_b}",
        f"/api/remediation/plans?user_id={uid_b}",
        f"/api/reassessment/history?user_id={uid_b}",
        f"/api/timed-practice/history?user_id={uid_b}",
        f"/api/coding/submissions/history?user_id={uid_b}",
        f"/api/mock-interviews?user_id={uid_b}",
        f"/api/readiness/{uid_b}/{data['role'].id}",
    ]
    for path in protected_gets:
        res = pg_client.get(path)
        assert res.status_code == 401, f"Expected 401 for missing header on {path}, got {res.status_code}"

    # Invalid / non-positive / nonexistent X-User-ID
    assert pg_client.get(f"/users/{uid_b}", headers={"X-User-ID": "abc"}).status_code == 400
    assert pg_client.get(f"/users/{uid_b}", headers={"X-User-ID": "0"}).status_code == 400
    assert pg_client.get(f"/users/{uid_b}", headers={"X-User-ID": "-5"}).status_code == 400
    assert pg_client.get(f"/users/{uid_b}", headers={"X-User-ID": "999999"}).status_code == 401


def test_cross_user_access_modification_and_deletion_blocked(pg_client, pg_db):
    data = _seed_two_users_and_resources(pg_db)
    uid_a = data["user_a"].id
    uid_b = data["user_b"].id
    headers_a = {"X-User-ID": str(uid_a)}

    # 1. Users & Profiles (path and body mismatch)
    assert pg_client.get(f"/users/{uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/roles", headers=headers_a).status_code == 403
    assert pg_client.post(f"/users/{uid_b}/roles", json={"role_id": data["role"].id}, headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/skill-states", headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/resumes", headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/skills", headers=headers_a).status_code == 403
    assert pg_client.get(f"/profiles/{uid_b}", headers=headers_a).status_code == 403
    assert pg_client.put(
        f"/profiles/{uid_b}",
        json={"college": "Hacked"},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.post(
        "/profiles",
        json={"user_id": uid_b, "education": "B.Tech", "college": "X", "graduation_year": 2026, "experience_level": "Beginner"},
        headers=headers_a,
    ).status_code == 403

    # 2. Resumes (upload for B, read B, delete B)
    assert pg_client.post(
        "/resumes/",
        data={"user_id": str(uid_b)},
        files={"file": ("resume.pdf", io.BytesIO(b"%PDF-1.4\n"), "application/pdf")},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.get(f"/resumes/{data['resume_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.delete(f"/resumes/{data['resume_b'].id}", headers=headers_a).status_code == 403
    assert pg_db.query(Resume).filter(Resume.id == data["resume_b"].id).first() is not None

    # 3. Assessments (start, read, complete, results, responses, unrelated diagnostic question)
    assert pg_client.post("/assessments", json={"user_id": uid_b, "assessment_type": "practice"}, headers=headers_a).status_code == 403
    assert pg_client.post("/assessments/diagnostic/start", json={"user_id": uid_b}, headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/assessments", headers=headers_a).status_code == 403
    assert pg_client.get(f"/assessments/{data['session_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.patch(f"/assessments/{data['session_b'].id}/complete", headers=headers_a).status_code == 403
    assert pg_client.get(f"/assessments/{data['session_b'].id}/diagnostic/results", headers=headers_a).status_code == 403
    assert pg_client.get(f"/assessments/{data['session_b'].id}/responses", headers=headers_a).status_code == 403
    assert pg_client.post(
        f"/assessments/{data['session_b'].id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "is_correct": True, "response_time_seconds": 5},
        headers=headers_a,
    ).status_code == 403

    # Also verify owner cannot submit an unrelated question to a diagnostic session
    headers_b = {"X-User-ID": str(uid_b)}
    assert pg_client.post(
        f"/assessments/{data['session_b'].id}/responses",
        json={"question_id": data["q_unrelated"].id, "answer_text": "A", "is_correct": True, "response_time_seconds": 5},
        headers=headers_b,
    ).status_code == 400

    # 4. Skill Twin, Dependency Graph, Root Cause (query override blocked)
    assert pg_client.get(f"/skill-twin/{uid_b}", headers=headers_a).status_code == 403
    assert pg_client.post(f"/skill-twin/{uid_b}/recompute", headers=headers_a).status_code == 403
    assert pg_client.get(f"/skill-dependencies/student/{uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/root-cause/{data['skill'].id}?user_id={uid_b}", headers=headers_a).status_code == 403

    # 5. Remediation plan & nested activity
    assert pg_client.post(
        "/api/remediation/plans",
        json={"user_id": uid_b, "target_skill_id": data["skill"].id},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.get(f"/api/remediation/plans?user_id={uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/remediation/plans/{data['plan_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.patch(
        f"/api/remediation/plans/{data['plan_b'].id}/status",
        json={"status": "COMPLETED"},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.patch(
        f"/api/remediation/activities/{data['act_b'].id}",
        json={"status": "COMPLETED"},
        headers=headers_a,
    ).status_code == 403

    # 6. Reassessment
    assert pg_client.post(f"/api/reassessment/plans/{data['plan_b'].id}/start", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/reassessment/{data['reassess_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.post(
        f"/api/reassessment/{data['reassess_b'].id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "response_time_seconds": 5},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.post(f"/api/reassessment/{data['reassess_b'].id}/complete", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/reassessment/{data['reassess_b'].id}/report", headers=headers_a).status_code == 403

    # 7. Timed Practice
    assert pg_client.get(f"/api/timed-practice/{data['tp_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.post(
        f"/api/timed-practice/{data['tp_b'].id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "time_spent_seconds": 5},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.post(f"/api/timed-practice/{data['tp_b'].id}/complete", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/timed-practice/{data['tp_b'].id}/report", headers=headers_a).status_code == 403

    # 8. Coding submissions
    assert pg_client.get(f"/api/coding/submissions/{data['sub_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/coding/submissions/history?user_id={uid_b}", headers=headers_a).status_code == 403

    # 9. Mock interviews
    assert pg_client.get(f"/api/mock-interviews/{data['interview_b'].id}", headers=headers_a).status_code == 403
    assert pg_client.post(
        f"/api/mock-interviews/{data['interview_b'].id}/answers",
        json={"interview_question_id": data["iq_b"].id, "answer_text": "test", "response_time_seconds": 5},
        headers=headers_a,
    ).status_code == 403
    assert pg_client.post(f"/api/mock-interviews/{data['interview_b'].id}/complete", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/mock-interviews/{data['interview_b'].id}/report", headers=headers_a).status_code == 403

    # 10. Readiness
    assert pg_client.get(f"/api/readiness/{uid_b}/{data['role'].id}", headers=headers_a).status_code == 403

    # Verify User B's SkillState and session were NOT mutated by User A's attempts
    pg_db.expire_all()
    st_b = pg_db.query(SkillState).filter(SkillState.user_id == uid_b, SkillState.skill_id == data["skill"].id).first()
    assert float(st_b.alpha) == 5.0
    assert float(st_b.beta) == 2.0
    sess_b = pg_db.query(AssessmentSession).filter(AssessmentSession.id == data["session_b"].id).first()
    assert sess_b.status == "started"


def test_legitimate_same_user_requests_succeed_with_header(pg_client, pg_db):
    data = _seed_two_users_and_resources(pg_db)
    uid_b = data["user_b"].id
    headers_b = {"X-User-ID": str(uid_b)}

    assert pg_client.get(f"/users/{uid_b}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/profiles/{uid_b}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/resumes/{data['resume_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/assessments/{data['session_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/skill-twin/{uid_b}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/skill-dependencies/student/{uid_b}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/remediation/plans/{data['plan_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/reassessment/{data['reassess_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/timed-practice/{data['tp_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/coding/submissions/{data['sub_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/mock-interviews/{data['interview_b'].id}", headers=headers_b).status_code == 200
    assert pg_client.get(f"/api/readiness/{uid_b}/{data['role'].id}", headers=headers_b).status_code == 200


def test_assessment_and_reassessment_question_membership_enforced(pg_client, pg_db):
    """Assessment and reassessment responses require the question to be in persisted question_ids (fail closed)."""
    from app.models.response import Response

    data = _seed_two_users_and_resources(pg_db)
    uid_b = data["user_b"].id
    headers_b = {"X-User-ID": str(uid_b)}

    # Also add an unselected question that maps to the SAME role skill!
    q_same_skill_unselected = Question(
        question_text="Same-skill unselected question?",
        question_type="mcq",
        difficulty="easy",
        options=["1", "2", "3", "4"],
        correct_answer="1",
        explanation="Same skill, not selected for session.",
    )
    pg_db.add(q_same_skill_unselected)
    pg_db.commit()
    pg_db.refresh(q_same_skill_unselected)
    pg_db.add(QuestionSkill(question_id=q_same_skill_unselected.id, skill_id=data["skill"].id, weight=1.0))
    pg_db.commit()

    # 1. Assessment: unselected same-skill question rejected (400), no Response or SkillState mutation
    resp_before = pg_db.query(Response).count()
    r_bad_assess = pg_client.post(
        f"/assessments/{data['session_b'].id}/responses",
        json={"question_id": q_same_skill_unselected.id, "answer_text": "1", "response_time_seconds": 5},
        headers=headers_b,
    )
    assert r_bad_assess.status_code == 400
    assert pg_db.query(Response).count() == resp_before

    # Legacy assessment session with question_ids=None fails closed (400)
    legacy_session = AssessmentSession(
        user_id=uid_b,
        role_id=data["role"].id,
        assessment_type="practice",
        question_ids=None,
        status="in_progress",
    )
    pg_db.add(legacy_session)
    pg_db.commit()
    pg_db.refresh(legacy_session)
    r_legacy_assess = pg_client.post(
        f"/assessments/{legacy_session.id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "response_time_seconds": 5},
        headers=headers_b,
    )
    assert r_legacy_assess.status_code == 400
    assert pg_db.query(Response).count() == resp_before

    # Assessment: valid selected question succeeds (201)
    r_good_assess = pg_client.post(
        f"/assessments/{data['session_b'].id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "response_time_seconds": 5},
        headers=headers_b,
    )
    assert r_good_assess.status_code == 201
    resp_after_assess = pg_db.query(Response).count()
    assert resp_after_assess == resp_before + 1

    # 2. Reassessment: unselected question rejected (400), no Response or SkillState mutation
    st_before = pg_db.query(SkillState).filter(SkillState.user_id == uid_b, SkillState.skill_id == data["skill"].id).first()
    alpha_before = float(st_before.alpha)
    beta_before = float(st_before.beta)

    r_bad_reassess = pg_client.post(
        f"/api/reassessment/{data['reassess_b'].id}/responses",
        json={"question_id": q_same_skill_unselected.id, "answer_text": "1", "response_time_seconds": 5},
        headers=headers_b,
    )
    assert r_bad_reassess.status_code == 400
    assert pg_db.query(Response).count() == resp_after_assess

    pg_db.expire_all()
    st_mid = pg_db.query(SkillState).filter(SkillState.user_id == uid_b, SkillState.skill_id == data["skill"].id).first()
    assert float(st_mid.alpha) == alpha_before
    assert float(st_mid.beta) == beta_before

    # Legacy reassessment attempt with question_ids=None fails closed (400)
    legacy_reassess = ReassessmentAttempt(
        user_id=uid_b,
        remediation_plan_id=data["plan_b"].id,
        assessment_session_id=legacy_session.id,
        target_skill_id=data["skill"].id,
        attempt_number=2,
        status="IN_PROGRESS",
        baseline_snapshot={str(data["skill"].id): {"knowledge": 0.5}},
        question_ids=None,
    )
    pg_db.add(legacy_reassess)
    pg_db.commit()
    pg_db.refresh(legacy_reassess)
    assert pg_client.post(
        f"/api/reassessment/{legacy_reassess.id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "response_time_seconds": 5},
        headers=headers_b,
    ).status_code == 400
    assert pg_db.query(Response).count() == resp_after_assess

    # Reassessment: valid selected question succeeds (201)
    r_good_reassess = pg_client.post(
        f"/api/reassessment/{data['reassess_b'].id}/responses",
        json={"question_id": data["q_role"].id, "answer_text": "4", "response_time_seconds": 5},
        headers=headers_b,
    )
    assert r_good_reassess.status_code == 201
    assert pg_db.query(Response).count() == resp_after_assess + 1


def test_previously_uncovered_protected_routes_and_history_mismatch(pg_client, pg_db):
    """Cover remaining protected endpoints (401 missing, 403 cross-user, 200 same-user)."""
    data = _seed_two_users_and_resources(pg_db)
    uid_a = data["user_a"].id
    uid_b = data["user_b"].id
    headers_a = {"X-User-ID": str(uid_a)}
    headers_b = {"X-User-ID": str(uid_b)}

    # 1. GET /users/{id}/skill-states/{skill_id}
    assert pg_client.get(f"/users/{uid_b}/skill-states/{data['skill'].id}").status_code == 401
    assert pg_client.get(f"/users/{uid_b}/skill-states/{data['skill'].id}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/skill-states/{data['skill'].id}", headers=headers_b).status_code == 200

    # 2. GET /users/{id}/recommendations
    assert pg_client.get(f"/users/{uid_b}/recommendations").status_code == 401
    assert pg_client.get(f"/users/{uid_b}/recommendations", headers=headers_a).status_code == 403
    assert pg_client.get(f"/users/{uid_b}/recommendations", headers=headers_b).status_code == 200

    # 3. GET /root-cause/{target_skill_id} (non-/api alias)
    assert pg_client.get(f"/root-cause/{data['skill'].id}?user_id={uid_b}").status_code == 401
    assert pg_client.get(f"/root-cause/{data['skill'].id}?user_id={uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/root-cause/{data['skill'].id}?user_id={uid_b}", headers=headers_b).status_code == 200

    # 4. POST /api/timed-practice/start
    tp_payload = {"total_questions": 1, "duration_minutes": 5}
    assert pg_client.post(f"/api/timed-practice/start?user_id={uid_b}", json=tp_payload).status_code == 401
    assert pg_client.post(f"/api/timed-practice/start?user_id={uid_b}", json=tp_payload, headers=headers_a).status_code == 403

    # 5. POST /api/coding/run and POST /api/coding/submit
    run_payload = {"question_id": data["cq"].id, "language": "python", "source_code": "print(1)"}
    sub_payload = {**run_payload, "idempotency_key": uuid.uuid4().hex}
    assert pg_client.post(f"/api/coding/run?user_id={uid_b}", json=run_payload).status_code == 401
    assert pg_client.post(f"/api/coding/run?user_id={uid_b}", json=run_payload, headers=headers_a).status_code == 403
    assert pg_client.post(f"/api/coding/submit?user_id={uid_b}", json=sub_payload).status_code == 401
    assert pg_client.post(f"/api/coding/submit?user_id={uid_b}", json=sub_payload, headers=headers_a).status_code == 403

    # 6. POST /api/mock-interviews/start
    mi_payload = {"role_id": data["role"].id, "interview_type": "technical", "difficulty": "medium", "total_questions": 3, "duration_minutes": 15}
    assert pg_client.post(f"/api/mock-interviews/start?user_id={uid_b}", json=mi_payload).status_code == 401
    assert pg_client.post(f"/api/mock-interviews/start?user_id={uid_b}", json=mi_payload, headers=headers_a).status_code == 403

    # 7. Cross-user ?user_id= mismatch for history endpoints (403)
    assert pg_client.get(f"/api/reassessment/history?user_id={uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/timed-practice/history?user_id={uid_b}", headers=headers_a).status_code == 403
    assert pg_client.get(f"/api/mock-interviews?user_id={uid_b}", headers=headers_a).status_code == 403
