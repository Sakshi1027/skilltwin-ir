"""
app/services/coding_service.py  —  Phase 13

Coding Environment Service:
  - Question listing & public detail (hidden test cases never exposed)
  - Sample Run (visible sample cases only; never updates Skill Twin)
  - Full Submit (sample + hidden cases; persists submission; eligible Skill Twin update)
  - Submission history & detail with strict ownership enforcement
"""

from __future__ import annotations

import hashlib
import re
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.user import User
from app.models.skill import Skill
from app.models.coding import (
    CodingQuestion,
    CodingQuestionSkill,
    CodingSubmission,
    STATUS_PENDING,
    STATUS_ACCEPTED,
    STATUS_WRONG_ANSWER,
    STATUS_COMPILATION_ERROR,
    STATUS_RUNTIME_ERROR,
    STATUS_TIME_LIMIT_EXCEEDED,
    STATUS_MEMORY_LIMIT_EXCEEDED,
    STATUS_INTERNAL_ERROR,
    SUPPORTED_LANGUAGES,
)
from app.schemas.coding import (
    MAX_SOURCE_CODE_BYTES,
    CodingQuestionListItem,
    CodingQuestionDetail,
    SampleTestCase,
    SkillTag,
    CodingRunResponse,
    SampleTestResult,
    CodingSubmissionRead,
    CodingSubmissionHistoryItem,
)
from app.services.code_execution_adapter import (
    CodeExecutionProvider,
    DockerSandboxExecutionProvider,
    TestCaseSpec,
    SandboxUnavailableError,
    UnsupportedLanguageError,
)
from app.services import skill_twin_service


# Statuses that are eligible to contribute Bayesian evidence to Skill Twin.
# Conservative policy:
#   - ACCEPTED: code compiled, ran within limits, and passed all tests -> alpha += 1 on primary skill.
#   - WRONG_ANSWER: code compiled and ran to completion within limits, but produced incorrect output -> beta += 1 on primary skill.
#   - COMPILATION_ERROR, RUNTIME_ERROR, TIME_LIMIT_EXCEEDED, MEMORY_LIMIT_EXCEEDED, INTERNAL_ERROR:
#     excluded from Bayesian alpha/beta updates (retained in coding_submissions analytics only)
#     because syntax errors, runtime exceptions, resource limits, or infra errors do not reliably
#     measure conceptual skill mastery.
ELIGIBLE_SKILL_TWIN_STATUSES = {
    STATUS_ACCEPTED,
    STATUS_WRONG_ANSWER,
}


def get_default_execution_provider() -> CodeExecutionProvider:
    return DockerSandboxExecutionProvider()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_question_skills(db: Session, question: CodingQuestion) -> List[SkillTag]:
    mappings = (
        db.query(CodingQuestionSkill, Skill)
        .join(Skill, CodingQuestionSkill.skill_id == Skill.id)
        .filter(CodingQuestionSkill.coding_question_id == question.id)
        .order_by(CodingQuestionSkill.weight.desc(), CodingQuestionSkill.id.asc())
        .all()
    )
    return [SkillTag(id=s.id, name=s.name, category=s.category) for _, s in mappings]


def _validate_source_and_language(
    question: CodingQuestion,
    language: str,
    source_code: str,
) -> str:
    lang = language.lower().strip()
    if lang not in SUPPORTED_LANGUAGES:
        raise UnsupportedLanguageError(
            f"Unsupported programming language '{language}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
        )
    allowed = [l.lower() for l in (question.supported_languages or [])]
    if lang not in allowed:
        raise UnsupportedLanguageError(
            f"Language '{lang}' is not enabled for this problem."
        )
    if not source_code or not source_code.strip():
        raise ValueError("Source code cannot be empty.")
    if len(source_code.encode("utf-8")) > MAX_SOURCE_CODE_BYTES:
        raise ValueError(f"Source code exceeds maximum size limit of {MAX_SOURCE_CODE_BYTES} bytes.")
    return lang


# ---------------------------------------------------------------------------
# Question Queries (Public — NO hidden_test_cases)
# ---------------------------------------------------------------------------

def list_coding_questions(
    db: Session,
    difficulty: Optional[str] = None,
    language: Optional[str] = None,
    skill_id: Optional[int] = None,
) -> List[CodingQuestionListItem]:
    query = db.query(CodingQuestion).filter(CodingQuestion.is_active == True)  # noqa: E712

    if difficulty:
        query = query.filter(CodingQuestion.difficulty == difficulty.lower().strip())

    if skill_id is not None:
        skill_subq = select(CodingQuestionSkill.coding_question_id).where(
            CodingQuestionSkill.skill_id == skill_id
        )
        query = query.filter(CodingQuestion.id.in_(skill_subq))

    questions = query.order_by(CodingQuestion.id.asc()).all()

    results: List[CodingQuestionListItem] = []
    lang_filter = language.lower().strip() if language else None

    for q in questions:
        langs = [l.lower() for l in (q.supported_languages or [])]
        if lang_filter and lang_filter not in langs:
            continue
        skills = _get_question_skills(db, q)
        results.append(
            CodingQuestionListItem(
                id=q.id,
                title=q.title,
                slug=q.slug,
                difficulty=q.difficulty,
                supported_languages=q.supported_languages or [],
                skills=skills,
                time_limit_seconds=q.time_limit_seconds,
                memory_limit_mb=q.memory_limit_mb,
                is_active=q.is_active,
            )
        )
    return results


