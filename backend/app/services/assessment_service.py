"""
app/services/assessment_service.py

Assessment session and response service for SkillTwin-IR Phase 5.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.assessment import AssessmentSession
from app.models.response import Response as AssessmentResponse
from app.schemas.assessment import AssessmentSessionCreate, DiagnosticResultSummary
from app.schemas.response import ResponseCreate
from app.models.student_role import StudentRole
from app.models.role_skill import RoleSkill
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.skill import Skill
import random


# ---------------------------------------------------------------------------
# Assessment Session
# ---------------------------------------------------------------------------

def get_assessment(db: Session, assessment_id: int) -> Optional[AssessmentSession]:
    return db.query(AssessmentSession).filter(AssessmentSession.id == assessment_id).first()


def get_user_assessments(db: Session, user_id: int) -> List[AssessmentSession]:
    return (
        db.query(AssessmentSession)
        .filter(AssessmentSession.user_id == user_id)
        .order_by(AssessmentSession.started_at.desc())
        .all()
    )


def create_assessment(db: Session, assessment: AssessmentSessionCreate) -> AssessmentSession:
    data = assessment.model_dump()
    explicit_ids = data.get("question_ids")
    if explicit_ids is not None:
        deduped = list(dict.fromkeys(explicit_ids))
        if deduped:
            found_count = db.query(Question.id).filter(Question.id.in_(deduped)).count()
            if found_count != len(deduped):
                raise ValueError("One or more question_ids do not exist")
        data["question_ids"] = deduped
    else:
        q_query = db.query(Question.id)
        if assessment.role_id is not None:
            role_skill_ids = [
                row[0]
                for row in db.query(RoleSkill.skill_id)
                .filter(RoleSkill.role_id == assessment.role_id)
                .all()
            ]
            if role_skill_ids:
                q_query = (
                    q_query.join(QuestionSkill, Question.id == QuestionSkill.question_id)
                    .filter(QuestionSkill.skill_id.in_(role_skill_ids))
                )
        data["question_ids"] = [
            row[0] for row in q_query.order_by(Question.id.asc()).distinct().limit(100).all()
        ]

    db_assessment = AssessmentSession(**data)
    db.add(db_assessment)
    db.commit()
    db.refresh(db_assessment)
    return db_assessment


def complete_assessment(db: Session, assessment_id: int) -> Optional[AssessmentSession]:
    """Mark a practice session as completed and stamp completed_at."""
    session = get_assessment(db, assessment_id)
    if session is None:
        return None
    session.status = "completed"
    session.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return session

# ---------------------------------------------------------------------------
# Diagnostic Assessment
# ---------------------------------------------------------------------------

def start_diagnostic_assessment(db: Session, user_id: int):
    # 1. Identify active target role
    student_role = db.query(StudentRole).filter(StudentRole.user_id == user_id, StudentRole.is_active == True).first()
    role_id = student_role.role_id if student_role else None
    
    # 2. Get role skills
    skill_ids = []
    if role_id:
        role_skills = db.query(RoleSkill).filter(RoleSkill.role_id == role_id).all()
        skill_ids = [rs.skill_id for rs in role_skills]
    
    # 3. Retrieve available questions mapped to those skills
    if not skill_ids:
        # Fallback to some random skills if no active role/skills
        skills = db.query(Skill).limit(5).all()
        skill_ids = [s.id for s in skills]

    q_query = db.query(Question).join(QuestionSkill).filter(QuestionSkill.skill_id.in_(skill_ids))
    questions = q_query.all()
    
    if not questions:
        raise ValueError("No questions available for diagnostic assessment.")
    
    # 4. Select diagnostic question set (Target: 3 easy, 5 medium, 2 hard - Total 10)
    # Deduplicate questions
    unique_questions = {q.id: q for q in questions}.values()
    
    easy_qs = [q for q in unique_questions if q.difficulty == "easy"]
    medium_qs = [q for q in unique_questions if q.difficulty == "medium"]
    hard_qs = [q for q in unique_questions if q.difficulty == "hard"]
    
    # Randomize
    random.shuffle(easy_qs)
    random.shuffle(medium_qs)
    random.shuffle(hard_qs)
    
    selected = []
    selected.extend(easy_qs[:3])
    selected.extend(medium_qs[:5])
    selected.extend(hard_qs[:2])
    
    # If short, fill with whatever is left
    remaining = [q for q in unique_questions if q not in selected]
    random.shuffle(remaining)
    while len(selected) < 10 and remaining:
        selected.append(remaining.pop(0))
        
    random.shuffle(selected)
    
    # 5. Create assessment session with persisted selected question IDs
    db_assessment = AssessmentSession(
        user_id=user_id,
        role_id=role_id,
        assessment_type="diagnostic",
        question_ids=[q.id for q in selected],
        status="in_progress",
        started_at=datetime.now(timezone.utc)
    )
    db.add(db_assessment)
    db.commit()
    db.refresh(db_assessment)
    
    return db_assessment, selected

def get_diagnostic_results(db: Session, assessment_id: int) -> DiagnosticResultSummary:
    responses = get_responses(db, assessment_id)
    total_questions = len(responses)
    correct_count = sum(1 for r in responses if r.is_correct)
    incorrect_count = total_questions - correct_count
    overall_accuracy = (correct_count / total_questions * 100.0) if total_questions > 0 else 0.0
    total_time_seconds = sum(r.response_time_seconds for r in responses)
    
    # Group by skill
    performance_by_skill = {}
    for r in responses:
        q = r.question
        # Find skills for this question
        q_skills = db.query(QuestionSkill).filter(QuestionSkill.question_id == q.id).all()
        for qs in q_skills:
            skill = qs.skill
            skill_name = skill.name
            if skill_name not in performance_by_skill:
                performance_by_skill[skill_name] = {"total": 0, "correct": 0, "accuracy": 0.0}
            performance_by_skill[skill_name]["total"] += 1
            if r.is_correct:
                performance_by_skill[skill_name]["correct"] += 1

    for s_name, data in performance_by_skill.items():
        if data["total"] > 0:
            data["accuracy"] = (data["correct"] / data["total"]) * 100.0
            
    return DiagnosticResultSummary(
        total_questions=total_questions,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        overall_accuracy=overall_accuracy,
        total_time_seconds=total_time_seconds,
        performance_by_skill=performance_by_skill
    )


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def get_responses(db: Session, assessment_id: int) -> List[AssessmentResponse]:
    return (
        db.query(AssessmentResponse)
        .filter(AssessmentResponse.assessment_session_id == assessment_id)
        .all()
    )


def create_response(
    db: Session, assessment_id: int, response: ResponseCreate
) -> AssessmentResponse:
    """
    Persist a response and immediately update the Skill Twin.

    The response and Skill Twin update share a single commit — if the
    Skill Twin update fails, the entire transaction rolls back so we
    don't get a half-written state.

    Idempotency: skill_twin_service.process_response_for_skill_twin()
    checks response.skill_twin_processed before doing any work, so
    retried calls are safe.
    """
    # Determine is_answered: a response is a genuine attempt when answer_text
    # is not None/empty.  A skipped question arrives with answer_text=None.
    # If the caller explicitly sets is_answered=False (explicit skip), honour it.
    if response.is_answered is not None:
        is_answered = response.is_answered
    else:
        is_answered = response.answer_text is not None and response.answer_text.strip() != ""

    # Exclude is_answered from model_dump so our computed value takes precedence
    response_data = response.model_dump(exclude={"is_answered"})

    db_response = AssessmentResponse(
        **response_data,
        assessment_session_id=assessment_id,
        is_answered=is_answered,
        skill_twin_processed=False,
    )
    db.add(db_response)
    db.flush()   # get the id before Skill Twin needs it

    # Update Skill Twin — transactionally consistent with the response
    from app.services.skill_twin_service import process_response_for_skill_twin
    process_response_for_skill_twin(db, db_response)

    db.commit()
    db.refresh(db_response)
    return db_response
