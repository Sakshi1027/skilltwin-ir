"""
CLI tool for controlled LLM-assisted question generation, validation, and promotion.

Never runs automatically on startup. Requires explicit invocation.

Examples:
    python -m app.generate_question_bank --skill-id 1 --difficulty medium --type conceptual_mcq --count 5 --validate
    python -m app.generate_question_bank --skill-id 3 --difficulty hard --type coding_problem --count 2 --validate --promote
    python -m app.generate_question_bank --list-skills
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.database import SessionLocal
from app.models.skill import Skill
from app.models.question_generation import DRAFT_STATUS_VALIDATED
from app.services.llm_provider import LLMNotConfiguredError, LLMGenerationError
from app.services.question_generation_service import (
    SUPPORTED_CODING_SUBTYPES,
    SUPPORTED_DIFFICULTIES,
    SUPPORTED_MCQ_SUBTYPES,
    SUPPORTED_SHORT_SUBTYPES,
    generate_questions_to_staging,
    promote_draft,
    validate_draft,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("generate_question_bank")

ALL_SUBTYPES = sorted(
    SUPPORTED_MCQ_SUBTYPES | SUPPORTED_SHORT_SUBTYPES | SUPPORTED_CODING_SUBTYPES
)


def _list_skills() -> None:
    db = SessionLocal()
    try:
        skills = db.query(Skill).order_by(Skill.id.asc()).all()
        print(f"{'ID':>4}  {'Category':<24}  {'Skill Name'}")
        print("-" * 64)
        for s in skills:
            print(f"{s.id:>4}  {(s.category or ''):<24}  {s.name}")
    finally:
        db.close()


async def _run_generation(args: argparse.Namespace) -> int:
    db = SessionLocal()
    try:
        drafts = await generate_questions_to_staging(
            db=db,
            skill_id=args.skill_id,
            difficulty=args.difficulty,
            question_subtype=args.type,
            count=args.count,
        )
        print(f"Generated {len(drafts)} draft(s) in staging.")

        for draft in drafts:
            print(f"  Draft #{draft.id} | status={draft.validation_status} | errors={draft.validation_errors}")

            if args.validate:
                draft = validate_draft(db, draft.id)
                print(
                    f"    After validation: status={draft.validation_status} "
                    f"sandbox_verified={draft.sandbox_verified} errors={draft.validation_errors}"
                )

            if args.promote:
                if draft.validation_status == DRAFT_STATUS_VALIDATED:
                    prod_id = promote_draft(db, draft.id)
                    print(f"    Promoted to {draft.target_table}.id={prod_id}")
                else:
                    print(f"    Skipped promotion (status={draft.validation_status})")

        return 0
    except LLMNotConfiguredError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except (ValueError, LLMGenerationError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SkillTwin-IR controlled LLM question bank generator"
    )
    parser.add_argument("--list-skills", action="store_true", help="List all skills and their IDs, then exit.")
    parser.add_argument("--skill-id", type=int, help="Target Skill ID.")
    parser.add_argument(
        "--difficulty",
        choices=sorted(SUPPORTED_DIFFICULTIES),
        default="medium",
        help="Target difficulty (default: medium).",
    )
    parser.add_argument(
        "--type",
        choices=ALL_SUBTYPES,
        default="conceptual_mcq",
        help="Question subtype (default: conceptual_mcq).",
    )
    parser.add_argument("--count", type=int, default=3, help="Number of questions to generate (1-10).")
    parser.add_argument("--validate", action="store_true", help="Run full validation (including Docker sandbox for coding).")
    parser.add_argument("--promote", action="store_true", help="Promote VALIDATED drafts to production tables.")

    args = parser.parse_args(argv)

    if args.list_skills:
        _list_skills()
        return 0

    if args.skill_id is None:
        parser.error("--skill-id is required unless --list-skills is specified.")

    return asyncio.run(_run_generation(args))


if __name__ == "__main__":
    raise SystemExit(main())