def get_coding_question_detail(db: Session, question_id: int) -> CodingQuestionDetail:
    q = (
        db.query(CodingQuestion)
        .filter(CodingQuestion.id == question_id, CodingQuestion.is_active == True)  # noqa: E712
        .first()
    )
    if q is None:
        raise ValueError(f"Coding question {question_id} not found or inactive.")

    skills = _get_question_skills(db, q)
    samples = [SampleTestCase(**tc) for tc in (q.sample_test_cases or [])]
    return CodingQuestionDetail(
        id=q.id,
        title=q.title,
        slug=q.slug,
        description=q.description,
        difficulty=q.difficulty,
        constraints=q.constraints,
        input_format=q.input_format,
        output_format=q.output_format,
        sample_test_cases=samples,
        supported_languages=q.supported_languages or [],
        starter_code=q.starter_code or {},
        skills=skills,
        time_limit_seconds=q.time_limit_seconds,
        memory_limit_mb=q.memory_limit_mb,
        is_active=q.is_active,
        created_at=q.created_at,
    )


# ---------------------------------------------------------------------------
# Sample Run (Visible Sample Cases Only — Never Updates Skill Twin)
# ---------------------------------------------------------------------------

def run_sample_code(
    db: Session,
    user_id: int,
    question_id: int,
    language: str,
    source_code: str,
    provider: Optional[CodeExecutionProvider] = None,
) -> CodingRunResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User {user_id} not found.")

    q = (
        db.query(CodingQuestion)
        .filter(CodingQuestion.id == question_id, CodingQuestion.is_active == True)  # noqa: E712
        .first()
    )
    if q is None:
        raise ValueError(f"Coding question {question_id} not found or inactive.")

    lang = _validate_source_and_language(q, language, source_code)

    samples = q.sample_test_cases or []
    specs = [
        TestCaseSpec(
            case_index=idx,
            input_data=tc.get("input", ""),
            expected_output=tc.get("expected_output", ""),
        )
        for idx, tc in enumerate(samples)
    ]

    exec_provider = provider or get_default_execution_provider()
    batch = exec_provider.execute(
        language=lang,
        source_code=source_code,
        test_cases=specs,
        time_limit_seconds=q.time_limit_seconds,
        memory_limit_mb=q.memory_limit_mb,
    )

    sample_results: List[SampleTestResult] = []
    for outcome in batch.outcomes:
        spec = specs[outcome.case_index]
        sample_results.append(
            SampleTestResult(
                case_index=outcome.case_index,
                passed=outcome.passed,
                status=outcome.status,
                input=spec.input_data,
                expected_output=spec.expected_output,
                actual_output=outcome.actual_output,
                stderr=outcome.stderr or None,
                execution_time_ms=outcome.execution_time_ms,
            )
        )

    return CodingRunResponse(
        question_id=q.id,
        language=lang,
        status=batch.status,
        passed_tests=batch.passed_tests,
        failed_tests=batch.failed_tests,
        total_tests=batch.total_tests,
        execution_time_ms=batch.execution_time_ms,
        memory_used_kb=batch.memory_used_kb,
        compile_output=batch.compile_output,
        runtime_output=batch.runtime_output,
        sample_results=sample_results,
    )


# ---------------------------------------------------------------------------
# Skill Twin Evidence Integration (Idempotent)
# ---------------------------------------------------------------------------

