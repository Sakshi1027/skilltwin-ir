"""
app/services/mock_interview_service.py  —  Phase 14

Mock Interview Service:
  1. Server-validated interview configuration & question selection (no duplicates, no fake IDs).
  2. Server-enforced UTC deadlines & automatic expiration finalization.
  3. Idempotent, immutable answer submission + deterministic rubric evaluation.
  4. Conservative Skill Twin integration (EVALUATED only, primary skill attribution).
  5. Detailed performance report & history with strict ownership enforcement.
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select

from app.models.user import User
from app.models.role import Role
from app.models.role_skill import RoleSkill
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.mock_interview import (
    InterviewSession,
    InterviewQuestion,
    InterviewAnswer,
    INTERVIEW_STATUS_IN_PROGRESS,
    INTERVIEW_STATUS_COMPLETED,
    INTERVIEW_STATUS_EXPIRED,
    VALID_INTERVIEW_TYPES,
    VALID_INTERVIEW_DIFFICULTIES,
    EVAL_STATUS_EVALUATED,
    EVAL_STATUS_PARTIALLY_ASSESSABLE,
    EVAL_STATUS_INSUFFICIENT_EVIDENCE,
    EVAL_STATUS_UNANSWERED,
    EVAL_STATUS_FAILED,
)
from app.schemas.mock_interview import (
    InterviewQuestionPublic,
    MockInterviewReport,
    ReportQuestionEvaluation,
)
from app.services.interview_evaluator import evaluate_interview_answer
from app.services import skill_twin_service


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_question_skills_ordered(db: Session, question_id: int) -> List[Skill]:
    rows = (
        db.query(QuestionSkill, Skill)
        .join(Skill, QuestionSkill.skill_id == Skill.id)
        .filter(QuestionSkill.question_id == question_id)
        .order_by(QuestionSkill.weight.desc(), QuestionSkill.id.asc())
        .all()
    )
    return [s for _, s in rows]


# ---------------------------------------------------------------------------
# Question Selection
# ---------------------------------------------------------------------------

def _resolve_target_skill_ids(
    db: Session,
    role_id: int,
    interview_type: str,
) -> Optional[List[int]]:
    """
    Use RoleSkill mappings if present for role_id; otherwise filter by
    Skill.category matching interview_type.
    """
    role_skills = db.query(RoleSkill).filter(RoleSkill.role_id == role_id).all()
    if role_skills and interview_type == "mixed_technical":
        return [rs.skill_id for rs in role_skills]

    if interview_type == "dsa":
        skills = db.query(Skill).filter(Skill.category.ilike("%DSA%")).all()
        return [s.id for s in skills] if skills else None
    elif interview_type == "cs_fundamentals":
        skills = (
            db.query(Skill)
            .filter(
                Skill.category.in_(["Operating Systems", "Databases", "Computer Networks", "OOP"])
            )
            .all()
        )
        return [s.id for s in skills] if skills else None
    elif interview_type == "technical":
        skills = (
            db.query(Skill)
            .filter(
                Skill.category.in_(["Programming", "Web Development", "Databases", "DSA"])
            )
            .all()
        )
        return [s.id for s in skills] if skills else None
    else:
        # mixed_technical
        return None


def _select_interview_questions(
    db: Session,
    user_id: int,
    role_id: int,
    interview_type: str,
    difficulty: str,
    total_questions: int,
) -> List[Question]:
    target_skill_ids = _resolve_target_skill_ids(db, role_id, interview_type)

    # Build a subquery of eligible question IDs (avoids DISTINCT over JSON columns).
    id_subq = select(QuestionSkill.question_id).where(
        QuestionSkill.skill_id.in_(target_skill_ids)
    ) if target_skill_ids else None

    q_filter = [Question.question_type.in_(["mcq", "short_answer"])]
    if id_subq is not None:
        q_filter.append(Question.id.in_(id_subq))
    if difficulty != "mixed":
        q_filter.append(Question.difficulty == difficulty)

    candidates = db.query(Question).filter(*q_filter).all()

    if len(candidates) < total_questions:
        raise ValueError(
            f"Insufficient questions available for interview_type='{interview_type}' "
            f"and difficulty='{difficulty}': found {len(candidates)}, requested {total_questions}."
        )

    # Load Skill Twin states to prioritize weak or under-observed skills
    states = db.query(SkillState).filter(SkillState.user_id == user_id).all()
    state_map = {st.skill_id: st for st in states}

    q_skill_map: Dict[int, List[int]] = {}
    for q in candidates:
        q_skills = db.query(QuestionSkill).filter(QuestionSkill.question_id == q.id).all()
        q_skill_map[q.id] = [qs.skill_id for qs in q_skills]

    def _priority_key(q: Question) -> Tuple[int, int, int]:
        # Prefer descriptive short_answer questions first, then weak/under-observed skills
        type_rank = 0 if q.question_type == "short_answer" else 1
        sids = q_skill_map.get(q.id, [])
        if not sids:
            return (type_rank, 1, q.id)
        for sid in sids:
            st = state_map.get(sid)
            if st is None or st.observed_response_count < 3 or float(st.knowledge_estimate) < 0.6:
                return (type_rank, 0, q.id)
        return (type_rank, 1, q.id)

    if difficulty != "mixed":
        ordered = sorted(candidates, key=_priority_key)
        return ordered[:total_questions]

    # Mixed difficulty: balance across easy, medium, hard
    by_diff: Dict[str, List[Question]] = {"easy": [], "medium": [], "hard": []}
    other: List[Question] = []
    for q in sorted(candidates, key=_priority_key):
        if q.difficulty in by_diff:
            by_diff[q.difficulty].append(q)
        else:
            other.append(q)

    selected: List[Question] = []
    seen_ids: set[int] = set()
    # Round-robin across easy, medium, hard
    buckets = [by_diff["easy"], by_diff["medium"], by_diff["hard"], other]
    while len(selected) < total_questions:
        progressed = False
        for b in buckets:
            while b and b[0].id in seen_ids:
                b.pop(0)
            if b and len(selected) < total_questions:
                q_pick = b.pop(0)
                selected.append(q_pick)
                seen_ids.add(q_pick.id)
                progressed = True
        if not progressed:
            break

    if len(selected) < total_questions:
        raise ValueError(
            f"Insufficient unique questions available: found {len(selected)}, requested {total_questions}."
        )
    return selected


# ---------------------------------------------------------------------------
# Expiration & Lifecycle
# ---------------------------------------------------------------------------

def check_and_apply_expiration(
    db: Session,
    interview: InterviewSession,
) -> InterviewSession:
    if interview.status != INTERVIEW_STATUS_IN_PROGRESS:
        return interview

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(interview.expires_at)

    if expires_at is not None and now >= expires_at:
        interview.status = INTERVIEW_STATUS_EXPIRED
        interview.completed_at = expires_at
        _build_and_store_report(db, interview)
        db.commit()
        db.refresh(interview)

    return interview


def start_mock_interview(
    db: Session,
    user_id: int,
    role_id: int,
    interview_type: str,
    difficulty: str,
    total_questions: int = 5,
    duration_minutes: int = 30,
) -> InterviewSession:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User {user_id} not found.")

    role = db.query(Role).filter(Role.id == role_id).first()
    if role is None:
        raise ValueError(f"Role {role_id} not found.")

    itype = interview_type.lower().strip()
    if itype not in VALID_INTERVIEW_TYPES:
        raise ValueError(
            f"Invalid interview_type '{interview_type}'. Allowed: {', '.join(sorted(VALID_INTERVIEW_TYPES))}"
        )

    diff = difficulty.lower().strip()
    if diff not in VALID_INTERVIEW_DIFFICULTIES:
        raise ValueError(
            f"Invalid difficulty '{difficulty}'. Allowed: {', '.join(sorted(VALID_INTERVIEW_DIFFICULTIES))}"
        )

    if total_questions < 3 or total_questions > 25:
        raise ValueError("total_questions must be between 3 and 25.")

    if duration_minutes < 5 or duration_minutes > 120:
        raise ValueError("duration_minutes must be between 5 and 120.")

    selected_questions = _select_interview_questions(
        db=db,
        user_id=user_id,
        role_id=role.id,
        interview_type=itype,
        difficulty=diff,
        total_questions=total_questions,
    )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=duration_minutes)

    diff_counts: Dict[str, int] = {}
    for q in selected_questions:
        diff_counts[q.difficulty] = diff_counts.get(q.difficulty, 0) + 1

    interview = InterviewSession(
        user_id=user_id,
        role_id=role.id,
        interview_type=itype,
        difficulty=diff,
        total_questions=len(selected_questions),
        duration_minutes=duration_minutes,
        started_at=now,
        expires_at=expires_at,
        status=INTERVIEW_STATUS_IN_PROGRESS,
        config_metadata={
            "role_name": role.name,
            "difficulty_distribution": diff_counts,
        },
    )
    db.add(interview)
    db.flush()

    for seq, q in enumerate(selected_questions, start=1):
        db.add(
            InterviewQuestion(
                interview_id=interview.id,
                question_id=q.id,
                sequence_number=seq,
            )
        )

    db.commit()
    db.refresh(interview)
    return interview


def get_mock_interview_session(
    db: Session,
    interview_id: int,
    user_id: int,
) -> Tuple[InterviewSession, List[InterviewQuestionPublic], int]:
    interview = db.query(InterviewSession).filter(InterviewSession.id == interview_id).first()
    if interview is None:
        raise ValueError(f"Mock interview {interview_id} not found.")
    if interview.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own mock interview {interview_id}.")

    interview = check_and_apply_expiration(db, interview)

    iq_rows = (
        db.query(InterviewQuestion, Question)
        .join(Question, InterviewQuestion.question_id == Question.id)
        .filter(InterviewQuestion.interview_id == interview.id)
        .order_by(InterviewQuestion.sequence_number.asc())
        .all()
    )
    answers_by_iq = {
        ans.interview_question_id: ans
        for ans in db.query(InterviewAnswer).filter(InterviewAnswer.interview_id == interview.id).all()
    }

    public_questions: List[InterviewQuestionPublic] = []
    for iq, q in iq_rows:
        skills = _get_question_skills_ordered(db, q.id)
        ans = answers_by_iq.get(iq.id)
        # Never reveal reference explanation or score unless answer was already submitted
        public_questions.append(
            InterviewQuestionPublic(
                interview_question_id=iq.id,
                question_id=q.id,
                sequence_number=iq.sequence_number,
                question_text=q.question_text,
                question_type=q.question_type,
                difficulty=q.difficulty,
                skill_names=[s.name for s in skills],
                is_submitted=ans is not None,
                submitted_answer_text=ans.answer_text if ans else None,
                evaluation_status=ans.evaluation_status if ans else None,
                score=ans.score if ans else None,
                max_score=ans.max_score if ans else None,
                feedback=ans.feedback if ans else None,
            )
        )

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(interview.expires_at)
    if interview.status == INTERVIEW_STATUS_IN_PROGRESS and expires_at is not None:
        remaining_seconds = max(0, int((expires_at - now).total_seconds()))
    else:
        remaining_seconds = 0

    return interview, public_questions, remaining_seconds


# ---------------------------------------------------------------------------
# Skill Twin Integration (Conservative & Idempotent)
# ---------------------------------------------------------------------------

def apply_interview_answer_to_skill_twin(
    db: Session,
    user_id: int,
    question_id: int,
    answer: InterviewAnswer,
) -> None:
    """
    Skill Twin evidence policy for Mock Interviews:
      - Deterministic lexical evaluation does not establish semantic understanding
        reliably enough to produce Bayesian Bernoulli mastery observations.
      - Mock Interview answers NEVER increment SkillState.alpha or SkillState.beta,
        regardless of score, confidence, contradiction flags, or evaluation status.
      - skill_twin_eligible is always False and skill_twin_processed remains False
        (not represented as a processed Bayesian observation).
      - Interview scores, rubric dimensions, feedback, and skill-level interview
        analytics are preserved independently.
    """
    answer.skill_twin_eligible = False
    answer.skill_twin_processed = False
    meta = dict(answer.evaluation_metadata or {})
    meta["skill_twin_policy"] = "independent_analytics_only_no_bayesian_update"
    answer.evaluation_metadata = meta


# ---------------------------------------------------------------------------
# Submit Answer (Idempotent, Immutable After Submission)
# ---------------------------------------------------------------------------

def submit_interview_answer(
    db: Session,
    interview_id: int,
    user_id: int,
    interview_question_id: int,
    answer_text: Optional[str] = None,
    is_answered: Optional[bool] = None,
    evaluator_fn=evaluate_interview_answer,
) -> InterviewAnswer:
    interview = db.query(InterviewSession).filter(InterviewSession.id == interview_id).first()
    if interview is None:
        raise ValueError(f"Mock interview {interview_id} not found.")
    if interview.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own mock interview {interview_id}.")

    interview = check_and_apply_expiration(db, interview)
    if interview.status != INTERVIEW_STATUS_IN_PROGRESS:
        raise ValueError(f"Cannot submit answer: interview is {interview.status}.")

    iq = (
        db.query(InterviewQuestion)
        .filter(
            InterviewQuestion.id == interview_question_id,
            InterviewQuestion.interview_id == interview.id,
        )
        .first()
    )
    if iq is None:
        raise ValueError(f"Interview question {interview_question_id} does not belong to interview {interview_id}.")

    existing = (
        db.query(InterviewAnswer)
        .filter(InterviewAnswer.interview_question_id == iq.id)
        .first()
    )
    if existing is not None:
        raise ValueError("Answer already submitted for this question; modification after submission is not allowed.")

    question = db.query(Question).filter(Question.id == iq.question_id).first()
    if question is None:
        raise ValueError(f"Underlying question {iq.question_id} not found.")

    if is_answered is None:
        is_answered_flag = bool(answer_text is not None and answer_text.strip() != "")
    else:
        is_answered_flag = bool(is_answered)

    skills = _get_question_skills_ordered(db, question.id)
    skill_names = [s.name for s in skills]

    try:
        outcome = evaluator_fn(
            question=question,
            answer_text=answer_text,
            is_answered=is_answered_flag,
            skill_names=skill_names,
        )
        eval_status = outcome.evaluation_status
        score = outcome.score
        max_score = outcome.max_score
        feedback = outcome.feedback
        eval_meta = outcome.evaluation_metadata
    except Exception as exc:
        # Evaluation infrastructure failure must NOT penalize the student
        eval_status = EVAL_STATUS_FAILED
        score = None
        max_score = 10.0
        feedback = {
            "improvement_suggestions": ["Automated evaluation encountered an internal error; your answer is saved."],
            "confidence": "none",
        }
        eval_meta = {
            "evidence_sufficiency": "evaluation_failed",
            "error": type(exc).__name__,
        }

    ans = InterviewAnswer(
        interview_id=interview.id,
        interview_question_id=iq.id,
        answer_text=answer_text,
        is_answered=is_answered_flag,
        evaluation_status=eval_status,
        score=score,
        max_score=max_score,
        feedback=feedback,
        evaluation_metadata=eval_meta,
        skill_twin_processed=False,
        skill_twin_eligible=False,
    )
    try:
        db.add(ans)
        db.flush()
        apply_interview_answer_to_skill_twin(db, user_id, question.id, ans)
        db.commit()
        db.refresh(ans)
        return ans
    except IntegrityError:
        db.rollback()
        raise ValueError("Answer already submitted for this question; modification after submission is not allowed.")


# ---------------------------------------------------------------------------
# Complete & Report Generation
# ---------------------------------------------------------------------------

def _build_and_store_report(db: Session, interview: InterviewSession) -> Dict[str, Any]:
    iq_rows = (
        db.query(InterviewQuestion, Question)
        .join(Question, InterviewQuestion.question_id == Question.id)
        .filter(InterviewQuestion.interview_id == interview.id)
        .order_by(InterviewQuestion.sequence_number.asc())
        .all()
    )
    answers_by_iq = {
        ans.interview_question_id: ans
        for ans in db.query(InterviewAnswer).filter(InterviewAnswer.interview_id == interview.id).all()
    }

    answered_count = 0
    unanswered_count = 0
    assessable_scores: List[float] = []
    assessable_max: List[float] = []
    insufficient_count = 0

    strengths_agg: List[str] = []
    weak_areas_agg: List[str] = []
    skill_obs_map: Dict[str, Dict[str, Any]] = {}
    per_question_list: List[Dict[str, Any]] = []

    for iq, q in iq_rows:
        skills = _get_question_skills_ordered(db, q.id)
        skill_names = [s.name for s in skills]
        ans = answers_by_iq.get(iq.id)

        if ans is None or ans.evaluation_status == EVAL_STATUS_UNANSWERED or not ans.is_answered:
            unanswered_count += 1
            eval_status = EVAL_STATUS_UNANSWERED
            q_score = None
            q_max = 10.0
            q_feedback = {
                "improvement_suggestions": ["Question was left unanswered."],
                "reference_explanation": q.explanation or q.correct_answer,
            }
            ans_text = ans.answer_text if ans else None
            is_ans_flag = False
        else:
            answered_count += 1
            eval_status = ans.evaluation_status
            q_score = ans.score
            q_max = ans.max_score
            q_feedback = ans.feedback or {}
            ans_text = ans.answer_text
            is_ans_flag = True

            if eval_status in (EVAL_STATUS_EVALUATED, EVAL_STATUS_PARTIALLY_ASSESSABLE) and q_score is not None:
                assessable_scores.append(q_score)
                assessable_max.append(q_max)
                if q_score >= 7.0:
                    for sn in skill_names[:1]:
                        if sn not in strengths_agg:
                            strengths_agg.append(sn)
                elif q_score < 6.0:
                    for sn in skill_names[:1]:
                        if sn not in weak_areas_agg:
                            weak_areas_agg.append(sn)
            else:
                insufficient_count += 1

        for sn in skill_names[:1]:
            if sn not in skill_obs_map:
                skill_obs_map[sn] = {"skill_name": sn, "questions": 0, "assessable": 0, "scores": []}
            skill_obs_map[sn]["questions"] += 1
            if q_score is not None and eval_status in (EVAL_STATUS_EVALUATED, EVAL_STATUS_PARTIALLY_ASSESSABLE):
                skill_obs_map[sn]["assessable"] += 1
                skill_obs_map[sn]["scores"].append(q_score)

        per_question_list.append({
            "sequence_number": iq.sequence_number,
            "interview_question_id": iq.id,
            "question_id": q.id,
            "question_text": q.question_text,
            "difficulty": q.difficulty,
            "skill_names": skill_names,
            "answer_text": ans_text,
            "is_answered": is_ans_flag,
            "evaluation_status": eval_status,
            "score": q_score,
            "max_score": q_max,
            "feedback": q_feedback,
        })

    assessable_count = len(assessable_scores)
    if assessable_count > 0 and (answered_count == 0 or assessable_count >= max(1, answered_count // 2)):
        overall_score = round(sum(assessable_scores), 2)
        max_possible = round(sum(assessable_max), 2)
        score_pct = round((overall_score / max_possible) * 100.0, 1) if max_possible > 0 else 0.0
        justification = (
            f"Overall score computed across {assessable_count} assessable answer(s). "
            f"{unanswered_count} unanswered and {insufficient_count} insufficient-evidence item(s) excluded from penalty."
        )
    else:
        overall_score = None
        max_possible = None
        score_pct = None
        justification = (
            "Insufficient assessable answers to compute a reliable overall interview score."
        )

    interview.overall_score = overall_score
    interview.max_possible_score = max_possible

    skill_observations = []
    for sn, sdata in skill_obs_map.items():
        avg_s = round(sum(sdata["scores"]) / len(sdata["scores"]), 2) if sdata["scores"] else None
        skill_observations.append({
            "skill_name": sn,
            "questions_count": sdata["questions"],
            "assessable_count": sdata["assessable"],
            "average_score": avg_s,
        })

    next_steps: List[str] = []
    if weak_areas_agg:
        next_steps.append(f"Review foundational concepts and practice questions for: {', '.join(weak_areas_agg)}.")
    if unanswered_count > 0:
        next_steps.append(f"Practice pacing to address all {unanswered_count} unanswered question(s) within the time limit.")
    if not next_steps:
        next_steps.append("Continue practicing higher-difficulty problems and timed coding challenges.")

    started = _as_utc(interview.started_at)
    completed = _as_utc(interview.completed_at) or datetime.now(timezone.utc)
    actual_secs = max(0, min(int((completed - started).total_seconds()), interview.duration_minutes * 60)) if started else 0

    summary = {
        "actual_duration_seconds": actual_secs,
        "answered_count": answered_count,
        "unanswered_count": unanswered_count,
        "assessable_count": assessable_count,
        "insufficient_evidence_count": insufficient_count,
        "overall_score": overall_score,
        "max_possible_score": max_possible,
        "score_percentage": score_pct,
        "score_justification": justification,
        "strengths": [f"Strong performance in {s}" for s in strengths_agg],
        "weak_areas": [f"Needs improvement in {w}" for w in weak_areas_agg],
        "suggested_next_steps": next_steps,
        "skill_observations": skill_observations,
        "per_question_evaluations": per_question_list,
    }
    interview.report_summary = summary
    return summary


def complete_mock_interview(
    db: Session,
    interview_id: int,
    user_id: int,
) -> InterviewSession:
    interview = db.query(InterviewSession).filter(InterviewSession.id == interview_id).first()
    if interview is None:
        raise ValueError(f"Mock interview {interview_id} not found.")
    if interview.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own mock interview {interview_id}.")

    interview = check_and_apply_expiration(db, interview)
    if interview.status in (INTERVIEW_STATUS_COMPLETED, INTERVIEW_STATUS_EXPIRED):
        return interview

    now = datetime.now(timezone.utc)
    interview.status = INTERVIEW_STATUS_COMPLETED
    interview.completed_at = now
    _build_and_store_report(db, interview)
    db.commit()
    db.refresh(interview)
    return interview


def get_mock_interview_report(
    db: Session,
    interview_id: int,
    user_id: int,
) -> MockInterviewReport:
    interview = db.query(InterviewSession).filter(InterviewSession.id == interview_id).first()
    if interview is None:
        raise ValueError(f"Mock interview {interview_id} not found.")
    if interview.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own mock interview {interview_id}.")

    interview = check_and_apply_expiration(db, interview)

    # Read-only report retrieval never updates Skill Twin; rebuild snapshot only if missing
    if not interview.report_summary:
        _build_and_store_report(db, interview)
        db.commit()
        db.refresh(interview)

    data = interview.report_summary or {}
    role_name = (interview.config_metadata or {}).get("role_name")

    return MockInterviewReport(
        interview_id=interview.id,
        user_id=interview.user_id,
        role_id=interview.role_id,
        role_name=role_name,
        interview_type=interview.interview_type,
        difficulty=interview.difficulty,
        status=interview.status,
        duration_minutes=interview.duration_minutes,
        actual_duration_seconds=data.get("actual_duration_seconds", 0),
        total_questions=interview.total_questions,
        answered_count=data.get("answered_count", 0),
        unanswered_count=data.get("unanswered_count", interview.total_questions),
        assessable_count=data.get("assessable_count", 0),
        insufficient_evidence_count=data.get("insufficient_evidence_count", 0),
        overall_score=data.get("overall_score"),
        max_possible_score=data.get("max_possible_score"),
        score_percentage=data.get("score_percentage"),
        score_justification=data.get("score_justification", ""),
        strengths=data.get("strengths", []),
        weak_areas=data.get("weak_areas", []),
        suggested_next_steps=data.get("suggested_next_steps", []),
        skill_observations=data.get("skill_observations", []),
        per_question_evaluations=[
            ReportQuestionEvaluation(**item)
            for item in data.get("per_question_evaluations", [])
        ],
        started_at=interview.started_at,
        completed_at=interview.completed_at,
    )


def list_mock_interviews(db: Session, user_id: int) -> List[InterviewSession]:
    sessions = (
        db.query(InterviewSession)
        .filter(InterviewSession.user_id == user_id)
        .order_by(InterviewSession.started_at.desc(), InterviewSession.id.desc())
        .all()
    )
    for s in sessions:
        check_and_apply_expiration(db, s)
    return sessions
