"""
app/services/timed_practice_service.py  —  Phase 12

Timed Practice Service.

Responsibilities:
  1. Start a timed practice session with server-enforced deadline (expires_at).
  2. Question selection from existing question bank (respects skill/difficulty filters, deduplicates).
  3. Server-side deadline check and auto-finalization on every read/write.
  4. Response submission with server-side correctness evaluation & atomic Skill Twin update.
  5. Question-level time tracking with sanity validation.
  6. Performance analytics calculation (average, median, fastest, slowest, skill/difficulty breakdown).
  7. History tracking.
"""

from typing import List, Optional, Dict, Tuple, Set, Any
from datetime import datetime, timezone, timedelta
import statistics

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.skill import Skill
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.assessment import AssessmentSession
from app.models.response import Response
from app.models.timed_practice import (
    TimedPracticeSession,
    TIMED_SESSION_IN_PROGRESS, TIMED_SESSION_COMPLETED,
    TIMED_SESSION_EXPIRED, TIMED_SESSION_ABANDONED,
)
from app.services import assessment_service, skill_twin_service
from app.schemas.question import QuestionPractice
from app.schemas.response import ResponseCreate
from app.schemas.timed_practice import (
    TimedPracticeReport, SkillAccuracyTiming,
    DifficultyAccuracyTiming, QuestionTimingItem,
)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Question Selection
# ---------------------------------------------------------------------------

def _select_timed_questions(
    db: Session,
    user_id: int,
    skill_ids: Optional[List[int]] = None,
    difficulty: Optional[str] = None,
    target_count: int = 10,
) -> List[Question]:
    """Select questions matching skill/difficulty criteria, preferring unattempted."""
    # Find previously answered question IDs
    answered_q_ids = set(
        qid for (qid,) in (
            db.query(Response.question_id)
            .join(AssessmentSession, Response.assessment_session_id == AssessmentSession.id)
            .filter(AssessmentSession.user_id == user_id, Response.is_answered == True)
            .all()
        )
    )

    query = db.query(Question)

    if skill_ids:
        skill_subq = select(QuestionSkill.question_id).where(
            QuestionSkill.skill_id.in_(skill_ids)
        )
        query = query.filter(Question.id.in_(skill_subq))

    if difficulty and difficulty.lower() in ["easy", "medium", "hard"]:
        query = query.filter(Question.difficulty == difficulty.lower())

    candidates = query.all()
    if not candidates:
        return []

    unattempted = [q for q in candidates if q.id not in answered_q_ids]
    attempted = [q for q in candidates if q.id in answered_q_ids]

    unattempted.sort(key=lambda q: q.id)
    attempted.sort(key=lambda q: q.id)

    pool = unattempted if len(unattempted) >= target_count else (unattempted + attempted)
    return pool[:target_count]


# ---------------------------------------------------------------------------
# Session Lifecycle & Auto-Finalization
# ---------------------------------------------------------------------------

def check_and_apply_expiration(db: Session, session: TimedPracticeSession) -> TimedPracticeSession:
    """
    Server-side deadline verification.
    If current UTC time > expires_at and session is IN_PROGRESS,
    atomically finalize as EXPIRED, stamp submitted_at, and compute analytics.
    """
    if session.status != TIMED_SESSION_IN_PROGRESS:
        return session

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(session.expires_at)

    if now >= expires_at:
        # Time expired!
        session.status = TIMED_SESSION_EXPIRED
        session.submitted_at = expires_at
        session.actual_elapsed_seconds = session.total_duration_seconds

        # Close associated assessment session
        ass = db.query(AssessmentSession).filter(AssessmentSession.id == session.assessment_session_id).first()
        if ass and ass.status != "completed":
            ass.status = "completed"
            ass.completed_at = expires_at

        # Calculate analytics summary
        _generate_and_store_analytics(db, session)
        db.commit()
        db.refresh(session)

    return session


# ---------------------------------------------------------------------------
# Start Timed Practice
# ---------------------------------------------------------------------------

