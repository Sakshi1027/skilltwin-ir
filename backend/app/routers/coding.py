"""
app/routers/coding.py  —  Phase 13

Coding Environment API:
  GET  /api/coding/languages                → Executable languages in current sandbox
  GET  /api/coding/questions                → List coding questions (filters: difficulty, language, skill_id)
  GET  /api/coding/questions/{question_id}  → Public problem statement & sample test cases (no hidden tests)
  POST /api/coding/run                      → Execute code against sample test cases only
  POST /api/coding/submit                   → Execute code against all test cases, persist, update Skill Twin
  GET  /api/coding/submissions/history      → Current student's submission history
  GET  /api/coding/submissions/{submission_id} → Submission detail & own source code (ownership checked)
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.coding import (
    CodingQuestionListItem,
    CodingQuestionDetail,
    CodingExecuteRequest,
    CodingSubmitRequest,
    CodingRunResponse,
    CodingSubmissionRead,
    CodingSubmissionHistoryItem,
    CodingLanguagesResponse,
)
from app.models.coding import STATUS_PENDING
from app.dependencies.dev_identity import resolve_dev_user_id
from app.services import coding_service
from app.services.coding_service import IdempotencyConflictError
from app.services.code_execution_adapter import (
    SandboxUnavailableError,
    UnsupportedLanguageError,
)


router = APIRouter(prefix="/api/coding", tags=["Coding Environment"])


@router.get("/languages", response_model=CodingLanguagesResponse)
def get_available_languages():
    """Return only languages that are actually executable in the configured sandbox."""
    provider = coding_service.get_default_execution_provider()
    availability = provider.get_available_languages()
    available_list = [lang for lang, ok in availability.items() if ok]
    return CodingLanguagesResponse(
        supported_languages=available_list,
        sandbox_available=len(available_list) > 0,
        details=availability,
    )


@router.get("/questions", response_model=List[CodingQuestionListItem])
def list_questions(
    difficulty: Optional[str] = Query(None, description="easy | medium | hard"),
    language: Optional[str] = Query(None, description="python | cpp | java"),
    skill_id: Optional[int] = Query(None, description="Filter by skill ID"),
    db: Session = Depends(get_db),
):
    return coding_service.list_coding_questions(
        db=db,
        difficulty=difficulty,
        language=language,
        skill_id=skill_id,
    )


@router.get("/questions/{question_id}", response_model=CodingQuestionDetail)
def get_question(
    question_id: int,
    db: Session = Depends(get_db),
):
    try:
        return coding_service.get_coding_question_detail(db=db, question_id=question_id)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))


@router.post("/run", response_model=CodingRunResponse)
def run_code(
    payload: CodingExecuteRequest,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Run code against visible sample test cases only. Does NOT update Skill Twin."""
    try:
        return coding_service.run_sample_code(
            db=db,
            user_id=user_id,
            question_id=payload.question_id,
            language=payload.language,
            source_code=payload.source_code,
        )
    except SandboxUnavailableError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err))
    except UnsupportedLanguageError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.post("/submit", response_model=CodingSubmissionRead, status_code=status.HTTP_201_CREATED)
def submit_code(
    payload: CodingSubmitRequest,
    response: Response,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    """Submit code against all sample + hidden test cases, persist submission (idempotent), and update Skill Twin."""
    try:
        sub = coding_service.submit_coding_solution(
            db=db,
            user_id=user_id,
            question_id=payload.question_id,
            language=payload.language,
            source_code=payload.source_code,
            idempotency_key=payload.idempotency_key,
        )
        if sub.status == STATUS_PENDING:
            response.status_code = status.HTTP_202_ACCEPTED
        return coding_service.get_submission_detail(db=db, submission_id=sub.id, user_id=user_id)
    except IdempotencyConflictError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err))
    except SandboxUnavailableError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err))
    except UnsupportedLanguageError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.get("/submissions/history", response_model=List[CodingSubmissionHistoryItem])
def get_history(
    question_id: Optional[int] = Query(None, description="Optional filter by coding question"),
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    return coding_service.get_submission_history(db=db, user_id=user_id, question_id=question_id)


@router.get("/submissions/{submission_id}", response_model=CodingSubmissionRead)
def get_submission(
    submission_id: int,
    user_id: int = Depends(resolve_dev_user_id),
    db: Session = Depends(get_db),
):
    try:
        return coding_service.get_submission_detail(db=db, submission_id=submission_id, user_id=user_id)
    except PermissionError as err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
