# Phase 13 — Coding Environment

## 1. Architecture Overview

Phase 13 adds an integrated programming practice environment to **SkillTwin-IR**, allowing students to browse algorithmic coding problems, write solutions in an in-browser Monaco Editor, execute sample test cases, submit solutions against hidden test suites inside an isolated Docker sandbox, inspect submission history, and update their Bayesian Skill Twin.

```
Next.js Frontend (/coding, /coding/[questionId], /coding/history)
       │  (Monaco Editor, Language Selector, Run / Submit)
       ▼
FastAPI Router (/api/coding/*)
       │
       ▼
Coding Service (coding_service.py)
  ├── Public Question Queries (hidden_test_cases stripped)
  ├── Sample Run  ──► DockerSandboxExecutionProvider (sample_test_cases only)
  └── Full Submit ──► DockerSandboxExecutionProvider (sample + hidden)
                        ├── CodingSubmission persisted
                        └── Skill Twin Bayesian Update (idempotent, eligible outcomes only)
```

---

## 2. Supported Languages & Docker Images

Languages are only advertised as available (`GET /api/coding/languages`) when the Docker daemon is reachable and the corresponding container image is present locally:

| Language | Identifier | Docker Image | Compiler / Runtime |
|---|---|---|---|
| Python 3 | `python` | `python:3.12-alpine` | `python3 /src/solution.py` |
| C++17 | `cpp` | `frolvlad/alpine-gxx:latest` | `g++ -O2 -std=c++17` |
| Java 21 | `java` | `eclipse-temurin:21-jdk-alpine` | `javac` + `java -Xmx...` |

---

## 3. Question & Submission Schema

Implemented in `backend/app/models/coding.py` and migrated via `alembic/versions/152c4b0f7372_phase13_coding_environment.py`:

- **`coding_questions`**: `id`, `title`, `slug`, `description`, `difficulty`, `constraints`, `input_format`, `output_format`, `sample_test_cases` (JSON), `hidden_test_cases` (JSON, backend-only), `supported_languages` (JSON), `starter_code` (JSON), `time_limit_seconds`, `memory_limit_mb`, `is_active`, `created_at`.
- **`coding_question_skills`**: Links `coding_questions.id` to existing `skills.id` with `weight` and a unique `(coding_question_id, skill_id)` constraint.
- **`coding_submissions`**: `id`, `user_id`, `coding_question_id`, `language`, `source_code`, `status`, `passed_tests`, `failed_tests`, `total_tests`, `execution_time_ms`, `memory_used_kb`, `compile_output`, `runtime_output`, `skill_ids`, `evaluation_metadata`, `skill_twin_processed`, `skill_twin_eligible`, `submitted_at`.

---

## 4. Sandbox Isolation & Resource Limits

Implemented in `backend/app/services/code_execution_adapter.py` (`DockerSandboxExecutionProvider`):

