"""
Tests for Phase 17: LLM-assisted question generation pipeline,
staging/validation workflow, duplicate detection, and admin routes.
"""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from app.models.coding import CodingQuestion, CodingQuestionSkill
from app.models.question import Question
from app.models.question_generation import (
    DRAFT_STATUS_PENDING,
    DRAFT_STATUS_PROMOTED,
    DRAFT_STATUS_REJECTED,
    DRAFT_STATUS_VALIDATED,
    GeneratedQuestionDraft,
)
from app.models.question_skill import QuestionSkill
from app.models.skill import Skill
from app.services.llm_provider import (
    LLMNotConfiguredError,
    LLMProvider,
    NoopProvider,
    get_llm_provider,
)
from app.services.question_generation_service import (
    compute_content_hash,
    ensure_skill_question_coverage,
    generate_questions_to_staging,
    is_duplicate,
    jaccard_similarity,
    promote_draft,
    sandbox_verify_coding,
    validate_coding_draft,
    validate_draft,
    validate_mcq_draft,
    validate_short_answer_draft,
)


class _MockLLMProvider(LLMProvider):
    def __init__(self, payloads: list[dict]):
        self._payloads = list(payloads)
        self._idx = 0

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict:
        item = self._payloads[self._idx % len(self._payloads)]
        self._idx += 1
        return item


def _seed_skill(pg_db, name: str = "Python", category: str = "Programming") -> Skill:
    skill = Skill(name=name, category=category)
    pg_db.add(skill)
    pg_db.commit()
    pg_db.refresh(skill)
    return skill


# ---------------------------------------------------------------------------
# Unit tests (no DB required)
# ---------------------------------------------------------------------------

def test_compute_content_hash_deterministic():
    h1 = compute_content_hash("What is   Python's GIL?")
    h2 = compute_content_hash("  what is python's gil? ")
    assert h1 == h2
    assert len(h1) == 64


def test_jaccard_similarity():
    assert jaccard_similarity("binary search tree traversal", "binary search tree traversal") == 1.0
    assert jaccard_similarity("hash table collision", "convolutional neural network") == 0.0


def test_validate_mcq_draft_valid_and_invalid():
    valid = {
        "question_text": "What is the time complexity of dictionary lookup in Python?",
        "options": ["O(1) average", "O(log n)", "O(n)", "O(n log n)"],
        "correct_answer": "O(1) average",
        "explanation": "Python dicts are hash tables with O(1) average-case lookup.",
        "question_subtype": "conceptual_mcq",
    }
    assert validate_mcq_draft(valid) == []

    bad = dict(valid, options=["Only A", "Only B"], correct_answer="Missing")
    errors = validate_mcq_draft(bad)
    assert len(errors) >= 2


def test_validate_short_answer_draft():
    valid = {
        "question_text": "Explain how Python's garbage collector handles reference cycles.",
        "answer_key": "Reference counting frees acyclic objects; cyclic GC detects unreachable cycles.",
        "evaluation_criteria": "- Mentions reference counting\n- Mentions cyclic GC",
        "question_subtype": "technical_interview",
    }
    assert validate_short_answer_draft(valid) == []

    invalid = {"question_text": "", "answer_key": "", "question_subtype": "unknown"}
    assert len(validate_short_answer_draft(invalid)) == 3


def test_validate_coding_draft():
    valid = {
        "title": "Two Sum",
        "description": "Find two indices summing to target.",
        "input_format": "Line 1: n, target; Line 2: n ints",
        "output_format": "Two space-separated indices",
        "constraints": "2 <= n <= 10^5",
        "sample_test_cases": [{"input": "4 9\n2 7 11 15", "expected_output": "0 1"}],
        "hidden_test_cases": [{"input": "2 6\n3 3", "expected_output": "0 1"}],
        "starter_code": {"python": "def solve():\n    pass"},
        "reference_solution": "print('0 1')",
    }
    assert validate_coding_draft(valid) == []

    bad = {"title": "", "description": ""}
    assert len(validate_coding_draft(bad)) >= 5


def test_noop_provider_fallback():
    with patch("app.services.llm_provider.settings.LLM_PROVIDER", "none"):
        provider = get_llm_provider()
        assert isinstance(provider, NoopProvider)
        with pytest.raises(LLMNotConfiguredError):
            asyncio.run(provider.generate_json("sys", "user"))


