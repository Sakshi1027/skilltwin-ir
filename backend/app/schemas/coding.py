"""
app/schemas/coding.py  —  Phase 13

Pydantic schemas for Coding Environment.
Notice: hidden_test_cases is NEVER included in any response schema.
"""

import re
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator


# ---------------------------------------------------------------------------
# Sample Test Cases (Public)
# ---------------------------------------------------------------------------

class SampleTestCase(BaseModel):
    input: str
    expected_output: str
    explanation: Optional[str] = None


class SkillTag(BaseModel):
    id: int
    name: str
    category: Optional[str] = None


# ---------------------------------------------------------------------------
# Coding Question Read Schemas (Public — NO hidden_test_cases)
# ---------------------------------------------------------------------------

class CodingQuestionListItem(BaseModel):
    id: int
    title: str
    slug: str
    difficulty: str
    supported_languages: List[str]
    skills: List[SkillTag] = []
    time_limit_seconds: float
    memory_limit_mb: int
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class CodingQuestionDetail(BaseModel):
    id: int
    title: str
    slug: str
    description: str
    difficulty: str
    constraints: Optional[str] = None
    input_format: Optional[str] = None
    output_format: Optional[str] = None
    sample_test_cases: List[SampleTestCase] = []
    supported_languages: List[str]
    starter_code: Dict[str, str] = {}
    skills: List[SkillTag] = []
    time_limit_seconds: float
    memory_limit_mb: int
    is_active: bool
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Execution & Submission Requests
# ---------------------------------------------------------------------------

MAX_SOURCE_CODE_BYTES = 65536  # 64 KB limit


class CodingExecuteRequest(BaseModel):
    question_id: int
    language: str = Field(..., min_length=1, max_length=32)
    source_code: str = Field(..., min_length=1, max_length=MAX_SOURCE_CODE_BYTES)


_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class CodingSubmitRequest(CodingExecuteRequest):
    idempotency_key: str = Field(..., min_length=8, max_length=64)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: str) -> str:
        cleaned = v.strip()
        if not _IDEMPOTENCY_RE.match(cleaned):
            raise ValueError(
                "idempotency_key must be 8-64 characters of letters, digits, hyphens, or underscores."
            )
        return cleaned


# ---------------------------------------------------------------------------
# Sample Run Response (Visible sample results only)
# ---------------------------------------------------------------------------

class SampleTestResult(BaseModel):
    case_index: int
    passed: bool
    status: str
    input: str
    expected_output: str
    actual_output: str
    stderr: Optional[str] = None
    execution_time_ms: int


class CodingRunResponse(BaseModel):
    question_id: int
    language: str
    status: str
    passed_tests: int
    failed_tests: int
    total_tests: int
    execution_time_ms: Optional[int] = None
    memory_used_kb: Optional[int] = None
    compile_output: Optional[str] = None
    runtime_output: Optional[str] = None
    sample_results: List[SampleTestResult] = []


# ---------------------------------------------------------------------------
# Submission Response & History (NO hidden test inputs/outputs)
# ---------------------------------------------------------------------------

class CodingSubmissionRead(BaseModel):
    id: int
    user_id: int
    coding_question_id: int
    idempotency_key: Optional[str] = None
    question_title: Optional[str] = None
    language: str
    source_code: str
    status: str
    passed_tests: int
    failed_tests: int
    total_tests: int
    execution_time_ms: Optional[int] = None
    memory_used_kb: Optional[int] = None
    compile_output: Optional[str] = None
    runtime_output: Optional[str] = None
    skill_ids: List[int] = []
    evaluation_metadata: Dict[str, Any] = {}
    skill_twin_processed: bool
    skill_twin_eligible: bool
    submitted_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CodingSubmissionHistoryItem(BaseModel):
    id: int
    coding_question_id: int
    question_title: str
    difficulty: str
    language: str
    status: str
    passed_tests: int
    failed_tests: int
    total_tests: int
    execution_time_ms: Optional[int] = None
    memory_used_kb: Optional[int] = None
    skill_twin_eligible: bool
    submitted_at: datetime


class CodingLanguagesResponse(BaseModel):
    supported_languages: List[str]
    sandbox_available: bool
    details: Dict[str, bool] = {}
