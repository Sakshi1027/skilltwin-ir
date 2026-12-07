# Phase 14 — Mock Interview System

## 1. Architecture Overview

Phase 14 adds a role-targeted Mock Interview Simulator to **SkillTwin-IR**, reusing the existing `Role`, `Skill`, `Question`, `QuestionSkill`, and `SkillState` models.

```
Next.js Frontend (/mock-interview, /mock-interview/[id], /mock-interview/[id]/report, /mock-interview/history)
       │
       ▼
FastAPI Router (/api/mock-interviews/*)
       │
       ▼
Mock Interview Service (mock_interview_service.py)
  ├── Configuration Validation & Question Selection (no duplicates, persisted on start)
  ├── Server-Side UTC Deadline Enforcement (check_and_apply_expiration)
  ├── Deterministic Rubric Evaluator (interview_evaluator.py — no LLM)
  ├── Conservative Skill Twin Integration (EVALUATED only, primary skill attribution)
  └── Structured Performance Report & History
```

---

## 2. Interview Configuration & Question Selection
- **Interview Types**: `technical`, `dsa`, `cs_fundamentals`, `mixed_technical`.
- **Difficulties**: `easy`, `medium`, `hard`, `mixed` (balanced round-robin across easy/medium/hard).
- **Question Selection**: Reuses `questions` + `question_skills`. Prioritizes weak or under-observed skills from `SkillState` without treating missing evidence as weakness. Rejects requests with `400 Bad Request` if the question bank lacks enough unique questions rather than duplicating or inventing IDs.

---

## 3. Session Lifecycle, Timing & Expiration
- Statuses: `IN_PROGRESS` → `COMPLETED` (manual end) or `EXPIRED` (server UTC `now >= expires_at`).
- `check_and_apply_expiration` runs on every session read, answer submission, completion, or report request.
- Answers submitted after expiration are rejected (`400 Bad Request`).
- Submitted answers are immutable (`InterviewAnswer.interview_question_id` has a DB `UNIQUE` constraint).

---

## 4. Deterministic Evaluation Rubric & Scoring Policy
Implemented in `backend/app/services/interview_evaluator.py` (no LLM dependency):
- **Supported Question Types**: `short_answer` (descriptive, prioritized for mock interviews) and `mcq`. Unsupported types are excluded.
- **Statuses**: `EVALUATED`, `PARTIALLY_ASSESSABLE`, `INSUFFICIENT_EVIDENCE`, `UNANSWERED`, `EVALUATION_FAILED`.
- **5-Dimension Rubric**: `technical_correctness` (0..2), `completeness` (0..2), `conceptual_understanding` (0..2), `explanation_quality` (0..2), and `problem_solving_approach` (0..2 only when `problem_solving_applicable=True`, otherwise `None` and `max_score = 8.0`).
- **Audited Safeguards & Limitations**:
  - Lexical/concept matching with optional `question.evaluation_criteria` (`key_concepts`, `synonyms`, `problem_solving_applicable`) — **does not perform semantic/LLM understanding**.
  - **Keyword-stuffing guard**: low lexical diversity (`< 0.45` on `>= 8` meaningful tokens) caps `explanation_quality = 0.0` and sets `PARTIALLY_ASSESSABLE`.
  - **Contradiction guard**: negations (`not`, `never`, `cannot`, etc.) preceding positive reference concepts zero out `technical_correctness` and flag `contradiction_detected`.
  - **Irrelevant length guard**: `explanation_quality` and `conceptual_understanding` are gated on technical overlap (`0.0` when `technical_correctness == 0.0` and `matched_concepts == 0`).
  - Questions lacking reference criteria return `INSUFFICIENT_EVIDENCE` (`score = None`); unanswered questions return `UNANSWERED` (`score = None`).

---

## 5. Skill Twin Evidence Policy
Implemented in `mock_interview_service.apply_interview_answer_to_skill_twin`:
- Mock Interview evaluation is an **independent analytics signal** and **does not currently update Bayesian Skill Twin mastery (`alpha` or `beta`)**.
- Deterministic lexical/concept matching does not establish semantic understanding reliably enough to produce Bernoulli mastery observations.
- All Mock Interview answers set `skill_twin_eligible = False` and `skill_twin_processed = False`, regardless of score, confidence, or contradiction flags.
- Interview scores, 5-dimension rubric breakdowns, feedback, and skill-level interview observations remain persisted and available in Mock Interview reports.
- Eligible Skill Twin updates from Phases 5–13 (diagnostic, practice, reassessment, timed practice, and coding submissions) remain unchanged.

---

## 6. Database Models & API Endpoints
- **Models**: `InterviewSession` (`mock_interview_sessions`), `InterviewQuestion` (`mock_interview_questions`), `InterviewAnswer` (`mock_interview_answers`) — migration `9f79b21f938d_phase14_mock_interview.py`.
- **Endpoints**: `POST /api/mock-interviews/start`, `GET /api/mock-interviews`, `GET /api/mock-interviews/{id}`, `POST /api/mock-interviews/{id}/answers`, `POST /api/mock-interviews/{id}/complete`, `GET /api/mock-interviews/{id}/report`.

---

## 7. Known Limitations
1. Deterministic keyword/concept overlap evaluation cannot grade open-ended architectural trade-offs with human-level nuance; an optional LLM-backed evaluator can be plugged into `evaluate_interview_answer` in a future phase.
2. All 76 currently seeded questions in `questions` are `mcq` with `correct_answer` + `explanation` text; adding open-ended `short_answer` interview prompts will further enrich mock interviews.
3. Voice/video interviews are out of scope for Phase 14.
