"""
tests/test_e2e_student_journey.py  —  Phase 16 Step 4

End-to-End Student Journey Integration Tests against isolated PostgreSQL (`skilltwin_test`).

Contains:
  1. `test_e2e_student_journey_core`:
     Full database-backed core workflow (Steps 1-14, 16-17) without live Docker execution.
  2. `test_e2e_complete_student_journey`:
     Full 17-stage workflow using the SAME student, user ID, PostgreSQL database,
     and persisted records throughout, including real Docker coding execution (Step 15).
     Explicitly skipped if Docker Python sandbox image is unavailable.
"""

from __future__ import annotations

import math
import os
import uuid
from typing import Any, Dict, List

import fitz  # PyMuPDF
import pytest
from sqlalchemy.orm import Session

from app.models.assessment import AssessmentSession
from app.models.coding import CodingQuestion, CodingSubmission, STATUS_ACCEPTED
from app.models.mock_interview import InterviewAnswer, InterviewSession
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.reassessment import ReassessmentAttempt
from app.models.remediation import RemediationActivity, RemediationPlan
from app.models.response import Response
from app.models.resume import Resume
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.student_profile import StudentProfile
from app.models.student_role import StudentRole
from app.models.student_skill import StudentSkill
from app.models.timed_practice import TimedPracticeSession
from app.models.user import User
from app.seed import seed_roles, seed_skills
from app.seed_coding import seed_coding_questions
from app.seed_dependencies import seed_skill_dependencies
from app.seed_interview_questions import seed_interview_questions
from app.seed_questions import seed_questions
from app.seed_role_skills import seed_role_skills
from app.services.code_execution_adapter import DockerSandboxExecutionProvider


PAIR_SUM_PYTHON_SOLUTION = """\
import sys

def solve():
    data = sys.stdin.read().split()
    if not data:
        return
    n, target = int(data[0]), int(data[1])
    arr = list(map(int, data[2:2+n]))
    pos = {}
    for idx, val in enumerate(arr):
        if val not in pos:
            pos[val] = []
        pos[val].append(idx)
    for i, a in enumerate(arr):
        need = target - a
        if need in pos:
            for j in pos[need]:
                if j > i:
                    print(f"{i} {j}")
                    return
    print(-1)

if __name__ == '__main__':
    solve()
"""


def _docker_ready(lang: str = "python") -> bool:
    return DockerSandboxExecutionProvider().get_available_languages().get(lang, False)


def _seed_reference_data(pg_db: Session) -> None:
    """Seed reference roles, skills, dependencies, role-skills, questions, coding, and interviews."""
    seed_roles(pg_db)
    seed_skills(pg_db)
    seed_skill_dependencies(pg_db)
    seed_role_skills(pg_db)
    seed_questions(pg_db)
    seed_coding_questions(pg_db)
    seed_interview_questions(pg_db)