def start_timed_practice(
    db: Session,
    user_id: int,
    duration_minutes: int = 20,
    total_questions: int = 10,
    skill_ids: Optional[List[int]] = None,
    difficulty: Optional[str] = None,
) -> Tuple[TimedPracticeSession, List[Question]]:
    """
    Start a new timed practice session.
    Server computes and persists started_at and expires_at.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User with ID {user_id} not found")

    if duration_minutes < 5 or duration_minutes > 120:
        raise ValueError("Duration must be between 5 and 120 minutes")

    if total_questions < 3 or total_questions > 50:
        raise ValueError("Total questions must be between 3 and 50")

    # Select questions
    questions = _select_timed_questions(
        db=db,
        user_id=user_id,
        skill_ids=skill_ids,
        difficulty=difficulty,
        target_count=total_questions,
    )
    if not questions:
        raise ValueError("No questions found matching the requested skill and difficulty criteria")

    now = datetime.now(timezone.utc)
    total_duration_seconds = duration_minutes * 60
    expires_at = now + timedelta(seconds=total_duration_seconds)

    # Create base AssessmentSession
    assessment_session = AssessmentSession(
        user_id=user_id,
        assessment_type="timed_practice",
        status="in_progress",
        started_at=now,
    )
    db.add(assessment_session)
    db.flush()

    question_ids = [q.id for q in questions]

    # Initialize timing data per question
    timing_data = {}
    for qid in question_ids:
        timing_data[str(qid)] = {
            "question_id": qid,
            "first_displayed_at": None,
            "time_spent_seconds": 0,
            "submitted_at": None,
            "revisit_count": 0,
        }

    timed_session = TimedPracticeSession(
        user_id=user_id,
        assessment_session_id=assessment_session.id,
        total_duration_seconds=total_duration_seconds,
        started_at=now,
        expires_at=expires_at,
        status=TIMED_SESSION_IN_PROGRESS,
        skill_ids=skill_ids,
        difficulty=difficulty,
        total_questions=len(question_ids),
        question_ids=question_ids,
        question_timing_data=timing_data,
    )
    db.add(timed_session)
    db.commit()
    db.refresh(timed_session)

    return timed_session, questions


# ---------------------------------------------------------------------------
# Get Timed Practice Session
# ---------------------------------------------------------------------------

def get_timed_practice_session(
    db: Session,
    session_id: int,
    user_id: int,
) -> Tuple[TimedPracticeSession, List[Question], List[Response], int]:
    """
    Retrieve timed practice session, questions (without answers), and remaining seconds.
    Performs server-side deadline auto-finalization if time expired.
    """
    session = db.query(TimedPracticeSession).filter(TimedPracticeSession.id == session_id).first()
    if session is None:
        raise ValueError(f"Timed practice session {session_id} not found")
    if session.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own session {session_id}")

    session = check_and_apply_expiration(db, session)

    # Fetch questions in session order
    q_map = {q.id: q for q in db.query(Question).filter(Question.id.in_(session.question_ids)).all()}
    ordered_questions = [q_map[qid] for qid in session.question_ids if qid in q_map]

    # Fetch responses
    responses = (
        db.query(Response)
        .filter(Response.assessment_session_id == session.assessment_session_id)
        .all()
    )

    # Calculate remaining time
    now = datetime.now(timezone.utc)
    expires_at = _as_utc(session.expires_at)
    if session.status == TIMED_SESSION_IN_PROGRESS:
        remaining_seconds = max(0, int((expires_at - now).total_seconds()))
    else:
        remaining_seconds = 0

    return session, ordered_questions, responses, remaining_seconds


# ---------------------------------------------------------------------------
# Submit Response
# ---------------------------------------------------------------------------

def submit_timed_response(
    db: Session,
    session_id: int,
    user_id: int,
    question_id: int,
    answer_text: Optional[str] = None,
    time_spent_seconds: int = 10,
    is_answered: Optional[bool] = None,
) -> Response:
    """
    Submit answer to a question in a timed practice session.
    Server guards:
      - Validates ownership.
      - Checks server deadline: if expired, finalizes session and rejects submission.
      - Validates question belongs to this session.
      - Prevents duplicate answers (idempotency).
      - Sanitizes question time spent (clamped between 0 and session total duration).
      - Evaluates answer server-side.
      - Atomically updates Bayesian Skill Twin for answered questions.
    """
    session = db.query(TimedPracticeSession).filter(TimedPracticeSession.id == session_id).first()
    if session is None:
        raise ValueError(f"Timed practice session {session_id} not found")
    if session.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own session {session_id}")

    session = check_and_apply_expiration(db, session)
    if session.status != TIMED_SESSION_IN_PROGRESS:
        raise ValueError(f"Cannot submit response: session is {session.status}")

    if question_id not in session.question_ids:
        raise ValueError(f"Question {question_id} does not belong to this timed practice session")

    # Duplicate check
    existing = (
        db.query(Response)
        .filter(
            Response.assessment_session_id == session.assessment_session_id,
            Response.question_id == question_id,
        )
        .first()
    )
    if existing is not None:
        raise ValueError(f"Question {question_id} has already been answered for this session")

    # -----------------------------------------------------------------------
    # Server-authoritative question time calculation.
    #
    # time_spent_seconds from the client is UNTRUSTED telemetry only.
    # The authoritative value is derived from server UTC timestamps:
    #   server_elapsed = now − max(previous_submission_at, session.started_at)
    # The client hint is accepted only if it is ≤ the server-computed window.
    # This prevents any client from inflating timing data used in analytics.
    # -----------------------------------------------------------------------
    now = datetime.now(timezone.utc)
    started_at_utc = _as_utc(session.started_at)

    # Find the most recent prior submission timestamp within this session
    # so we know the earliest credible start time for THIS question.
    prior_responses = (
        db.query(Response)
        .filter(Response.assessment_session_id == session.assessment_session_id)
        .all()
    )
    if prior_responses:
        last_submitted = max(
            (r.submitted_at for r in prior_responses if r.submitted_at is not None),
            default=None,
        )
        # Reference point: when was the previous question submitted?
        reference_start = _as_utc(last_submitted) if last_submitted else started_at_utc
    else:
        reference_start = started_at_utc

    # Server-computed upper bound for time on THIS question
    server_window_seconds = max(0, int((now - reference_start).total_seconds()))

    # Accept the client hint only if it falls within the server window.
    # Always clamp to [0, total_duration_seconds] as a hard upper bound.
    if time_spent_seconds <= server_window_seconds:
        # Client value is plausible — use it (UI-friendly granularity)
        authoritative_time_spent = max(0, min(time_spent_seconds, session.total_duration_seconds))
    else:
        # Client value is implausible — fall back to server measurement
        authoritative_time_spent = max(0, min(server_window_seconds, session.total_duration_seconds))

    question = db.query(Question).filter(Question.id == question_id).first()
    if question is None:
        raise ValueError(f"Question {question_id} not found")

    # Determine is_answered
    if is_answered is None:
        is_answered = (answer_text is not None and answer_text.strip() != "")

    # Server-side answer evaluation
    is_correct = None
    if is_answered and question.correct_answer and answer_text:
        is_correct = (answer_text.strip().lower() == question.correct_answer.strip().lower())
    elif is_answered and not answer_text:
        is_correct = False

    resp_in = ResponseCreate(
        question_id=question_id,
        answer_text=answer_text,
        is_correct=is_correct,
        is_answered=is_answered,
        response_time_seconds=authoritative_time_spent,
        attempts=1,
        hints_used=0,
    )

    db_resp = assessment_service.create_response(
        db=db,
        assessment_id=session.assessment_session_id,
        response=resp_in,
    )

    # Update question timing logs (server-authoritative; client hint stored separately for telemetry only)
    timing_data = dict(session.question_timing_data or {})
    timing_data[str(question_id)] = {
        "question_id": question_id,
        "time_spent_seconds": authoritative_time_spent,  # authoritative (server-derived)
        "client_hint_seconds": time_spent_seconds,        # raw client value — telemetry only
        "server_window_seconds": server_window_seconds,  # server-measured upper bound
        "received_at": now.isoformat(),                  # server UTC timestamp of this submission
        "is_answered": is_answered,
        "is_correct": is_correct,
    }
    session.question_timing_data = timing_data
    db.commit()
    db.refresh(db_resp)

    return db_resp


# ---------------------------------------------------------------------------
# Manual Completion
# ---------------------------------------------------------------------------

def complete_timed_practice(
    db: Session,
    session_id: int,
    user_id: int,
) -> TimedPracticeSession:
    """Manually complete an active timed practice session."""
    session = db.query(TimedPracticeSession).filter(TimedPracticeSession.id == session_id).first()
    if session is None:
        raise ValueError(f"Timed practice session {session_id} not found")
    if session.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own session {session_id}")

    session = check_and_apply_expiration(db, session)
    if session.status in [TIMED_SESSION_COMPLETED, TIMED_SESSION_EXPIRED]:
        return session

    now = datetime.now(timezone.utc)
    started_at = _as_utc(session.started_at)
    elapsed = max(1, min(int((now - started_at).total_seconds()), session.total_duration_seconds))

    session.status = TIMED_SESSION_COMPLETED
    session.submitted_at = now
    session.actual_elapsed_seconds = elapsed

    # Complete AssessmentSession
    ass = db.query(AssessmentSession).filter(AssessmentSession.id == session.assessment_session_id).first()
    if ass:
        ass.status = "completed"
        ass.completed_at = now

    _generate_and_store_analytics(db, session)
    db.commit()
    db.refresh(session)

    return session


# ---------------------------------------------------------------------------
# Analytics Generation
# ---------------------------------------------------------------------------

def _generate_and_store_analytics(db: Session, session: TimedPracticeSession) -> None:
    """Compute and store time-based performance metrics."""
    responses = (
        db.query(Response)
        .filter(Response.assessment_session_id == session.assessment_session_id)
        .all()
    )

    resp_map = {r.question_id: r for r in responses}
    total_q = session.total_questions

    answered_resps = [r for r in responses if r.is_answered]
    attempted_count = len(answered_resps)
    skipped_count = total_q - attempted_count
    correct_count = sum(1 for r in answered_resps if r.is_correct is True)
    incorrect_count = sum(1 for r in answered_resps if r.is_correct is False)
    accuracy = (correct_count / attempted_count * 100.0) if attempted_count > 0 else 0.0

    # Response times for answered questions
    response_times = [r.response_time_seconds for r in answered_resps if r.response_time_seconds is not None]
    if response_times:
        avg_time = round(statistics.mean(response_times), 1)
        med_time = round(statistics.median(response_times), 1)
        fastest = min(response_times)
        slowest = max(response_times)
    else:
        avg_time = 0.0
        med_time = 0.0
        fastest = None
        slowest = None

    # Per-skill performance
    q_objects = db.query(Question).filter(Question.id.in_(session.question_ids)).all()
    q_lookup = {q.id: q for q in q_objects}

    skill_stats: Dict[int, Dict[str, Any]] = {}
    for q in q_objects:
        mappings = db.query(QuestionSkill).filter(QuestionSkill.question_id == q.id).all()
        for m in mappings:
            sid = m.skill_id
            if sid not in skill_stats:
                s_obj = db.query(Skill).filter(Skill.id == sid).first()
                skill_stats[sid] = {
                    "skill_id": sid,
                    "skill_name": s_obj.name if s_obj else f"Skill {sid}",
                    "total_questions": 0,
                    "attempted": 0,
                    "correct": 0,
                    "total_time": 0,
                }
            skill_stats[sid]["total_questions"] += 1
            if q.id in resp_map and resp_map[q.id].is_answered:
                skill_stats[sid]["attempted"] += 1
                skill_stats[sid]["total_time"] += resp_map[q.id].response_time_seconds or 0
                if resp_map[q.id].is_correct is True:
                    skill_stats[sid]["correct"] += 1

    per_skill_list = []
    for sid, sdata in skill_stats.items():
        att = sdata["attempted"]
        cor = sdata["correct"]
        acc = (cor / att * 100.0) if att > 0 else 0.0
        avg_t = (sdata["total_time"] / att) if att > 0 else 0.0
        per_skill_list.append({
            "skill_id": sid,
            "skill_name": sdata["skill_name"],
            "total_questions": sdata["total_questions"],
            "attempted": att,
            "correct": cor,
            "accuracy_percentage": round(acc, 1),
            "total_time_seconds": sdata["total_time"],
            "avg_response_time_seconds": round(avg_t, 1),
        })

    # Per-difficulty performance
    diff_stats: Dict[str, Dict[str, Any]] = {}
    for q in q_objects:
        diff = q.difficulty or "unspecified"
        if diff not in diff_stats:
            diff_stats[diff] = {"difficulty": diff, "total": 0, "attempted": 0, "correct": 0, "total_time": 0}
        diff_stats[diff]["total"] += 1
        if q.id in resp_map and resp_map[q.id].is_answered:
            diff_stats[diff]["attempted"] += 1
            diff_stats[diff]["total_time"] += resp_map[q.id].response_time_seconds or 0
            if resp_map[q.id].is_correct is True:
                diff_stats[diff]["correct"] += 1

    per_diff_list = []
    for diff, ddata in diff_stats.items():
        att = ddata["attempted"]
        cor = ddata["correct"]
        acc = (cor / att * 100.0) if att > 0 else 0.0
        avg_t = (ddata["total_time"] / att) if att > 0 else 0.0
        per_diff_list.append({
            "difficulty": diff,
            "total_questions": ddata["total"],
            "attempted": att,
            "correct": cor,
            "accuracy_percentage": round(acc, 1),
            "avg_response_time_seconds": round(avg_t, 1),
        })

    # Per-question timing list
    per_question_list = []
    for qid in session.question_ids:
        resp = resp_map.get(qid)
        time_spent = resp.response_time_seconds if resp else 0
        per_question_list.append({
            "question_id": qid,
            "time_spent_seconds": time_spent,
            "is_answered": resp.is_answered if resp else False,
            "is_correct": resp.is_correct if resp else None,
            "submitted_at": resp.submitted_at.isoformat() if (resp and resp.submitted_at) else None,
        })

    session.analytics_summary = {
        "total_duration_seconds": session.total_duration_seconds,
        "actual_elapsed_seconds": session.actual_elapsed_seconds or session.total_duration_seconds,
        "total_questions": total_q,
        "questions_attempted": attempted_count,
        "questions_skipped": skipped_count,
        "correct_count": correct_count,
        "incorrect_count": incorrect_count,
        "accuracy_percentage": round(accuracy, 1),
        "average_response_time_seconds": avg_time,
        "median_response_time_seconds": med_time,
        "fastest_response_seconds": fastest,
        "slowest_response_seconds": slowest,
        "per_skill_performance": per_skill_list,
        "per_difficulty_performance": per_diff_list,
        "per_question_timing": per_question_list,
    }


def get_timed_practice_report(
    db: Session,
    session_id: int,
    user_id: int,
) -> TimedPracticeReport:
    """Retrieve performance analytics report for a timed practice session."""
    session = db.query(TimedPracticeSession).filter(TimedPracticeSession.id == session_id).first()
    if session is None:
        raise ValueError(f"Timed practice session {session_id} not found")
    if session.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own session {session_id}")

    session = check_and_apply_expiration(db, session)

    if not session.analytics_summary:
        _generate_and_store_analytics(db, session)
        db.commit()
        db.refresh(session)

    data = session.analytics_summary or {}
    return TimedPracticeReport(
        session_id=session.id,
        user_id=session.user_id,
        status=session.status,
        total_duration_seconds=data.get("total_duration_seconds", session.total_duration_seconds),
        actual_elapsed_seconds=data.get("actual_elapsed_seconds", session.actual_elapsed_seconds or 0),
        total_questions=data.get("total_questions", session.total_questions),
        questions_attempted=data.get("questions_attempted", 0),
        questions_skipped=data.get("questions_skipped", session.total_questions),
        correct_count=data.get("correct_count", 0),
        incorrect_count=data.get("incorrect_count", 0),
        accuracy_percentage=data.get("accuracy_percentage", 0.0),
        average_response_time_seconds=data.get("average_response_time_seconds", 0.0),
        median_response_time_seconds=data.get("median_response_time_seconds", 0.0),
        fastest_response_seconds=data.get("fastest_response_seconds"),
        slowest_response_seconds=data.get("slowest_response_seconds"),
        per_skill_performance=[SkillAccuracyTiming(**s) for s in data.get("per_skill_performance", [])],
        per_difficulty_performance=[DifficultyAccuracyTiming(**d) for d in data.get("per_difficulty_performance", [])],
        per_question_timing=[QuestionTimingItem(**q) for q in data.get("per_question_timing", [])],
        started_at=session.started_at,
        completed_at=session.submitted_at,
    )


def get_timed_practice_history(
    db: Session,
    user_id: int,
) -> List[TimedPracticeSession]:
    """Retrieve all past timed practice sessions for a user, ordered newest first."""
    sessions = (
        db.query(TimedPracticeSession)
        .filter(TimedPracticeSession.user_id == user_id)
        .order_by(TimedPracticeSession.started_at.desc())
        .all()
    )
    for s in sessions:
        check_and_apply_expiration(db, s)
    return sessions