# ---------------------------------------------------------------------------
# Integration tests (isolated PostgreSQL test DB)
# ---------------------------------------------------------------------------

def test_generate_validate_promote_mcq(pg_db):
    skill = _seed_skill(pg_db)
    mcq_payload = {
        "question_text": "Which Python data structure preserves insertion order as of Python 3.7+?",
        "options": ["dict", "set", "frozenset", "heapq"],
        "correct_answer": "dict",
        "explanation": "Since Python 3.7, dict preserves insertion order as a language guarantee.",
        "question_subtype": "conceptual_mcq",
    }
    mock_provider = _MockLLMProvider([mcq_payload, mcq_payload])  # 2nd is duplicate

    drafts = asyncio.run(
        generate_questions_to_staging(
            db=pg_db,
            skill_id=skill.id,
            difficulty="medium",
            question_subtype="conceptual_mcq",
            count=2,
            provider=mock_provider,
        )
    )
    # 2nd duplicate must be skipped
    assert len(drafts) == 1
    draft = drafts[0]
    assert draft.validation_status == DRAFT_STATUS_VALIDATED

    # Re-validate via validate_draft
    draft = validate_draft(pg_db, draft.id)
    assert draft.validation_status == DRAFT_STATUS_VALIDATED

    # Promote to production
    prod_id = promote_draft(pg_db, draft.id)
    assert prod_id > 0

    prod_q = pg_db.query(Question).filter(Question.id == prod_id).first()
    assert prod_q is not None
    assert prod_q.source == "llm_generated"
    assert prod_q.correct_answer == "dict"

    qs = pg_db.query(QuestionSkill).filter(QuestionSkill.question_id == prod_id).first()
    assert qs is not None and qs.skill_id == skill.id

    pg_db.refresh(draft)
    assert draft.validation_status == DRAFT_STATUS_PROMOTED
    assert draft.promoted_question_id == prod_id


def test_promote_rejects_unvalidated_draft(pg_db):
    skill = _seed_skill(pg_db)
    draft = GeneratedQuestionDraft(
        target_table="questions",
        skill_ids=[skill.id],
        question_type="mcq",
        question_subtype="conceptual_mcq",
        difficulty="easy",
        payload={"question_text": "Incomplete"},
        content_hash=compute_content_hash("Incomplete"),
        validation_status=DRAFT_STATUS_PENDING,
        validation_errors=["options missing"],
    )
    pg_db.add(draft)
    pg_db.commit()

    with pytest.raises(ValueError, match="Only VALIDATED drafts can be promoted"):
        promote_draft(pg_db, draft.id)

    # Running validate_draft marks it REJECTED
    updated = validate_draft(pg_db, draft.id)
    assert updated.validation_status == DRAFT_STATUS_REJECTED


def test_coding_draft_validate_and_promote_with_mock_sandbox(pg_db):
    skill = _seed_skill(pg_db, name="Arrays", category="DSA")
    coding_payload = {
        "title": "Max Pair Sum",
        "description": "Given an array of integers, find the maximum sum of any two elements.",
        "input_format": "Space-separated integers",
        "output_format": "Single integer",
        "constraints": "2 <= n <= 10^5",
        "sample_test_cases": [{"input": "1 2 3 4", "expected_output": "7"}],
        "hidden_test_cases": [{"input": "-5 -1 -3", "expected_output": "-4"}],
        "starter_code": {"python": "def solve():\n    pass"},
        "reference_solution": "nums = sorted(map(int, input().split()))\nprint(nums[-1] + nums[-2])",
        "time_complexity": "O(n log n)",
        "space_complexity": "O(n)",
        "supported_languages": ["python"],
    }
    mock_provider = _MockLLMProvider([coding_payload])

    drafts = asyncio.run(
        generate_questions_to_staging(
            db=pg_db,
            skill_id=skill.id,
            difficulty="easy",
            question_subtype="coding_problem",
            count=1,
            provider=mock_provider,
        )
    )
    assert len(drafts) == 1
    draft = drafts[0]

    with patch(
        "app.services.question_generation_service.sandbox_verify_coding",
        return_value=(True, "All 2/2 test cases passed."),
    ):
        draft = validate_draft(pg_db, draft.id)

    assert draft.validation_status == DRAFT_STATUS_VALIDATED
    assert draft.sandbox_verified is True

    prod_id = promote_draft(pg_db, draft.id)
    cq = pg_db.query(CodingQuestion).filter(CodingQuestion.id == prod_id).first()
    assert cq is not None
    assert cq.title == "Max Pair Sum"
    assert cq.source == "llm_generated"
    assert cq.generation_metadata.get("sandbox_verified") is True
    cqs = pg_db.query(CodingQuestionSkill).filter(CodingQuestionSkill.coding_question_id == prod_id).first()
    assert cqs is not None and cqs.skill_id == skill.id