def apply_coding_submission_to_skill_twin(
    db: Session,
    submission: CodingSubmission,
) -> None:
    """
    Update Bayesian Skill Twin from an evaluated CodingSubmission.
    Conservative, explainable policy:
      - Idempotent via submission.skill_twin_processed.
      - Only ACCEPTED (is_correct=True) and WRONG_ANSWER (is_correct=False) are eligible.
      - COMPILATION_ERROR, RUNTIME_ERROR, TIME_LIMIT_EXCEEDED, MEMORY_LIMIT_EXCEEDED,
        and INTERNAL_ERROR are NOT eligible and never penalize the student.
      - Only the primary attributed skill (skill_ids[0], highest weight) receives the
        single Bernoulli observation so one problem does not inflate multiple skills.
      - Does NOT commit; caller commits atomically.
    """
    if submission.skill_twin_processed:
        return

    skill_ids = submission.skill_ids or []
    if submission.status not in ELIGIBLE_SKILL_TWIN_STATUSES or not skill_ids:
        submission.skill_twin_eligible = False
        submission.skill_twin_processed = True
        return

    is_correct = (submission.status == STATUS_ACCEPTED)
    primary_skill_id = skill_ids[0]
    submission.skill_twin_eligible = True

    state = skill_twin_service.get_or_create_skill_state(
        db, user_id=submission.user_id, skill_id=primary_skill_id
    )
    skill_twin_service.update_bayesian_knowledge(db, state, is_correct=is_correct)

    meta = dict(submission.evaluation_metadata or {})
    meta["skill_twin_attributed_skill_id"] = primary_skill_id
    submission.evaluation_metadata = meta
    submission.skill_twin_processed = True


# ---------------------------------------------------------------------------
# Full Submission (Sample + Hidden Test Cases, Persisted, Skill Twin Eligible)
# ---------------------------------------------------------------------------

