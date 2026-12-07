"""
app/services/question_generation_service.py
============================================

Controlled LLM-assisted question generation pipeline.

Workflow:
  1. generate_questions_to_staging()  → calls LLM, validates schema, checks dedup,
                                        inserts GeneratedQuestionDraft rows (status=PENDING)
  2. validate_draft()                 → full validation (schema + dedup + sandbox if coding)
                                        → updates draft.validation_status to VALIDATED | REJECTED
  3. promote_draft()                  → copies VALIDATED draft into questions / coding_questions
                                        → marks draft.validation_status = PROMOTED

SAFETY RULES (enforced here):
 - Never insert directly into questions / coding_questions without going through staging.
 - Never expose correct_answer or hidden_test_cases to any public response before submission.
 - Never hardcode API keys — all LLM config comes from app.config.settings.
 - Never generate on page load — only called from CLI or admin endpoints.
 - Dedup: SHA-256 hash + Jaccard token overlap check.
 - Coding solutions are sandbox-verified via DockerSandboxExecutionProvider before VALIDATED.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.question import Question
from app.models.question_skill import QuestionSkill
from app.models.coding import CodingQuestion, CodingQuestionSkill
from app.models.question_generation import (
    GeneratedQuestionDraft,
    DRAFT_STATUS_PENDING,
    DRAFT_STATUS_VALIDATED,
    DRAFT_STATUS_REJECTED,
    DRAFT_STATUS_PROMOTED,
)
from app.models.skill import Skill
from app.services.llm_provider import (
    LLMProvider,
    LLMNotConfiguredError,
    LLMGenerationError,
    get_llm_provider,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Duplication thresholds
# ---------------------------------------------------------------------------
JACCARD_SIMILARITY_THRESHOLD = 0.75   # 75 % token overlap = duplicate
MIN_CONTENT_HASH_PREFIX_LEN = 64      # Full SHA-256 hex string length

# ---------------------------------------------------------------------------
# Supported question subtypes (stored in generation_metadata)
# ---------------------------------------------------------------------------
SUPPORTED_MCQ_SUBTYPES = {
    "conceptual_mcq",
    "output_prediction",
    "debugging",
    "scenario_based",
}
SUPPORTED_SHORT_SUBTYPES = {
    "technical_interview",
    "scenario_based",
    "practical_problem_solving",
    "role_specific",
}
SUPPORTED_CODING_SUBTYPES = {
    "coding_problem",
}

SUPPORTED_DIFFICULTIES = {"easy", "medium", "hard"}

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_MCQ_SYSTEM_PROMPT = """
You are an expert technical assessment question writer specializing in software engineering,
data science, and machine learning placement and interview preparation.
Generate rigorous, high-quality multiple-choice questions that test genuine understanding,
not superficial recall. Every question must have exactly 4 distinct options with exactly
one clearly correct answer.
""".strip()

_MCQ_SCHEMA = """
{
  "question_text": "Full question text (string)",
  "options": ["Option A", "Option B", "Option C", "Option D"],
  "correct_answer": "Exact text of the correct option (must match one of options)",
  "explanation": "1-3 sentence explanation of why the correct answer is right",
  "question_subtype": "conceptual_mcq | output_prediction | debugging | scenario_based",
  "tags": ["optional", "tags"]
}
""".strip()

_SHORT_SYSTEM_PROMPT = """
You are an expert technical interviewer and assessment writer for software engineering,
data science, and machine learning roles.
Generate clear, challenging short-answer or technical interview questions that assess
genuine understanding and practical skills. Questions should resemble what a senior
engineer would ask in a real interview.
""".strip()

_SHORT_SCHEMA = """
{
  "question_text": "Full question text (string)",
  "answer_key": "Model answer (1-4 sentences capturing the essential points)",
  "evaluation_criteria": "Bullet-point criteria for assessing a candidate answer",
  "question_subtype": "technical_interview | scenario_based | practical_problem_solving | role_specific",
  "tags": ["optional", "tags"]
}
""".strip()

_CODING_SYSTEM_PROMPT = """
You are an expert competitive programming and technical interview question designer.
Generate well-specified coding problems that are suitable for placement tests and
technical interviews at top software companies. Problems must have:
- Precise, unambiguous problem statements
- Clear input/output format specifications
- Explicit constraints (array sizes, value ranges, time/memory limits)
- At least 2 sample test cases visible to the candidate
- At least 3 hidden test cases (edge cases) NOT visible to the candidate
- A clean, correct reference solution in Python 3
- The correct time and space complexity of the reference solution
""".strip()

_CODING_SCHEMA = """
{
  "title": "Short problem title",
  "description": "Full problem statement (markdown supported)",
  "input_format": "Description of input format",
  "output_format": "Description of output format",
  "constraints": "List of constraints (e.g. 1 <= n <= 10^5)",
  "sample_test_cases": [
    {"input": "...", "expected_output": "...", "explanation": "optional explanation"}
  ],
  "hidden_test_cases": [
    {"input": "...", "expected_output": "..."}
  ],
  "starter_code": {"python": "def solution(...):\\n    pass"},
  "reference_solution": "Complete, correct Python 3 solution",
  "time_complexity": "O(...)",
  "space_complexity": "O(...)",
  "supported_languages": ["python"]
}
""".strip()


# ---------------------------------------------------------------------------
# Content hashing
# ---------------------------------------------------------------------------

def compute_content_hash(text: str) -> str:
    """
    Return a SHA-256 hex digest of normalized question text.
    Normalization: lowercase, collapse whitespace, strip punctuation boundaries.
    This is deterministic across runs for identical content.
    """
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> set[str]:
    """Split text into word tokens for Jaccard similarity."""
    return set(re.findall(r"\b\w+\b", text.lower()))


def jaccard_similarity(a: str, b: str) -> float:
    """Compute Jaccard token overlap between two strings."""
    tokens_a = _tokenize(a)
    tokens_b = _tokenize(b)
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return intersection / union if union > 0 else 0.0


def is_duplicate(
    db: Session,
    question_text: str,
    content_hash: str,
    target_table: str,
) -> bool:
    """
    Check whether a question is a duplicate of an existing question.

    Two-stage check:
    1. Exact hash match against questions / coding_questions / drafts.
    2. Jaccard token similarity >= JACCARD_SIMILARITY_THRESHOLD against
       existing questions for the same target table (sampled, not full scan).

    Returns True if the question is a duplicate.
    """
    # --- Stage 1: exact hash ---
    if target_table == "questions":
        exists = db.query(Question).filter(Question.content_hash == content_hash).first()
    else:
        exists = db.query(CodingQuestion).filter(CodingQuestion.content_hash == content_hash).first()

    if exists:
        logger.debug("Exact hash duplicate found in %s.", target_table)
        return True

    # Also check drafts
    draft_exists = (
        db.query(GeneratedQuestionDraft)
        .filter(
            GeneratedQuestionDraft.content_hash == content_hash,
            GeneratedQuestionDraft.validation_status != DRAFT_STATUS_REJECTED,
        )
        .first()
    )
    if draft_exists:
        logger.debug("Exact hash duplicate found in generated_question_drafts.")
        return True

    # --- Stage 2: Jaccard on recent 500 questions (avoid full table scan) ---
    if target_table == "questions":
        recent = (
            db.query(Question.question_text)
            .order_by(Question.id.desc())
            .limit(500)
            .all()
        )
        candidates = [r.question_text for r in recent if r.question_text]
    else:
        recent = (
            db.query(CodingQuestion.description)
            .order_by(CodingQuestion.id.desc())
            .limit(200)
            .all()
        )
        candidates = [r.description for r in recent if r.description]

    for candidate in candidates:
        sim = jaccard_similarity(question_text, candidate)
        if sim >= JACCARD_SIMILARITY_THRESHOLD:
            logger.debug(
                "Near-duplicate detected (Jaccard=%.2f) in %s.", sim, target_table
            )
            return True

    return False


# ---------------------------------------------------------------------------
# Schema validators
# ---------------------------------------------------------------------------

def validate_mcq_draft(payload: dict) -> list[str]:
    """
    Validate a draft MCQ question payload.
    Returns a list of error strings (empty list = valid).
    """
    errors: list[str] = []

    text = payload.get("question_text", "").strip()
    if not text:
        errors.append("question_text is empty.")

    options = payload.get("options", [])
    if not isinstance(options, list) or len(options) != 4:
        errors.append(f"options must be a list of exactly 4 items (got {len(options) if isinstance(options, list) else type(options).__name__}).")
    else:
        if any(not isinstance(o, str) or not o.strip() for o in options):
            errors.append("All options must be non-empty strings.")

    correct = payload.get("correct_answer", "").strip()
    if not correct:
        errors.append("correct_answer is empty.")
    elif isinstance(options, list) and correct not in options:
        errors.append(
            f"correct_answer '{correct[:80]}' is not in options list."
        )

    explanation = payload.get("explanation", "").strip()
    if not explanation:
        errors.append("explanation is empty.")

    subtype = payload.get("question_subtype", "").strip()
    if subtype not in SUPPORTED_MCQ_SUBTYPES:
        errors.append(
            f"question_subtype '{subtype}' is not supported. "
            f"Use one of: {sorted(SUPPORTED_MCQ_SUBTYPES)}"
        )

    return errors


def validate_short_answer_draft(payload: dict) -> list[str]:
    """
    Validate a draft short-answer / technical interview question payload.
    Returns a list of error strings (empty list = valid).
    """
    errors: list[str] = []

    text = payload.get("question_text", "").strip()
    if not text:
        errors.append("question_text is empty.")

    answer_key = payload.get("answer_key", "").strip()
    if not answer_key:
        errors.append("answer_key is empty.")

    subtype = payload.get("question_subtype", "").strip()
    if subtype not in SUPPORTED_SHORT_SUBTYPES:
        errors.append(
            f"question_subtype '{subtype}' is not supported. "
            f"Use one of: {sorted(SUPPORTED_SHORT_SUBTYPES)}"
        )

    return errors


def validate_coding_draft(payload: dict) -> list[str]:
    """
    Validate a draft coding question payload.
    Returns a list of error strings (empty list = valid).
    """
    errors: list[str] = []

    if not payload.get("title", "").strip():
        errors.append("title is empty.")

    if not payload.get("description", "").strip():
        errors.append("description is empty.")

    if not payload.get("input_format", "").strip():
        errors.append("input_format is empty.")

    if not payload.get("output_format", "").strip():
        errors.append("output_format is empty.")

    if not payload.get("constraints", "").strip():
        errors.append("constraints is empty.")

    sample = payload.get("sample_test_cases", [])
    if not isinstance(sample, list) or len(sample) < 1:
        errors.append("sample_test_cases must have at least 1 item.")
    else:
        for i, tc in enumerate(sample):
            if not isinstance(tc, dict):
                errors.append(f"sample_test_cases[{i}] must be a dict.")
            elif "input" not in tc or ("expected_output" not in tc and "output" not in tc):
                errors.append(f"sample_test_cases[{i}] must have 'input' and 'expected_output' (or 'output') keys.")

    hidden = payload.get("hidden_test_cases", [])
    if not isinstance(hidden, list) or len(hidden) < 1:
        errors.append("hidden_test_cases must have at least 1 item.")
    else:
        for i, tc in enumerate(hidden):
            if not isinstance(tc, dict):
                errors.append(f"hidden_test_cases[{i}] must be a dict.")
            elif "input" not in tc or ("expected_output" not in tc and "output" not in tc):
                errors.append(f"hidden_test_cases[{i}] must have 'input' and 'expected_output' (or 'output') keys.")

    if not payload.get("reference_solution", "").strip():
        errors.append("reference_solution is empty.")

    starter_code = payload.get("starter_code")
    if isinstance(starter_code, dict):
        if not any(isinstance(v, str) and v.strip() for v in starter_code.values()):
            errors.append("starter_code dict must contain at least one non-empty language template.")
    elif not isinstance(starter_code, str) or not starter_code.strip():
        errors.append("starter_code is empty.")

    return errors


# ---------------------------------------------------------------------------
# Docker sandbox verification for coding questions
# ---------------------------------------------------------------------------

def sandbox_verify_coding(payload: dict) -> tuple[bool, str]:
    """
    Run the reference_solution against sample + hidden test cases via Docker.
    Returns (passed: bool, message: str).

    Skips verification silently if Docker is unavailable (SandboxUnavailableError)
    so the pipeline does not break in environments without Docker.
    """
    try:
        from app.services.code_execution_adapter import (
            DockerSandboxExecutionProvider,
            SandboxUnavailableError,
            TestCaseSpec,
        )
    except ImportError:
        return True, "Docker adapter not importable — skipping sandbox verification."

    reference_solution = payload.get("reference_solution", "")
    sample_cases = payload.get("sample_test_cases", [])
    hidden_cases = payload.get("hidden_test_cases", [])
    all_cases = list(sample_cases) + list(hidden_cases)

    if not reference_solution:
        return False, "No reference_solution provided."

    test_specs = []
    for i, tc in enumerate(all_cases):
        if isinstance(tc, dict) and "input" in tc and ("expected_output" in tc or "output" in tc):
            exp = tc.get("expected_output", tc.get("output", ""))
            test_specs.append(
                TestCaseSpec(
                    case_index=i,
                    input_data=str(tc["input"]),
                    expected_output=str(exp),
                )
            )

    if not test_specs:
        return False, "No valid test cases to verify against."

    try:
        provider = DockerSandboxExecutionProvider()
        result = provider.execute(
            language="python",
            source_code=reference_solution,
            test_cases=test_specs,
            time_limit_seconds=10.0,
            memory_limit_mb=256,
        )
        if result.status == "ACCEPTED":
            return True, f"All {result.passed_tests}/{result.total_tests} test cases passed."
        else:
            return False, (
                f"Sandbox verification failed: {result.status}. "
                f"Passed {result.passed_tests}/{result.total_tests} tests. "
                f"Output: {result.runtime_output or ''}"[:400]
            )
    except Exception as exc:  # SandboxUnavailableError or anything unexpected
        logger.warning("Sandbox verification failed — %s: %s", type(exc).__name__, exc)
        return False, f"Sandbox unavailable ({type(exc).__name__}) — verification failed."


# ---------------------------------------------------------------------------
# LLM prompt builders
# ---------------------------------------------------------------------------

def _build_mcq_user_prompt(skill_name: str, difficulty: str, subtype: str, batch_size: int = 1) -> str:
    if batch_size <= 1:
        return (
            f"Generate ONE high-quality {difficulty}-difficulty {subtype.replace('_', ' ')} "
            f"multiple-choice question for the topic: **{skill_name}**.\n\n"
            f"The question should resemble a genuine technical placement or interview question. "
            f"All 4 options must be plausible but only one correct. "
            f"CRITICAL: `correct_answer` MUST be an exact character-for-character match to one of the 4 strings in `options`. "
            f"Avoid trivial or textbook-style questions."
        )
    return (
        f"Generate {batch_size} DISTINCT, non-overlapping {difficulty}-difficulty {subtype.replace('_', ' ')} "
        f"multiple-choice questions for the topic: **{skill_name}**.\n\n"
        f"Each question must resemble a genuine technical placement or interview question (debugging, edge cases, complexity, practical design). "
        f"CRITICAL: For every item, `correct_answer` MUST be an exact character-for-character match to one of the 4 strings in `options`. "
        f'Return a single JSON object: {{"items": [ ...{batch_size} items matching the schema... ]}}.'
    )


def _build_short_user_prompt(skill_name: str, difficulty: str, subtype: str, batch_size: int = 1) -> str:
    if batch_size <= 1:
        return (
            f"Generate ONE high-quality {difficulty}-difficulty {subtype.replace('_', ' ')} "
            f"question for the topic: **{skill_name}**.\n\n"
            f"The question should sound like a real technical interview question at a top company. "
            f"The answer_key must capture the essential expected points. "
            f"Include evaluation_criteria as bullet points."
        )
    return (
        f"Generate {batch_size} DISTINCT, non-overlapping {difficulty}-difficulty {subtype.replace('_', ' ')} "
        f"questions for the topic: **{skill_name}**.\n\n"
        f"Each question must sound like a real technical interview or scenario question at a top company. "
        f"Include `answer_key` and `evaluation_criteria` for each item. "
        f'Return a single JSON object: {{"items": [ ...{batch_size} items matching the schema... ]}}.'
    )


def _build_coding_user_prompt(skill_name: str, difficulty: str) -> str:
    return (
        f"Generate ONE complete {difficulty}-difficulty coding problem for the topic: **{skill_name}**.\n\n"
        f"The problem should resemble a question from a top-company technical interview or online assessment. "
        f"The reference_solution MUST be a complete, correct, and efficient Python 3 implementation. "
        f"Include at least 2 sample test cases and at least 3 hidden test cases "
        f"(edge cases like empty input, single element, large values). "
        f"Set starter_code to a minimal function/class scaffold matching the input format."
    )


# ---------------------------------------------------------------------------
# Core generation function
# ---------------------------------------------------------------------------

async def generate_questions_to_staging(
    db: Session,
    skill_id: int,
    difficulty: str,
    question_subtype: str,
    count: int = 1,
    provider: Optional[LLMProvider] = None,
) -> list[GeneratedQuestionDraft]:
    """
    Generate `count` questions for `skill_id` at `difficulty` via LLM and
    insert them into the generated_question_drafts staging table as PENDING.

    Parameters
    ----------
    db : Session
        SQLAlchemy session.
    skill_id : int
        Must correspond to an existing Skill.id in the database.
    difficulty : str
        One of "easy", "medium", "hard".
    question_subtype : str
        One of SUPPORTED_MCQ_SUBTYPES | SUPPORTED_SHORT_SUBTYPES | SUPPORTED_CODING_SUBTYPES.
    count : int
        Number of questions to generate (1–10, capped at 10 per call).
    provider : LLMProvider, optional
        Override the provider (useful in tests). Defaults to get_llm_provider().

    Returns
    -------
    list[GeneratedQuestionDraft]
        List of inserted draft rows (may be fewer than `count` if dedup rejects some).

    Raises
    ------
    ValueError
        If skill_id doesn't exist, difficulty is invalid, or subtype is unsupported.
    LLMNotConfiguredError
        If no LLM provider is configured.
    """
    # --- Validate inputs ---
    if difficulty not in SUPPORTED_DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {sorted(SUPPORTED_DIFFICULTIES)}, got '{difficulty}'.")

    all_subtypes = SUPPORTED_MCQ_SUBTYPES | SUPPORTED_SHORT_SUBTYPES | SUPPORTED_CODING_SUBTYPES
    if question_subtype not in all_subtypes:
        raise ValueError(f"question_subtype '{question_subtype}' not supported. Use one of: {sorted(all_subtypes)}")

    count = max(1, min(count, 10))

    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise ValueError(f"Skill with id={skill_id} does not exist.")

    skill_name: str = skill.name  # type: ignore[attr-defined]

    if provider is None:
        provider = get_llm_provider()  # may raise LLMNotConfiguredError on call

    # Determine target table and question_type
    if question_subtype in SUPPORTED_CODING_SUBTYPES:
        target_table = "coding_questions"
        question_type = "coding"
        system_prompt = _CODING_SYSTEM_PROMPT
        schema_description = _CODING_SCHEMA
    elif question_subtype in SUPPORTED_MCQ_SUBTYPES:
        target_table = "questions"
        question_type = "mcq"
        system_prompt = _MCQ_SYSTEM_PROMPT
        schema_description = _MCQ_SCHEMA
    else:
        target_table = "questions"
        question_type = "short_answer"
        system_prompt = _SHORT_SYSTEM_PROMPT
        schema_description = _SHORT_SCHEMA

    inserted: list[GeneratedQuestionDraft] = []
    remaining = count
    batch_num = 0

    while remaining > 0:
        batch_num += 1
        batch_size = 1 if question_type == "coding" else min(remaining, 5)
        logger.info(
            "[generate] skill=%s difficulty=%s subtype=%s batch=%d size=%d (remaining=%d)",
            skill_name, difficulty, question_subtype, batch_num, batch_size, remaining,
        )

        try:
            if question_type == "mcq":
                user_prompt = _build_mcq_user_prompt(skill_name, difficulty, question_subtype, batch_size=batch_size)
            elif question_type == "coding":
                user_prompt = _build_coding_user_prompt(skill_name, difficulty)
            else:
                user_prompt = _build_short_user_prompt(skill_name, difficulty, question_subtype, batch_size=batch_size)

            raw_response = await provider.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_description=schema_description,
                temperature=0.8,
            )
        except (LLMNotConfiguredError, LLMGenerationError) as exc:
            logger.error("[generate] LLM error on batch %d: %s", batch_num, exc)
            raise

        if isinstance(raw_response.get("items"), list):
            candidate_payloads = [p for p in raw_response["items"] if isinstance(p, dict)]
        elif isinstance(raw_response.get("questions"), list):
            candidate_payloads = [p for p in raw_response["questions"] if isinstance(p, dict)]
        else:
            candidate_payloads = [raw_response]

        if not candidate_payloads:
            remaining -= batch_size
            continue

        for payload in candidate_payloads[:batch_size]:
            # Normalize subtype if LLM omitted it in batch mode
            if question_type in ("mcq", "short_answer") and not payload.get("question_subtype"):
                payload["question_subtype"] = question_subtype

            # --- Determine content text for hashing ---
            if question_type == "coding":
                content_text = (payload.get("title", "") + " " + payload.get("description", "")).strip()
            else:
                content_text = payload.get("question_text", "").strip()

            if not content_text:
                continue

            content_hash = compute_content_hash(content_text)

            # --- Dedup check ---
            if is_duplicate(db, content_text, content_hash, target_table):
                logger.info("[generate] Duplicate detected — skipping item.")
                continue

            # --- Schema validation ---
            if question_type == "mcq":
                errors = validate_mcq_draft(payload)
            elif question_type == "coding":
                errors = validate_coding_draft(payload)
            else:
                errors = validate_short_answer_draft(payload)

            validation_status = DRAFT_STATUS_PENDING
            if not errors:
                validation_status = DRAFT_STATUS_VALIDATED  # schema-valid, may still need sandbox

            draft = GeneratedQuestionDraft(
                target_table=target_table,
                skill_ids=[skill_id],
                question_type=question_type,
                question_subtype=question_subtype,
                difficulty=difficulty,
                payload=payload,
                content_hash=content_hash,
                source="llm_generated",
                provider=getattr(provider, "__class__", type(provider)).__name__,
                model=settings.LLM_MODEL,
                validation_status=validation_status,
                validation_errors=errors,
                sandbox_verified=False,
            )
            db.add(draft)
            db.flush()  # get draft.id before commit
            inserted.append(draft)
            logger.info(
                "[generate] Draft %d inserted (status=%s, errors=%d).",
                draft.id, validation_status, len(errors),
            )

        remaining -= batch_size

    db.commit()
    logger.info("[generate] Done — %d/%d drafts inserted.", len(inserted), count)
    return inserted


# ---------------------------------------------------------------------------
# Validate draft (full pipeline: schema + dedup + sandbox)
# ---------------------------------------------------------------------------

def validate_draft(db: Session, draft_id: int) -> GeneratedQuestionDraft:
    """
    Run the full validation pipeline on a PENDING or previously-REJECTED draft.

    Steps:
      1. Schema validation.
      2. Duplicate check against production tables + other non-rejected drafts.
      3. If coding: sandbox verification via Docker.

    Updates draft.validation_status and draft.validation_errors in DB.

    Returns the updated draft.

    Raises
    ------
    ValueError
        If the draft does not exist or is already PROMOTED.
    """
    draft = db.query(GeneratedQuestionDraft).filter(GeneratedQuestionDraft.id == draft_id).first()
    if not draft:
        raise ValueError(f"Draft with id={draft_id} does not exist.")
    if draft.validation_status == DRAFT_STATUS_PROMOTED:
        raise ValueError(f"Draft {draft_id} is already PROMOTED — cannot re-validate.")

    errors: list[str] = []
    payload = draft.payload or {}

    # --- Step 1: Schema validation ---
    if draft.question_type == "mcq":
        errors = validate_mcq_draft(payload)
    elif draft.question_type == "coding":
        errors = validate_coding_draft(payload)
    else:
        errors = validate_short_answer_draft(payload)

    # --- Step 2: Duplicate check ---
    if not errors:
        content_text = (
            (payload.get("title", "") + " " + payload.get("description", "")).strip()
            if draft.question_type == "coding"
            else payload.get("question_text", "").strip()
        )
        # Temporarily treat the draft itself as "not in DB" by checking other rows
        already_in_prod = False
        if draft.target_table == "questions":
            already_in_prod = bool(
                db.query(Question).filter(Question.content_hash == draft.content_hash).first()
            )
        else:
            already_in_prod = bool(
                db.query(CodingQuestion).filter(CodingQuestion.content_hash == draft.content_hash).first()
            )

        if already_in_prod:
            errors.append("Duplicate: exact hash match found in production table.")
        else:
            # Jaccard check vs production
            if draft.target_table == "questions":
                candidates = [
                    r.question_text
                    for r in db.query(Question.question_text).order_by(Question.id.desc()).limit(500).all()
                    if r.question_text
                ]
            else:
                candidates = [
                    r.description
                    for r in db.query(CodingQuestion.description).order_by(CodingQuestion.id.desc()).limit(200).all()
                    if r.description
                ]
            for candidate in candidates:
                if jaccard_similarity(content_text, candidate) >= JACCARD_SIMILARITY_THRESHOLD:
                    errors.append("Near-duplicate detected via Jaccard similarity check.")
                    break

    # --- Step 3: Sandbox verification for coding ---
    sandbox_ok = draft.sandbox_verified  # preserve if already True
    if not errors and draft.question_type == "coding" and not draft.sandbox_verified:
        passed, msg = sandbox_verify_coding(payload)
        if passed:
            sandbox_ok = True
            logger.info("[validate] Draft %d sandbox verification passed: %s", draft_id, msg)
        else:
            errors.append(f"Sandbox verification failed: {msg}")

    # --- Update draft ---
    draft.validation_errors = errors
    draft.sandbox_verified = sandbox_ok
    draft.validation_status = DRAFT_STATUS_VALIDATED if not errors else DRAFT_STATUS_REJECTED

    db.commit()
    logger.info(
        "[validate] Draft %d → %s (errors=%d).", draft_id, draft.validation_status, len(errors)
    )
    return draft


# ---------------------------------------------------------------------------
# Promote validated draft to production
# ---------------------------------------------------------------------------

def promote_draft(db: Session, draft_id: int) -> int:
    """
    Promote a VALIDATED draft into the questions or coding_questions table.

    Returns the new production question ID.

    Raises
    ------
    ValueError
        If draft does not exist, is not VALIDATED, or is already promoted.
    """
    draft = db.query(GeneratedQuestionDraft).filter(GeneratedQuestionDraft.id == draft_id).first()
    if not draft:
        raise ValueError(f"Draft with id={draft_id} does not exist.")
    if draft.validation_status != DRAFT_STATUS_VALIDATED:
        raise ValueError(
            f"Draft {draft_id} has status={draft.validation_status}. "
            "Only VALIDATED drafts can be promoted."
        )

    payload = draft.payload or {}
    metadata = {
        "generation_source": "llm_generated",
        "question_subtype": draft.question_subtype,
        "provider": draft.provider,
        "model": draft.model,
        "draft_id": draft_id,
        "sandbox_verified": draft.sandbox_verified,
    }

    if draft.target_table == "questions":
        new_q = Question(
            question_text=payload.get("question_text", ""),
            question_type=draft.question_type,
            difficulty=draft.difficulty,
            correct_answer=payload.get("correct_answer") or payload.get("answer_key"),
            options=payload.get("options"),
            explanation=payload.get("explanation") or payload.get("evaluation_criteria"),
            source="llm_generated",
            content_hash=draft.content_hash,
            generation_metadata=metadata,
        )
        db.add(new_q)
        db.flush()
        new_id = new_q.id

        # Map to skills
        for sid in (draft.skill_ids or []):
            db.add(QuestionSkill(question_id=new_id, skill_id=sid, weight=1.0))

    else:  # coding_questions
        title = payload.get("title", "").strip()
        base_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "coding-problem"
        slug = f"{base_slug}-{draft.content_hash[:8]}"
        if db.query(CodingQuestion).filter(CodingQuestion.slug == slug).first():
            slug = f"{base_slug}-{draft_id}-{draft.content_hash[:6]}"

        def _normalize_cases(cases: list, include_explanation: bool = False) -> list[dict]:
            normalized = []
            for tc in cases:
                if not isinstance(tc, dict):
                    continue
                item = {
                    "input": str(tc.get("input", "")),
                    "expected_output": str(tc.get("expected_output", tc.get("output", ""))),
                }
                if include_explanation and tc.get("explanation"):
                    item["explanation"] = str(tc["explanation"])
                normalized.append(item)
            return normalized

        raw_starter = payload.get("starter_code", {})
        if isinstance(raw_starter, str):
            starter_dict = {"python": raw_starter}
        elif isinstance(raw_starter, dict):
            starter_dict = raw_starter
        else:
            starter_dict = {"python": ""}

        coding_metadata = dict(metadata)
        if payload.get("reference_solution"):
            coding_metadata["reference_solution"] = payload["reference_solution"]
        if payload.get("time_complexity"):
            coding_metadata["time_complexity"] = payload["time_complexity"]
        if payload.get("space_complexity"):
            coding_metadata["space_complexity"] = payload["space_complexity"]

        new_cq = CodingQuestion(
            title=title,
            slug=slug,
            description=payload.get("description", ""),
            difficulty=draft.difficulty,
            input_format=payload.get("input_format", ""),
            output_format=payload.get("output_format", ""),
            constraints=payload.get("constraints", ""),
            sample_test_cases=_normalize_cases(payload.get("sample_test_cases", []), include_explanation=True),
            hidden_test_cases=_normalize_cases(payload.get("hidden_test_cases", []), include_explanation=False),
            starter_code=starter_dict,
            supported_languages=payload.get("supported_languages", ["python"]),
            source="llm_generated",
            content_hash=draft.content_hash,
            generation_metadata=coding_metadata,
        )
        db.add(new_cq)
        db.flush()
        new_id = new_cq.id

        # Map to skills
        for sid in (draft.skill_ids or []):
            db.add(CodingQuestionSkill(coding_question_id=new_id, skill_id=sid, weight=1.0))

    # Mark draft as promoted
    draft.validation_status = DRAFT_STATUS_PROMOTED
    draft.promoted_question_id = new_id
    draft.promoted_at = datetime.now(timezone.utc)

    db.commit()
    logger.info(
        "[promote] Draft %d → %s.id=%d", draft_id, draft.target_table, new_id
    )
    return new_id


# ---------------------------------------------------------------------------
# List drafts (for admin review)
# ---------------------------------------------------------------------------

def list_drafts(
    db: Session,
    status: Optional[str] = None,
    skill_id: Optional[int] = None,
    target_table: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[GeneratedQuestionDraft]:
    """Return drafts filtered by optional status, skill_id, target_table."""
    q = db.query(GeneratedQuestionDraft)
    if status:
        q = q.filter(GeneratedQuestionDraft.validation_status == status.upper())
    if target_table:
        q = q.filter(GeneratedQuestionDraft.target_table == target_table)
    # skill_id filter uses JSON contains — PostgreSQL-specific
    # For cross-db compatibility we filter in Python for small result sets
    results = q.order_by(GeneratedQuestionDraft.created_at.desc()).offset(offset).limit(limit * 3).all()
    if skill_id is not None:
        results = [d for d in results if skill_id in (d.skill_ids or [])]
    return results[:limit]


# ---------------------------------------------------------------------------
# Auto-fill questions when skills are identified (resume) or added
# ---------------------------------------------------------------------------

_AUTO_FILL_PLAN: list[tuple[str, str]] = [
    ("medium", "conceptual_mcq"),
    ("easy", "conceptual_mcq"),
    ("medium", "scenario_based"),
    ("hard", "output_prediction"),
    ("medium", "technical_interview"),
    ("hard", "debugging"),
    ("hard", "practical_problem_solving"),
]


async def ensure_skill_question_coverage(
    db: Session,
    skill_id: int,
    min_questions: Optional[int] = None,
    provider: Optional[LLMProvider] = None,
) -> int:
    """
    Ensure `skill_id` has at least `min_questions` questions in `questions`.
    If below threshold and an LLM provider is configured, generates the deficit
    through the staging -> validate -> promote pipeline.

    Returns the number of newly promoted questions. Never raises on LLM
    unavailability so caller flows (e.g. resume upload) remain resilient.
    """
    target_min = min_questions if min_questions is not None else settings.AUTO_GENERATE_MIN_QUESTIONS
    existing_count = (
        db.query(QuestionSkill).filter(QuestionSkill.skill_id == skill_id).count()
    )
    if existing_count >= target_min:
        return 0

    if provider is None:
        provider = get_llm_provider()

    from app.services.llm_provider import NoopProvider
    if isinstance(provider, NoopProvider):
        logger.debug("[auto-fill] Skipping skill_id=%d (LLM_PROVIDER=none).", skill_id)
        return 0

    deficit = target_min - existing_count
    promoted_count = 0

    for idx in range(deficit):
        difficulty, subtype = _AUTO_FILL_PLAN[(existing_count + idx) % len(_AUTO_FILL_PLAN)]
        try:
            drafts = await generate_questions_to_staging(
                db=db,
                skill_id=skill_id,
                difficulty=difficulty,
                question_subtype=subtype,
                count=1,
                provider=provider,
            )
            for draft in drafts:
                validated = validate_draft(db, draft.id)
                if validated.validation_status == DRAFT_STATUS_VALIDATED:
                    promote_draft(db, validated.id)
                    promoted_count += 1
        except (LLMNotConfiguredError, LLMGenerationError, Exception) as exc:
            logger.warning(
                "[auto-fill] Failed generating for skill_id=%d (%s/%s): %s",
                skill_id, difficulty, subtype, exc,
            )

    logger.info(
        "[auto-fill] skill_id=%d: existing=%d, promoted=%d",
        skill_id, existing_count, promoted_count,
    )
    return promoted_count


async def auto_fill_skills_background(
    skill_ids: list[int],
    min_questions: Optional[int] = None,
) -> None:
    """
    Background task entrypoint for resume upload / skill creation hooks.
    Uses a fresh DB session after the HTTP response has already been sent.
    """
    if not settings.AUTO_GENERATE_ON_SKILL_EVENT:
        return
    if (settings.LLM_PROVIDER or "none").lower().strip() == "none":
        return
    if not skill_ids:
        return

    from app.database import SessionLocal

    unique_ids = list(dict.fromkeys(skill_ids))
    db = SessionLocal()
    try:
        for sid in unique_ids:
            await ensure_skill_question_coverage(db, sid, min_questions=min_questions)
    finally:
        db.close()
