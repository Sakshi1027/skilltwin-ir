# SkillTwin-IR

## Project Overview

Briefly explain that SkillTwin-IR is an adaptive technical interview readiness system that models a student's technical skills and will eventually provide personalized assessment, remediation and interview preparation.

## Current Phase

Phase 3 — Student Onboarding & Profile

## Technology Stack

Frontend:
Next.js
React
TypeScript
Tailwind CSS

Backend:
FastAPI
Python
Pydantic
SQLAlchemy

Database:
PostgreSQL
Alembic

Future:
Skill Graph
Skill Twin
Knowledge Tracing
ML
LLM
Mock Interview
Azure Deployment

## Local Setup

### 1. Clone repository
```bash
git clone <repository_url>
cd skilltwin-ir
```

### 2. Start PostgreSQL
```bash
docker compose up -d postgres
```

### 3. Create Python environment & Install backend dependencies
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Database Migrations
Copy `.env.example` to `.env`.
```bash
alembic upgrade head
```

### 5. Seed Data
```bash
python -m app.seed
```

### 6. Run FastAPI
```bash
uvicorn app.main:app --reload
```
API runs at http://localhost:8000

### 7. Install frontend dependencies
```bash
cd ../frontend
npm install
```

### 8. Run Next.js
Copy `.env.example` to `.env.local` if needed, then run:
```bash
npm run dev
```
Frontend runs at http://localhost:3000

### 9. Verify frontend ↔ backend connection
Open http://localhost:3000 and click "Get Started" to enter the onboarding flow.

## Phase 3 — Student Onboarding & Profile

The initial onboarding flow for SkillTwin-IR has been implemented:

### Available Pages
- `/` - Landing Page
- `/onboarding` - Two-step onboarding flow (User Details, Role Selection)
- `/dashboard` - Dashboard displaying the active user and their target role
- `/profile` - Profile view and edit page

### API Endpoints
- `POST /users` - Create user
- `GET /users/{id}` - Read user
- `POST /profiles` - Create student profile
- `GET /profiles/{id}` - Read student profile
- `PUT /profiles/{id}` - Update student profile
- `GET /roles` - List available roles
- `GET /roles/{id}` - Read role
- `POST /users/{id}/roles` - Assign target role
- `GET /users/{id}/roles` - List user roles
- `POST /resumes/` - Upload resume and extract skills
- `GET /users/{id}/resumes` - List user resumes
- `GET /users/{id}/skills` - List user's extracted skills

### Note on Authentication (Temporary Development State)
Authentication is not implemented yet. The current user ID is stored client-side in browser `localStorage` (key: `skilltwin_user_id`) during development to allow testing the dashboard and profile editing flows. This will be replaced by proper authentication in a future phase.

## Phase 4 — Resume Processing & Skill Extraction

Phase 4 introduces deterministic resume processing to extract technical skills from user resumes (PDF and DOCX).

- **Supported Files:** PDF (`.pdf`) and DOCX (`.docx`). Maximum size 5 MB.
- **Extraction Libraries:** PyMuPDF (`fitz`) for PDF, `python-docx` for DOCX.
- **Skill Matching Approach:** Raw text is extracted, cleaned (whitespace normalization, lowercase, excessive newlines removed), and deterministically matched against a predefined skill taxonomy and aliases mapping.
- **Confidence Formula:**
  - Base confidence = `0.70`
  - Canonical match bonus = `+0.10`
  - Section header bonus (e.g., "Skills") = `+0.10`
  - Frequency bonus = `+0.05` for each additional occurrence.
  - Clamped to a max of `0.99`.
- **Known Limitations:**
  - Does not support scanned/image-based PDFs (requires OCR, which is not implemented).
  - Aliases may miss novel variations (no ML/LLM is used in this phase).
  - Heavy reliance on boundaries `\b` for matching, which may affect skills starting/ending with punctuation (like C++ or C#).

Future phases will augment or replace this baseline with ML-based skill parsing.