_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
STALE_PENDING_TIMEOUT_SECONDS = 120


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused with a different question, language, or source code."""


def _compute_request_fingerprint(question_id: int, language: str, source_code: str) -> str:
    payload = f"{question_id}:{language}:{source_code}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _recover_stale_pending(db: Session, sub: CodingSubmission) -> CodingSubmission:
    """
    Documented recovery policy for interrupted backend processes:
    If a submission remains PENDING past STALE_PENDING_TIMEOUT_SECONDS, mark it
    INTERNAL_ERROR without auto-re-executing (to avoid duplicate execution if
    the original container was still finishing). Never updates Skill Twin.
    """
    if sub.status != STATUS_PENDING or sub.submitted_at is None:
        return sub
    submitted_at = sub.submitted_at
    if submitted_at.tzinfo is None:
        submitted_at = submitted_at.replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - submitted_at) > timedelta(seconds=STALE_PENDING_TIMEOUT_SECONDS):
        sub.status = STATUS_INTERNAL_ERROR
        sub.runtime_output = "Execution interrupted or timed out before completion."
        sub.skill_twin_eligible = False
        sub.skill_twin_processed = True
        db.commit()
        db.refresh(sub)
    return sub


def submit_coding_solution(
    db: Session,
    user_id: int,
    question_id: int,
    language: str,
    source_code: str,
    idempotency_key: str,
    provider: Optional[CodeExecutionProvider] = None,
) -> CodingSubmission:
    if not idempotency_key or not _IDEMPOTENCY_KEY_RE.match(idempotency_key.strip()):
        raise ValueError("Invalid or missing idempotency_key (must be 8-64 alphanumeric/hyphen/underscore chars).")
    clean_key = idempotency_key.strip()

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError(f"User {user_id} not found.")

    q = (
        db.query(CodingQuestion)
        .filter(CodingQuestion.id == question_id, CodingQuestion.is_active == True)  # noqa: E712
        .first()
    )
    if q is None:
        raise ValueError(f"Coding question {question_id} not found or inactive.")

    lang = _validate_source_and_language(q, language, source_code)
    fingerprint = _compute_request_fingerprint(q.id, lang, source_code)

    samples = q.sample_test_cases or []
    hidden = q.hidden_test_cases or []
    all_cases = samples + hidden
    skills = _get_question_skills(db, q)
    skill_ids = [s.id for s in skills]

    # Step 1: Reserve PENDING row & commit BEFORE invoking Docker so concurrent
    # requests with the same (user_id, idempotency_key) cannot both execute.
    reservation = CodingSubmission(
        user_id=user_id,
        coding_question_id=q.id,
        idempotency_key=clean_key,
        request_fingerprint=fingerprint,
        language=lang,
        source_code=source_code,
        status=STATUS_PENDING,
        passed_tests=0,
        failed_tests=0,
        total_tests=len(all_cases),
        skill_ids=skill_ids,
        evaluation_metadata={
            "sample_count": len(samples),
            "hidden_count": len(hidden),
            "total_cases": len(all_cases),
            "reserved": True,
        },
        skill_twin_processed=False,
        skill_twin_eligible=False,
    )
    try:
        db.add(reservation)
        db.commit()
        db.refresh(reservation)
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(CodingSubmission)
            .filter(
                CodingSubmission.user_id == user_id,
                CodingSubmission.idempotency_key == clean_key,
            )
            .first()
        )
        if existing is None:
            raise
        if existing.request_fingerprint and existing.request_fingerprint != fingerprint:
            raise IdempotencyConflictError(
                "Idempotency key has already been used with a different question, language, or source code."
            )
        return _recover_stale_pending(db, existing)

    # Step 2: Only the thread/process that won the reservation executes in Docker.
    # No DB transaction is held open while Docker runs.
    specs = [
        TestCaseSpec(
            case_index=idx,
            input_data=tc.get("input", ""),
            expected_output=tc.get("expected_output", ""),
        )
        for idx, tc in enumerate(all_cases)
    ]

    exec_provider = provider or get_default_execution_provider()
    try:
        batch = exec_provider.execute(
            language=lang,
            source_code=source_code,
            test_cases=specs,
            time_limit_seconds=q.time_limit_seconds,
            memory_limit_mb=q.memory_limit_mb,
        )
    except SandboxUnavailableError as exc:
        reservation.status = STATUS_INTERNAL_ERROR
        reservation.runtime_output = str(exc)
        reservation.skill_twin_eligible = False
        reservation.skill_twin_processed = True
        db.commit()
        raise
    except Exception as exc:
        reservation.status = STATUS_INTERNAL_ERROR
        reservation.runtime_output = f"Execution failed: {type(exc).__name__}"
        reservation.skill_twin_eligible = False
        reservation.skill_twin_processed = True
        db.commit()
        raise

    # Step 3: Finalize submission & atomically apply Skill Twin evidence
    reservation.status = batch.status
    reservation.passed_tests = batch.passed_tests
    reservation.failed_tests = batch.failed_tests
    reservation.total_tests = batch.total_tests
    reservation.execution_time_ms = batch.execution_time_ms
    reservation.memory_used_kb = batch.memory_used_kb
    reservation.compile_output = batch.compile_output
    reservation.runtime_output = batch.runtime_output
    reservation.evaluation_metadata = {
        "sample_count": len(samples),
        "hidden_count": len(hidden),
        "total_cases": len(all_cases),
        "pass_rate": round(batch.passed_tests / batch.total_tests, 4) if batch.total_tests > 0 else 0.0,
    }

    apply_coding_submission_to_skill_twin(db, reservation)
    db.commit()
    db.refresh(reservation)
    return reservation


# ---------------------------------------------------------------------------
# Submission History & Ownership Validation
# ---------------------------------------------------------------------------

def get_submission_history(
    db: Session,
    user_id: int,
    question_id: Optional[int] = None,
) -> List[CodingSubmissionHistoryItem]:
    query = (
        db.query(CodingSubmission, CodingQuestion)
        .join(CodingQuestion, CodingSubmission.coding_question_id == CodingQuestion.id)
        .filter(CodingSubmission.user_id == user_id)
    )
    if question_id is not None:
        query = query.filter(CodingSubmission.coding_question_id == question_id)

    rows = query.order_by(CodingSubmission.submitted_at.desc(), CodingSubmission.id.desc()).all()

    return [
        CodingSubmissionHistoryItem(
            id=sub.id,
            coding_question_id=sub.coding_question_id,
            question_title=q.title,
            difficulty=q.difficulty,
            language=sub.language,
            status=sub.status,
            passed_tests=sub.passed_tests,
            failed_tests=sub.failed_tests,
            total_tests=sub.total_tests,
            execution_time_ms=sub.execution_time_ms,
            memory_used_kb=sub.memory_used_kb,
            skill_twin_eligible=sub.skill_twin_eligible,
            submitted_at=sub.submitted_at,
        )
        for sub, q in rows
    ]


def get_submission_detail(
    db: Session,
    submission_id: int,
    user_id: int,
) -> CodingSubmissionRead:
    row = (
        db.query(CodingSubmission, CodingQuestion)
        .join(CodingQuestion, CodingSubmission.coding_question_id == CodingQuestion.id)
        .filter(CodingSubmission.id == submission_id)
        .first()
    )
    if row is None:
        raise ValueError(f"Submission {submission_id} not found.")

    sub, q = row
    if sub.user_id != user_id:
        raise PermissionError(f"User {user_id} does not own submission {submission_id}.")
    sub = _recover_stale_pending(db, sub)

    return CodingSubmissionRead(
        id=sub.id,
        user_id=sub.user_id,
        coding_question_id=sub.coding_question_id,
        idempotency_key=sub.idempotency_key,
        question_title=q.title,
        language=sub.language,
        source_code=sub.source_code,
        status=sub.status,
        passed_tests=sub.passed_tests,
        failed_tests=sub.failed_tests,
        total_tests=sub.total_tests,
        execution_time_ms=sub.execution_time_ms,
        memory_used_kb=sub.memory_used_kb,
        compile_output=sub.compile_output,
        runtime_output=sub.runtime_output,
        skill_ids=sub.skill_ids or [],
        evaluation_metadata=sub.evaluation_metadata or {},
        skill_twin_processed=sub.skill_twin_processed,
        skill_twin_eligible=sub.skill_twin_eligible,
        submitted_at=sub.submitted_at,
    )
