"""
app/routers/question_generation.py

Admin/internal endpoints for reviewing, validating, and promoting
LLM-generated question drafts from the staging table.

Never exposed to student-facing pre-submission flows.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.llm_provider import LLMGenerationError, LLMNotConfiguredError
from app.services.question_generation_service import (
    generate_questions_to_staging,
    list_drafts,
    promote_draft,
    validate_draft,
)

router = APIRouter(prefix="/api/admin/question-drafts", tags=["question-generation-admin"])


class GenerateDraftsRequest(BaseModel):
    skill_id: int
    difficulty: str = Field(..., pattern="^(easy|medium|hard)$")
    question_subtype: str
    count: int = Field(default=3, ge=1, le=10)


class DraftSummaryResponse(BaseModel):
    id: int
    target_table: str
    skill_ids: list[int]
    question_type: str
    question_subtype: str
    difficulty: str
    payload: dict
    content_hash: str
    source: str
    provider: Optional[str] = None
    model: Optional[str] = None
    validation_status: str
    validation_errors: list[str]
    sandbox_verified: bool
    promoted_question_id: Optional[int] = None

    class Config:
        from_attributes = True


class PromoteResponse(BaseModel):
    draft_id: int
    target_table: str
    promoted_question_id: int
    validation_status: str


@router.get("", response_model=List[DraftSummaryResponse])
def get_question_drafts(
    status: Optional[str] = Query(None, description="PENDING | VALIDATED | REJECTED | PROMOTED"),
    skill_id: Optional[int] = Query(None),
    target_table: Optional[str] = Query(None, description="questions | coding_questions"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return list_drafts(
        db=db,
        status=status,
        skill_id=skill_id,
        target_table=target_table,
        limit=limit,
        offset=offset,
    )


@router.post("/generate", response_model=List[DraftSummaryResponse])
async def trigger_question_generation(
    req: GenerateDraftsRequest,
    db: Session = Depends(get_db),
):
    try:
        drafts = await generate_questions_to_staging(
            db=db,
            skill_id=req.skill_id,
            difficulty=req.difficulty,
            question_subtype=req.question_subtype,
            count=req.count,
        )
        return drafts
    except LLMNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except LLMGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/{draft_id}/validate", response_model=DraftSummaryResponse)
def validate_question_draft(draft_id: int, db: Session = Depends(get_db)):
    try:
        return validate_draft(db=db, draft_id=draft_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{draft_id}/promote", response_model=PromoteResponse)
def promote_question_draft(draft_id: int, db: Session = Depends(get_db)):
    try:
        promoted_id = promote_draft(db=db, draft_id=draft_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    from app.models.question_generation import GeneratedQuestionDraft
    draft = db.query(GeneratedQuestionDraft).filter(GeneratedQuestionDraft.id == draft_id).first()
    return PromoteResponse(
        draft_id=draft_id,
        target_table=draft.target_table if draft else "questions",
        promoted_question_id=promoted_id,
        validation_status=draft.validation_status if draft else "PROMOTED",
    )