def _build_sample_pdf_bytes(text: str) -> bytes:
    """Create a valid in-memory PDF with extractable text using PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _wrong_option_for(q: Question) -> str:
    """Return an incorrect option string for an MCQ question."""
    for opt in (q.options or []):
        if opt.strip().lower() != (q.correct_answer or "").strip().lower():
            return opt
    return "Definitely Incorrect Option"


# ---------------------------------------------------------------------------
# Stage Helpers (Shared between Core and Complete 17-Stage E2E Tests)
# ---------------------------------------------------------------------------

def _stage_onboarding_and_resume(
    pg_client,
    pg_db: Session,
    uploaded_file_paths: List[str],
) -> Dict[str, Any]:
    """Steps 1-5: Account creation, dev login, profile create/update, resume upload, role selection."""
    email = f"e2e.student.{uuid.uuid4().hex[:8]}@example.com"

    # 1. Create student account
    r_user = pg_client.post("/users", json={"name": "Aarav Mehta", "email": email})
    assert r_user.status_code == 201, r_user.text
    user_data = r_user.json()
    user_id = user_data["id"]
    headers = {"X-User-ID": str(user_id)}
    assert pg_db.query(User).filter(User.id == user_id).count() == 1

    # 2. Dev login
    r_login = pg_client.post("/auth/login", json={"email": email})
    assert r_login.status_code == 200, r_login.text
    assert r_login.json()["id"] == user_id

    # Ownership guard spot-check: missing or unknown X-User-ID -> 401; existing other user -> 403
    assert pg_client.get(f"/profiles/{user_id}").status_code == 401
    assert pg_client.get(f"/profiles/{user_id}", headers={"X-User-ID": str(user_id + 999)}).status_code == 401
    r_other = pg_client.post(
        "/users",
        json={"name": "Other Student", "email": f"e2e.other.{uuid.uuid4().hex[:8]}@example.com"},
    )
    assert r_other.status_code == 201, r_other.text
    other_id = r_other.json()["id"]
    assert pg_client.get(f"/profiles/{user_id}", headers={"X-User-ID": str(other_id)}).status_code == 403
    assert pg_client.get(f"/skill-twin/{user_id}", headers={"X-User-ID": str(other_id)}).status_code == 403

    # 3a. Create student profile
    r_prof = pg_client.post(
        "/profiles",
        headers=headers,
        json={
            "user_id": user_id,
            "education": "B.Tech Computer Science",
            "college": "RV College of Engineering",
            "graduation_year": 2026,
            "experience_level": "Beginner",
        },
    )
    assert r_prof.status_code == 201, r_prof.text

    # 3b. Update student profile
    r_prof_upd = pg_client.put(
        f"/profiles/{user_id}",
        headers=headers,
        json={
            "education": "B.E. Computer Science & Engineering",
            "college": "RV College of Engineering",
            "graduation_year": 2026,
            "experience_level": "Intermediate",
        },
    )
    assert r_prof_upd.status_code == 200, r_prof_upd.text
    assert r_prof_upd.json()["experience_level"] == "Intermediate"
    prof_row = pg_db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    assert prof_row is not None and prof_row.experience_level == "Intermediate"

    # 4. Upload resume & extract skills (resume must NOT mutate SkillState)
    pdf_bytes = _build_sample_pdf_bytes(
        "Skills: Python, SQL, Machine Learning, Data Preprocessing, Arrays, Git"
    )
    r_res = pg_client.post(
        "/resumes/",
        headers=headers,
        data={"user_id": str(user_id)},
        files={"file": ("e2e_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_res.status_code == 201, r_res.text
    resume_id = r_res.json()["id"]

    resume_row = pg_db.query(Resume).filter(Resume.id == resume_id).first()
    assert resume_row is not None
    uploaded_file_paths.append(resume_row.file_path)

    r_skills = pg_client.get(f"/users/{user_id}/skills", headers=headers)
    assert r_skills.status_code == 200, r_skills.text
    extracted_names = {s["skill_name"] for s in r_skills.json()}
    assert "Python" in extracted_names
    assert "SQL" in extracted_names
    assert pg_db.query(StudentSkill).filter(StudentSkill.user_id == user_id, StudentSkill.source == "resume").count() >= 2
    assert pg_db.query(SkillState).filter(SkillState.user_id == user_id).count() == 0

    # 5. Select target role: ML Engineer
    r_roles = pg_client.get("/roles")
    assert r_roles.status_code == 200, r_roles.text
    ml_role = next(r for r in r_roles.json() if r["name"] == "ML Engineer")
    role_id = ml_role["id"]

    r_sel = pg_client.post(
        f"/users/{user_id}/roles",
        headers=headers,
        json={"role_id": role_id, "is_active": True},
    )
    assert r_sel.status_code == 201, r_sel.text
    assert r_sel.json()["is_active"] is True
    assert (
        pg_db.query(StudentRole)
        .filter(StudentRole.user_id == user_id, StudentRole.role_id == role_id, StudentRole.is_active == True)  # noqa: E712
        .count()
        == 1
    )

    return {"user_id": user_id, "headers": headers, "role_id": role_id, "resume_id": resume_id}


def _stage_diagnostic_and_targeted_evidence(
    pg_client,
    pg_db: Session,
    user_id: int,
    headers: Dict[str, str],
) -> Dict[str, Any]:
    """
    Steps 6-7: Diagnostic assessment + targeted practice on Statistics and Probability (4 MCQs)
    and Machine Learning (3 MCQs) to establish deterministic Skill Twin & RCA baseline.
    """
    stats_skill = pg_db.query(Skill).filter(Skill.name == "Statistics and Probability").first()
    ml_skill = pg_db.query(Skill).filter(Skill.name == "Machine Learning").first()
    assert stats_skill is not None and ml_skill is not None

    stats_q_ids = {
        qs.question_id
        for qs in pg_db.query(QuestionSkill)
        .join(Question)
        .filter(QuestionSkill.skill_id == stats_skill.id, Question.question_type == "mcq")
        .all()
    }
    ml_q_ids = {
        qs.question_id
        for qs in pg_db.query(QuestionSkill)
        .join(Question)
        .filter(QuestionSkill.skill_id == ml_skill.id, Question.question_type == "mcq")
        .all()
    }
    assert len(stats_q_ids) == 4
    assert len(ml_q_ids) == 3

    # 6a. Start diagnostic assessment
    r_diag_start = pg_client.post(
        "/assessments/diagnostic/start",
        headers=headers,
        json={"user_id": user_id},
    )
    assert r_diag_start.status_code == 201, r_diag_start.text
    diag_data = r_diag_start.json()
    diag_session_id = diag_data["assessment_session"]["id"]
    diag_questions = diag_data["questions"]
    assert len(diag_questions) > 0

    # 6b. Submit diagnostic responses: wrong on Stats & ML, correct on all other skills
    asked_q_ids = set()
    expected_correct_count = 0
    expected_incorrect_count = 0
    for q_item in diag_questions:
        qid = q_item["id"]
        asked_q_ids.add(qid)
        q_row = pg_db.query(Question).filter(Question.id == qid).first()
        assert q_row is not None
        if qid in stats_q_ids or qid in ml_q_ids:
            answer = _wrong_option_for(q_row)
            expected_correct = False
            expected_incorrect_count += 1
        else:
            answer = q_row.correct_answer
            expected_correct = True
            expected_correct_count += 1

        r_resp = pg_client.post(
            f"/assessments/{diag_session_id}/responses",
            headers=headers,
            json={"question_id": qid, "answer_text": answer, "response_time_seconds": 12},
        )
        assert r_resp.status_code == 201, r_resp.text
        resp_json = r_resp.json()
        assert resp_json["is_correct"] is expected_correct
        assert resp_json["skill_twin_processed"] is True

    # 6c. Complete diagnostic & inspect results
    r_comp = pg_client.patch(f"/assessments/{diag_session_id}/complete", headers=headers)
    assert r_comp.status_code == 200, r_comp.text
    assert r_comp.json()["status"] == "completed"

    r_res = pg_client.get(f"/assessments/{diag_session_id}/diagnostic/results", headers=headers)
    assert r_res.status_code == 200, r_res.text
    diag_res = r_res.json()
    assert diag_res["total_questions"] == len(diag_questions)
    assert diag_res["correct_count"] == expected_correct_count
    assert diag_res["incorrect_count"] == expected_incorrect_count
    assert diag_res["correct_count"] + diag_res["incorrect_count"] == diag_res["total_questions"]
    assert diag_res["overall_accuracy"] == pytest.approx(
        (expected_correct_count / len(diag_questions)) * 100.0, abs=0.1
    )
    assert isinstance(diag_res["performance_by_skill"], dict) and len(diag_res["performance_by_skill"]) >= 1

    # 6d. Targeted practice for any remaining unasked Stats/ML MCQs so all 4 Stats + 3 ML are wrong
    remaining_rca_q_ids = sorted((stats_q_ids | ml_q_ids) - asked_q_ids)
    if remaining_rca_q_ids:
        r_prac = pg_client.post(
            "/assessments",
            headers=headers,
            json={
                "user_id": user_id,
                "assessment_type": "practice",
                "question_ids": remaining_rca_q_ids,
            },
        )
        assert r_prac.status_code == 201, r_prac.text
        prac_id = r_prac.json()["id"]

        for qid in remaining_rca_q_ids:
            q_row = pg_db.query(Question).filter(Question.id == qid).first()
            r_resp = pg_client.post(
                f"/assessments/{prac_id}/responses",
                headers=headers,
                json={"question_id": qid, "answer_text": _wrong_option_for(q_row), "response_time_seconds": 15},
            )
            assert r_resp.status_code == 201, r_resp.text
            assert r_resp.json()["is_correct"] is False

        r_prac_comp = pg_client.patch(f"/assessments/{prac_id}/complete", headers=headers)
        assert r_prac_comp.status_code == 200, r_prac_comp.text

    # 7. Verify Skill Twin exact Bayesian state for Stats (4 wrong) & ML (3 wrong)
    r_twin = pg_client.get(f"/skill-twin/{user_id}", headers=headers)
    assert r_twin.status_code == 200, r_twin.text
    twin_by_id = {item["skill_id"]: item for item in r_twin.json()["skill_twin"]}

    stats_twin = twin_by_id[stats_skill.id]
    assert stats_twin["alpha"] == pytest.approx(2.0, abs=1e-4)
    assert stats_twin["beta"] == pytest.approx(6.0, abs=1e-4)
    assert stats_twin["observed_response_count"] == 4
    assert stats_twin["knowledge_estimate"] == pytest.approx(0.25, abs=1e-3)
    assert stats_twin["uncertainty"] == pytest.approx(math.sqrt(12.0 / 576.0), abs=1e-3)

    ml_twin = twin_by_id[ml_skill.id]
    assert ml_twin["alpha"] == pytest.approx(2.0, abs=1e-4)
    assert ml_twin["beta"] == pytest.approx(5.0, abs=1e-4)
    assert ml_twin["observed_response_count"] == 3
    assert ml_twin["knowledge_estimate"] == pytest.approx(2.0 / 7.0, abs=1e-3)
    assert ml_twin["uncertainty"] == pytest.approx(math.sqrt(10.0 / 392.0), abs=1e-3)

    return {"stats_skill_id": stats_skill.id, "ml_skill_id": ml_skill.id}


def _stage_graph_rca_remediation_reassessment(
    pg_client,
    pg_db: Session,
    user_id: int,
    headers: Dict[str, str],
    stats_skill_id: int,
    ml_skill_id: int,
) -> Dict[str, Any]:
    """Steps 8-13: Dependency graph, RCA, remediation plan + completion, reassessment + comparison."""
    # 8. Inspect student dependency graph
    r_graph = pg_client.get(f"/skill-dependencies/student/{user_id}", headers=headers, params={"strict_only": True})
    assert r_graph.status_code == 200, r_graph.text
    graph_data = r_graph.json()
    assert any(
        e["prerequisite_skill_id"] == stats_skill_id and e["dependent_skill_id"] == ml_skill_id
        for e in graph_data["edges"]
    )

    # 9. Root Cause Analysis on Machine Learning -> must identify Statistics and Probability
    r_rca = pg_client.get(f"/root-cause/{ml_skill_id}", headers=headers)
    assert r_rca.status_code == 200, r_rca.text
    rca_data = r_rca.json()
    assert rca_data["overall_status"] == "ANALYSIS_AVAILABLE"
    gap_ids = {g["skill_id"] for g in rca_data["possible_foundational_gaps"]}
    assert stats_skill_id in gap_ids

    # 10. Generate personalized remediation plan
    r_plan = pg_client.post(
        "/api/remediation/plans",
        headers=headers,
        json={"user_id": user_id, "target_skill_id": ml_skill_id},
    )
    assert r_plan.status_code == 201, r_plan.text
    plan_data = r_plan.json()
    plan_id = plan_data["id"]
    activities = plan_data["activities"]
    assert len(activities) >= 1
    assert pg_db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).count() == 1

    # 11. Complete all remediation activities (SkillState must NOT change during remediation)
    stats_state_before = (
        pg_db.query(SkillState)
        .filter(SkillState.user_id == user_id, SkillState.skill_id == stats_skill_id)
        .first()
    )
    alpha_before = float(stats_state_before.alpha)

    for act in activities:
        r_in_prog = pg_client.patch(
            f"/api/remediation/activities/{act['id']}",
            headers=headers,
            json={"status": "IN_PROGRESS"},
        )
        assert r_in_prog.status_code == 200, r_in_prog.text
        r_done = pg_client.patch(
            f"/api/remediation/activities/{act['id']}",
            headers=headers,
            json={"status": "COMPLETED"},
        )
        assert r_done.status_code == 200, r_done.text

    r_plan_check = pg_client.get(f"/api/remediation/plans/{plan_id}", headers=headers)
    assert r_plan_check.status_code == 200, r_plan_check.text
    assert r_plan_check.json()["status"] == "COMPLETED"
    assert r_plan_check.json()["progress_percentage"] == 100.0
    pg_db.refresh(stats_state_before)
    assert float(stats_state_before.alpha) == alpha_before

    # 12. Start and complete reassessment (6 distinct questions)
    pg_db.expire_all()
    pre_re_states = {
        st.skill_id: (float(st.alpha), float(st.beta), st.observed_response_count)
        for st in pg_db.query(SkillState).filter(SkillState.user_id == user_id).all()
    }

    r_re_start = pg_client.post(
        f"/api/reassessment/plans/{plan_id}/start",
        headers=headers,
        params={"target_question_count": 6},
    )
    assert r_re_start.status_code == 201, r_re_start.text
    re_data = r_re_start.json()
    re_id = re_data["id"]
    re_questions = re_data["questions"]
    assert len(re_questions) == 6
    assert len({q["id"] for q in re_questions}) == 6

    re_skill_counts: Dict[int, int] = {}
    for q_item in re_questions:
        q_row = pg_db.query(Question).filter(Question.id == q_item["id"]).first()
        for qs in pg_db.query(QuestionSkill).filter(QuestionSkill.question_id == q_item["id"]).all():
            re_skill_counts[qs.skill_id] = re_skill_counts.get(qs.skill_id, 0) + 1
        r_ans = pg_client.post(
            f"/api/reassessment/{re_id}/responses",
            headers=headers,
            json={"question_id": q_item["id"], "answer_text": q_row.correct_answer, "response_time_seconds": 10},
        )
        assert r_ans.status_code == 201, r_ans.text
        assert r_ans.json()["is_correct"] is True

    r_re_comp = pg_client.post(f"/api/reassessment/{re_id}/complete", headers=headers)
    assert r_re_comp.status_code == 200, r_re_comp.text
    comp_report = r_re_comp.json()
    assert comp_report["overall_comparison_status"] == "ESTIMATED_IMPROVEMENT"

    # 13. Inspect comparison report & history + verify exact Bayesian math
    r_rep = pg_client.get(f"/api/reassessment/{re_id}/report", headers=headers)
    assert r_rep.status_code == 200, r_rep.text
    rep_data = r_rep.json()
    assert rep_data["overall_comparison_status"] == "ESTIMATED_IMPROVEMENT"
    skills_eval = {item["skill_id"]: item for item in rep_data["skills_evaluated"]}
    assert set(re_skill_counts.keys()).issubset(set(skills_eval.keys()))
    for sid, added_correct in re_skill_counts.items():
        comp_item = skills_eval[sid]
        assert comp_item["baseline_estimate"] is not None
        assert comp_item["post_estimate"] is not None
        assert comp_item["post_estimate"] > comp_item["baseline_estimate"]
        assert comp_item["delta_knowledge_estimate"] == pytest.approx(
            comp_item["post_estimate"] - comp_item["baseline_estimate"], abs=1e-3
        )
        assert comp_item["delta_knowledge_estimate"] > 0
        assert comp_item["reassessment_correct"] == added_correct
        assert comp_item["reassessment_incorrect"] == 0
        assert comp_item["comparison_status"] == "ESTIMATED_IMPROVEMENT"

    r_hist = pg_client.get("/api/reassessment/history", headers=headers)
    assert r_hist.status_code == 200, r_hist.text
    assert len(r_hist.json()) == 1

    pg_db.expire_all()
    for sid, added_correct in re_skill_counts.items():
        a0, b0, n0 = pre_re_states.get(sid, (2.0, 2.0, 0))
        st_post = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == sid).first()
        assert st_post is not None
        expected_a = a0 + added_correct
        expected_k = expected_a / (expected_a + b0)
        expected_unc = math.sqrt((expected_a * b0) / (((expected_a + b0) ** 2) * (expected_a + b0 + 1.0)))
        assert float(st_post.alpha) == pytest.approx(expected_a, abs=1e-4)
        assert float(st_post.beta) == pytest.approx(b0, abs=1e-4)
        assert st_post.observed_response_count == n0 + added_correct
        assert float(st_post.knowledge_estimate) == pytest.approx(expected_k, abs=1e-3)
        assert float(st_post.uncertainty) == pytest.approx(expected_unc, abs=1e-3)

    return {"plan_id": plan_id, "reassessment_id": re_id}


def _stage_timed_practice(
    pg_client,
    pg_db: Session,
    user_id: int,
    headers: Dict[str, str],
) -> None:
    """
    Step 14: Complete timed practice across the remaining 6 ML Engineer skills with >= 3 MCQs
    (Python, Data Preprocessing, Model Evaluation, Arrays, SQL, Dynamic Programming)
    so 8/9 required skills reach n >= 3 and uncertainty <= 0.20 (88.9% coverage).
    """
    target_skill_names = [
        "Statistics and Probability",
        "Python",
        "Data Preprocessing",
        "Model Evaluation",
        "Arrays",
        "SQL",
        "Dynamic Programming",
    ]
    for sname in target_skill_names:
        skill = pg_db.query(Skill).filter(Skill.name == sname).first()
        assert skill is not None

        r_start = pg_client.post(
            "/api/timed-practice/start",
            headers=headers,
            json={"skill_ids": [skill.id], "total_questions": 3, "duration_minutes": 15},
        )
        assert r_start.status_code == 201, r_start.text
        sess_data = r_start.json()
        tp_id = sess_data["id"]

        for q_item in sess_data["questions"]:
            q_row = pg_db.query(Question).filter(Question.id == q_item["id"]).first()
            r_ans = pg_client.post(
                f"/api/timed-practice/{tp_id}/responses",
                headers=headers,
                json={
                    "question_id": q_item["id"],
                    "answer_text": q_row.correct_answer,
                    "time_spent_seconds": 8,
                    "is_answered": True,
                },
            )
            assert r_ans.status_code == 201, r_ans.text
            assert r_ans.json()["is_correct"] is True

        r_comp = pg_client.post(f"/api/timed-practice/{tp_id}/complete", headers=headers)
        assert r_comp.status_code == 200, r_comp.text
        assert r_comp.json()["accuracy_percentage"] == 100.0

        r_rep = pg_client.get(f"/api/timed-practice/{tp_id}/report", headers=headers)
        assert r_rep.status_code == 200, r_rep.text
        tp_rep = r_rep.json()
        assert tp_rep["session_id"] == tp_id
        assert tp_rep["user_id"] == user_id
        assert tp_rep["total_questions"] == 3
        assert tp_rep["questions_attempted"] == 3
        assert tp_rep["questions_skipped"] == 0
        assert tp_rep["correct_count"] == 3
        assert tp_rep["incorrect_count"] == 0
        assert tp_rep["accuracy_percentage"] == 100.0
        assert any(
            sp["skill_id"] == skill.id and sp["correct"] == 3 and sp["accuracy_percentage"] == 100.0
            for sp in tp_rep["per_skill_performance"]
        )

    r_hist = pg_client.get("/api/timed-practice/history", headers=headers)
    assert r_hist.status_code == 200, r_hist.text
    assert len(r_hist.json()) == len(target_skill_names)
    assert pg_db.query(TimedPracticeSession).filter(TimedPracticeSession.user_id == user_id).count() == len(target_skill_names)


def _stage_coding_practice(
    pg_client,
    pg_db: Session,
    user_id: int,
    headers: Dict[str, str],
) -> None:
    """
    Step 15 (Real Docker Execution):
    - List coding questions and select 'Pair Sum Indices' (primary: Arrays, secondary: Hashing).
    - Verify /api/coding/run does NOT update SkillState or create CodingSubmission.
    - Verify /api/coding/submit persists CodingSubmission, enforces idempotency,
      and updates ONLY the primary skill (Arrays).
    """
    r_list = pg_client.get("/api/coding/questions")
    assert r_list.status_code == 200, r_list.text
    pair_sum = next(q for q in r_list.json() if q["slug"] == "pair-sum-indices")
    q_id = pair_sum["id"]

    arrays_skill = pg_db.query(Skill).filter(Skill.name == "Arrays").first()
    hashing_skill = pg_db.query(Skill).filter(Skill.name == "Hashing").first()
    assert arrays_skill is not None and hashing_skill is not None

    pg_db.expire_all()
    arrays_before = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == arrays_skill.id).first()
    arrays_alpha_before = float(arrays_before.alpha) if arrays_before else 2.0
    arrays_beta_before = float(arrays_before.beta) if arrays_before else 2.0
    arrays_obs_before = arrays_before.observed_response_count if arrays_before else 0
    hashing_before = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == hashing_skill.id).first()
    hashing_alpha_before = float(hashing_before.alpha) if hashing_before else 2.0
    hashing_beta_before = float(hashing_before.beta) if hashing_before else 2.0
    hashing_obs_before = hashing_before.observed_response_count if hashing_before else 0

    # Sample /run -> ACCEPTED, no submission persisted, no SkillState update
    r_run = pg_client.post(
        "/api/coding/run",
        headers=headers,
        json={"question_id": q_id, "language": "python", "source_code": PAIR_SUM_PYTHON_SOLUTION},
    )
    assert r_run.status_code == 200, r_run.text
    assert r_run.json()["status"] == STATUS_ACCEPTED
    assert pg_db.query(CodingSubmission).filter(CodingSubmission.user_id == user_id).count() == 0

    pg_db.expire_all()
    arrays_after_run = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == arrays_skill.id).first()
    assert float(arrays_after_run.alpha) == arrays_alpha_before
    assert float(arrays_after_run.beta) == arrays_beta_before
    assert arrays_after_run.observed_response_count == arrays_obs_before

    # Full /submit -> ACCEPTED, persisted, updates ONLY Arrays (primary skill)
    idem_key = f"e2e-{uuid.uuid4().hex[:16]}"
    r_sub = pg_client.post(
        "/api/coding/submit",
        headers=headers,
        json={
            "question_id": q_id,
            "language": "python",
            "source_code": PAIR_SUM_PYTHON_SOLUTION,
            "idempotency_key": idem_key,
        },
    )
    assert r_sub.status_code == 201, r_sub.text
    sub_data = r_sub.json()
    sub_id = sub_data["id"]
    assert sub_data["status"] == STATUS_ACCEPTED
    assert sub_data["skill_twin_eligible"] is True
    assert sub_data["skill_twin_processed"] is True

    # Replay same idempotency_key -> returns same submission without double Skill Twin update
    r_replay = pg_client.post(
        "/api/coding/submit",
        headers=headers,
        json={
            "question_id": q_id,
            "language": "python",
            "source_code": PAIR_SUM_PYTHON_SOLUTION,
            "idempotency_key": idem_key,
        },
    )
    assert r_replay.status_code == 201, r_replay.text
    assert r_replay.json()["id"] == sub_id
    assert pg_db.query(CodingSubmission).filter(CodingSubmission.user_id == user_id).count() == 1

    pg_db.expire_all()
    arrays_after_sub = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == arrays_skill.id).first()
    assert float(arrays_after_sub.alpha) == pytest.approx(arrays_alpha_before + 1.0, abs=1e-4)
    assert float(arrays_after_sub.beta) == pytest.approx(arrays_beta_before, abs=1e-4)
    assert arrays_after_sub.observed_response_count == arrays_obs_before + 1

    hashing_after_sub = pg_db.query(SkillState).filter(SkillState.user_id == user_id, SkillState.skill_id == hashing_skill.id).first()
    hashing_alpha_after = float(hashing_after_sub.alpha) if hashing_after_sub else 2.0
    hashing_beta_after = float(hashing_after_sub.beta) if hashing_after_sub else 2.0
    hashing_obs_after = hashing_after_sub.observed_response_count if hashing_after_sub else 0
    assert hashing_alpha_after == pytest.approx(hashing_alpha_before, abs=1e-4)
    assert hashing_beta_after == pytest.approx(hashing_beta_before, abs=1e-4)
    assert hashing_obs_after == hashing_obs_before

    # Verify history & detail endpoints
    r_hist = pg_client.get("/api/coding/submissions/history", headers=headers)
    assert r_hist.status_code == 200, r_hist.text
    assert len(r_hist.json()) == 1
    assert r_hist.json()[0]["id"] == sub_id

    r_det = pg_client.get(f"/api/coding/submissions/{sub_id}", headers=headers)
    assert r_det.status_code == 200, r_det.text
    assert r_det.json()["status"] == STATUS_ACCEPTED


def _stage_mock_interview(
    pg_client,
    pg_db: Session,
    user_id: int,
    role_id: int,
    headers: Dict[str, str],
) -> None:
    """Step 16: Start, answer, complete mock interview, and verify SkillState is NOT mutated."""
    pg_db.expire_all()
    obs_before = {
        st.skill_id: st.observed_response_count
        for st in pg_db.query(SkillState).filter(SkillState.user_id == user_id).all()
    }

    r_start = pg_client.post(
        "/api/mock-interviews/start",
        headers=headers,
        json={
            "role_id": role_id,
            "interview_type": "mixed_technical",
            "difficulty": "mixed",
            "total_questions": 3,
            "duration_minutes": 20,
        },
    )
    assert r_start.status_code == 201, r_start.text
    iv_data = r_start.json()
    iv_id = iv_data["id"]
    assert len(iv_data["questions"]) == 3

    for iq in iv_data["questions"]:
        q_row = pg_db.query(Question).filter(Question.id == iq["question_id"]).first()
        assert q_row is not None
        answer_text = f"{q_row.correct_answer or ''} {q_row.explanation or ''}".strip()
        r_ans = pg_client.post(
            f"/api/mock-interviews/{iv_id}/answers",
            headers=headers,
            json={"interview_question_id": iq["interview_question_id"], "answer_text": answer_text, "is_answered": True},
        )
        assert r_ans.status_code == 201, r_ans.text
        ans_data = r_ans.json()
        assert ans_data["skill_twin_eligible"] is False
        assert ans_data["skill_twin_processed"] is False

    r_comp = pg_client.post(f"/api/mock-interviews/{iv_id}/complete", headers=headers)
    assert r_comp.status_code == 200, r_comp.text
    report = r_comp.json()
    assert report["status"] == "COMPLETED"
    assert report["overall_score"] is not None

    r_rep = pg_client.get(f"/api/mock-interviews/{iv_id}/report", headers=headers)
    assert r_rep.status_code == 200, r_rep.text
    assert r_rep.json()["answered_count"] == 3

    pg_db.expire_all()
    obs_after = {
        st.skill_id: st.observed_response_count
        for st in pg_db.query(SkillState).filter(SkillState.user_id == user_id).all()
    }
    assert obs_after == obs_before
    assert pg_db.query(InterviewSession).filter(InterviewSession.user_id == user_id, InterviewSession.status == "COMPLETED").count() == 1
    assert pg_db.query(InterviewAnswer).filter(InterviewAnswer.interview_id == iv_id).count() == 3


def _stage_readiness(
    pg_client,
    user_id: int,
    role_id: int,
    headers: Dict[str, str],
    expect_coding: bool,
) -> None:
    """Step 17: Verify readiness prediction, coverage (88.9% = 8/9), and supporting signals."""
    r_ready = pg_client.get(f"/api/readiness/{user_id}/{role_id}", headers=headers)
    assert r_ready.status_code == 200, r_ready.text
    data = r_ready.json()

    assert data["user_id"] == user_id
    assert data["role_id"] == role_id
    assert data["role_name"] == "ML Engineer"
    assert data["total_required_skills"] == 9
    assert data["evidence_coverage_pct"] == pytest.approx(88.9, abs=0.1)
    assert data["assessed_skill_readiness"] is not None
    assert data["confidence_level"] in ("HIGH", "MODERATE")
    assert data["readiness_status"] in ("PARTIAL_EVIDENCE", "DEVELOPING")

    assert data["mock_interview_signal"]["completed_interviews"] == 1
    assert data["mock_interview_signal"]["average_score_percentage"] is not None
    assert data["reassessment_signal"]["total_attempts"] == 1

    breakdown_by_name = {item["skill_name"]: item for item in data["skill_breakdown"]}
    assert breakdown_by_name["Deep Learning"]["observed_responses"] <= 2
    if expect_coding:
        assert breakdown_by_name["Arrays"]["coding_attempts"] == 1
        assert breakdown_by_name["Arrays"]["coding_accepted"] == 1
    else:
        assert breakdown_by_name["Arrays"]["coding_attempts"] == 0
        assert breakdown_by_name["Arrays"]["coding_accepted"] == 0


def _cleanup_uploaded_files(paths: List[str]) -> None:
    for path in paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# E2E Tests
# ---------------------------------------------------------------------------

def test_e2e_student_journey_core(pg_client, pg_db):
    """
    Core database-backed E2E student journey (Steps 1-14, 16-17) against skilltwin_test,
    without live Docker coding execution.
    """
    uploaded_files: List[str] = []
    try:
        _seed_reference_data(pg_db)
        ctx = _stage_onboarding_and_resume(pg_client, pg_db, uploaded_files)
        user_id, headers, role_id = ctx["user_id"], ctx["headers"], ctx["role_id"]

        rca_skills = _stage_diagnostic_and_targeted_evidence(pg_client, pg_db, user_id, headers)
        _stage_graph_rca_remediation_reassessment(
            pg_client,
            pg_db,
            user_id,
            headers,
            stats_skill_id=rca_skills["stats_skill_id"],
            ml_skill_id=rca_skills["ml_skill_id"],
        )
        _stage_timed_practice(pg_client, pg_db, user_id, headers)

        # Public coding catalog check (no Docker execution)
        r_coding_q = pg_client.get("/api/coding/questions")
        assert r_coding_q.status_code == 200, r_coding_q.text
        assert len(r_coding_q.json()) >= 1

        _stage_mock_interview(pg_client, pg_db, user_id, role_id, headers)
        _stage_readiness(pg_client, user_id, role_id, headers, expect_coding=False)
    finally:
        _cleanup_uploaded_files(uploaded_files)


@pytest.mark.skipif(
    not _docker_ready("python"),
    reason="Docker Python sandbox image (python:3.12-alpine) not available",
)
def test_e2e_complete_student_journey(pg_client, pg_db):
    """
    Full 17-stage E2E student journey using the SAME student, user ID, PostgreSQL database,
    and persisted records throughout, including real Docker coding execution (Step 15).
    """
    uploaded_files: List[str] = []
    try:
        _seed_reference_data(pg_db)
        ctx = _stage_onboarding_and_resume(pg_client, pg_db, uploaded_files)
        user_id, headers, role_id = ctx["user_id"], ctx["headers"], ctx["role_id"]

        rca_skills = _stage_diagnostic_and_targeted_evidence(pg_client, pg_db, user_id, headers)
        _stage_graph_rca_remediation_reassessment(
            pg_client,
            pg_db,
            user_id,
            headers,
            stats_skill_id=rca_skills["stats_skill_id"],
            ml_skill_id=rca_skills["ml_skill_id"],
        )
        _stage_timed_practice(pg_client, pg_db, user_id, headers)
        _stage_coding_practice(pg_client, pg_db, user_id, headers)
        _stage_mock_interview(pg_client, pg_db, user_id, role_id, headers)
        _stage_readiness(pg_client, user_id, role_id, headers, expect_coding=True)
    finally:
        _cleanup_uploaded_files(uploaded_files)