def test_is_duplicate_detects_near_duplicate(pg_db):
    q = Question(
        question_text="What is the time complexity of binary search on a sorted array?",
        question_type="mcq",
        difficulty="easy",
        options=["O(1)", "O(log n)", "O(n)", "O(n^2)"],
        correct_answer="O(log n)",
        content_hash=compute_content_hash("What is the time complexity of binary search on a sorted array?"),
    )
    pg_db.add(q)
    pg_db.commit()

    near_dup = "What is the time complexity of binary search in a sorted array?"
    assert is_duplicate(pg_db, near_dup, compute_content_hash(near_dup), "questions") is True


def test_admin_endpoints_noop_returns_503(pg_client, pg_db):
    skill = _seed_skill(pg_db)
    with patch("app.services.llm_provider.settings.LLM_PROVIDER", "none"):
        resp = pg_client.post(
            "/api/admin/question-drafts/generate",
            json={
                "skill_id": skill.id,
                "difficulty": "medium",
                "question_subtype": "conceptual_mcq",
                "count": 1,
            },
        )
    assert resp.status_code == 503

    list_resp = pg_client.get("/api/admin/question-drafts")
    assert list_resp.status_code == 200
    assert list_resp.json() == []


def test_ensure_skill_question_coverage_auto_fills_and_skips_when_sufficient(pg_db):
    skill = _seed_skill(pg_db, name="FastAPI", category="Web Development")
    payloads = [
        {
            "question_text": f"Placement question {i} on FastAPI dependency injection?",
            "options": ["A", "B", "C", "D"],
            "correct_answer": "A",
            "explanation": "Explanation",
            "question_subtype": "conceptual_mcq",
        }
        for i in range(1, 4)
    ]
    # Note: _AUTO_FILL_PLAN rotates through mcq & short_answer subtypes; provide matching payloads
    mixed_payloads = [
        {
            "question_text": "FastAPI question 1 (conceptual_mcq): Which status code does Depends return on validation failure?",
            "options": ["422", "400", "404", "500"],
            "correct_answer": "422",
            "explanation": "FastAPI returns 422 Unprocessable Entity for validation errors.",
            "question_subtype": "conceptual_mcq",
        },
        {
            "question_text": "FastAPI question 2 (conceptual_mcq): Which ASGI server is commonly paired with FastAPI?",
            "options": ["Uvicorn", "Gunicorn-WSGI", "Waitress", "mod_wsgi"],
            "correct_answer": "Uvicorn",
            "explanation": "Uvicorn is a lightning-fast ASGI server.",
            "question_subtype": "conceptual_mcq",
        },
        {
            "question_text": "FastAPI question 3 (scenario_based): How do you run a non-blocking task after returning a response?",
            "options": ["BackgroundTasks", "time.sleep", "SessionLocal", "Depends"],
            "correct_answer": "BackgroundTasks",
            "explanation": "BackgroundTasks runs tasks after sending the HTTP response.",
            "question_subtype": "scenario_based",
        },
    ]
    mock_provider = _MockLLMProvider(mixed_payloads)

    promoted = asyncio.run(
        ensure_skill_question_coverage(
            db=pg_db,
            skill_id=skill.id,
            min_questions=3,
            provider=mock_provider,
        )
    )
    assert promoted == 3
    assert pg_db.query(QuestionSkill).filter(QuestionSkill.skill_id == skill.id).count() == 3

    # Second call should be a no-op because coverage >= 3
    promoted_again = asyncio.run(
        ensure_skill_question_coverage(
            db=pg_db,
            skill_id=skill.id,
            min_questions=3,
            provider=mock_provider,
        )
    )
    assert promoted_again == 0
