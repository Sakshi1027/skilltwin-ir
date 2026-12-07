# Architecture Decision Records (ADRs)

## ADR-001 - Use Next.js for Frontend
## ADR-002 - Use FastAPI for Backend
## ADR-003 - Use PostgreSQL for Database
## ADR-004 - Use SQLAlchemy for ORM
## ADR-005 - Use Alembic for Migrations
## ADR-006 - Use Docker for Local Database
## ADR-007 - Use Tailwind CSS for Styling

## ADR-008 — Temporary Development User State

**Date**: 2026-09-28
**Status**: Accepted

### Context
In Phase 3, we are implementing the initial onboarding flow (User Creation -> Profile Creation -> Role Selection). We need a way to track the "logged-in" user to display their dashboard and profile after onboarding, but proper authentication (OAuth, JWT, etc.) is out of scope for this phase.

### Decision
During development of Phase 3, the current user's ID is stored in the browser's `localStorage` under the key `skilltwin_user_id`.

### Consequences
*   **Positive**: Allows us to build and test the user-facing flows (dashboard, profile editing) without the overhead of implementing full authentication.
*   **Negative**: This is entirely insecure and must not be used in production. Anyone can change their user ID in local storage.
*   **Future**: This is temporary and is NOT a production authentication mechanism. Future phases will replace this with a proper, secure authentication system.

## ADR-009 — Deterministic Resume Skill Extraction

**Date**: 2026-09-28
**Status**: Accepted

### Context
In Phase 4, we need to extract technical skills from user-uploaded resumes (PDF/DOCX) to build their initial skill profile. We could use an LLM or vector embeddings for this, but these add complexity, cost, and latency.

### Decision
We will use deterministic skill matching against a controlled skill taxonomy (seeded in the database). We extract text using PyMuPDF and python-docx, clean it, and match skills using regular expressions with a predefined alias mapping.

### Consequences
*   **Positive**: Reproducibility, debuggability, explainability, no external model dependency, easier evaluation, and fast execution.
*   **Negative**: May miss skills not in the taxonomy or novel variations/spellings.
*   **Future**: Future phases may introduce NLP/LLM-based extraction and compare performance against this baseline.