- **Zero host execution**: User code is never executed via `eval()`, `exec()`, or unrestricted host subprocesses. If Docker is unavailable, the API returns `503 Service Unavailable`.
- **Ephemeral containers**: Every compilation and test-case execution runs in a fresh `--rm` container with forced `docker rm -f` cleanup on timeout.
- **Security flags**:
  - `--network=none` (no network access)
  - `--user=65534:65534` (unprivileged `nobody` user)
  - `--cap-drop=ALL` & `--security-opt=no-new-privileges:true`
  - `--read-only` root filesystem + bounded `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
  - `--pids-limit=64` (compile) / `--pids-limit=32` (run)
  - `--memory=<limit>m --memory-swap=<limit>m` (no swap)
  - `--cpus=1.0`
- **Hidden Test Protection**: Hidden test inputs are piped exclusively via `stdin` per test case; expected outputs never enter the container and are never stored in `coding_submissions` or returned by any API endpoint.
- **Output Normalization & Size Limits**: `stdout` and `stderr` are capped at `65536` bytes (64 KB). Output comparison normalizes `\r\n` to `\n`, strips trailing whitespace per line, and strips trailing blank lines.

### Known Security Limitations
1. Ephemeral `docker run --rm` does not reliably report peak cgroup memory (`memory_used_kb` is `None`).
2. Container startup overhead (~300–600 ms on Docker Desktop) means `execution_time_ms` includes container spawn time unless measured internally.
3. Access to the Docker socket on the backend host itself is required by the backend service to spawn sibling containers; in production, rootless Docker or a dedicated remote sandbox worker (e.g., Firecracker/gVisor) should isolate the Docker daemon from the API host.

---

## 5. Skill Twin Integration Policy

Implemented in `coding_service.apply_coding_submission_to_skill_twin`:

- **Sample Run (`POST /api/coding/run`)**: Never creates a submission and **never** updates Skill Twin.
- **Full Submit (`POST /api/coding/submit`)**:
  - `ACCEPTED` → Eligible (`alpha += 1` on the primary mapped skill only).
  - `WRONG_ANSWER` → Eligible (`beta += 1` on the primary mapped skill only).
  - `COMPILATION_ERROR`, `RUNTIME_ERROR`, `TIME_LIMIT_EXCEEDED`, `MEMORY_LIMIT_EXCEEDED`, & `INTERNAL_ERROR` → **Excluded** (`skill_twin_eligible = False`). These outcomes are retained in `coding_submissions` analytics, but never update Bayesian `alpha`/`beta` because syntax mistakes, runtime crashes, resource limits, or infrastructure failures do not reliably measure conceptual mastery.
  - **Multi-skill attribution**: Only the primary skill (highest `CodingQuestionSkill.weight`) receives the single Bernoulli observation so one problem does not inflate multiple skills.
- **Idempotency & Reservation-Before-Execution**:
  - `POST /api/coding/submit` requires a client-generated `idempotency_key` (UUID / 8–64 alphanumeric/hyphen/underscore chars).
  - Enforced at the database level via `UNIQUE (user_id, idempotency_key)` (`uq_coding_submission_user_idempotency`, migrations `57fc70c0c364` and `3d8618d3e669`).
  - Before invoking Docker, the backend computes a SHA-256 `request_fingerprint` over `(question_id, language, source_code)` and commits a `PENDING` `CodingSubmission` reservation. No DB transaction is held open during Docker execution.
  - Only the caller that successfully commits the `PENDING` reservation executes code in Docker; concurrent callers hitting `IntegrityError` inspect `request_fingerprint` (returning HTTP `409 Conflict` if mismatched) and return the existing `PENDING` (`202 Accepted`) or finalized (`201 Created`) record without invoking Docker.
  - On `SandboxUnavailableError` or unexpected exceptions, the reservation transitions to `INTERNAL_ERROR` (`skill_twin_eligible = False`) so no record remains permanently `PENDING`.
  - **Stale `PENDING` recovery**: If a backend process is interrupted and a `PENDING` record exceeds `STALE_PENDING_TIMEOUT_SECONDS` (120s), reads transition it to `INTERNAL_ERROR` without auto-re-executing.

---

## 6. Local Setup Instructions

1. Ensure Docker Desktop is running and pull the sandbox images:
   ```bash
   docker pull python:3.12-alpine
   docker pull frolvlad/alpine-gxx:latest
   docker pull eclipse-temurin:21-jdk-alpine
   ```
2. Apply Alembic migrations and seed coding problems:
   ```bash
   cd backend
   .venv\Scripts\alembic.exe upgrade head
   .venv\Scripts\python.exe -m app.seed_coding
   ```
3. Start the FastAPI backend and Next.js frontend:
   ```bash
   # Backend
   cd backend
   .venv\Scripts\uvicorn.exe app.main:app --reload

   # Frontend
   cd frontend
   npm run dev
   ```
