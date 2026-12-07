# Phase 11: Reassessment and Progress Tracking

SkillTwin-IR — Closing the Technical Learning Feedback Loop

---

## 1. System Overview

Phase 11 closes the core learning feedback loop of the **SkillTwin-IR** platform:

$$\text{Skill Twin (Phase 7)} \longrightarrow \text{RCA (Phase 9)} \longrightarrow \text{Personalized Remediation (Phase 10)} \longrightarrow \mathbf{\text{Reassessment (Phase 11)}} \longrightarrow \text{Updated Skill Twin}$$

After a student completes or makes sufficient progress on a personalized remediation plan generated in Phase 10, the Reassessment Engine creates a targeted assessment session. This evaluates whether the student has resolved foundational gaps and improved competency in the target skill, recording an immutable baseline snapshot and comparing before-and-after Bayesian Skill Twin parameters.

---

## 2. Key Architectural Guarantees

1. **Eligibility Enforcement**:
   - Reassessment can only be generated from remediation plans with status `IN_PROGRESS` (with at least 1 completed activity) or `COMPLETED`.
   - Plans in `NOT_STARTED` status with 0 completed activities are rejected (`400 Bad Request`).
   - Cross-user access is strictly forbidden (`403 Forbidden`).

2. **Immutable Baseline Snapshot**:
   - Upon reassessment generation, an immutable snapshot of pre-remediation Skill Twin parameters is stored directly in the `reassessment_attempts.baseline_snapshot` JSON column:
     - `alpha`, `beta`, `knowledge_estimate`, `uncertainty`, `observed_response_count`, `correct_count`, `incorrect_count`, `evidence_status`.
   - If a skill has $< 3$ observations or uncertainty $> 0.20$, `evidence_status` is marked `INSUFFICIENT_EVIDENCE`.
   - Subsequent responses or database updates never mutate this baseline snapshot.

3. **Intelligent Question Selection**:
   - Only selects questions mapped via `question_skills` to skills addressed in the remediation plan (prerequisites + target skill).
   - Unattempted questions are prioritized over previously answered questions from past sessions.
   - Questions are deduplicated within the session and balanced across difficulties (30% easy, 50% medium, 20% hard).
   - If the question bank lacks content for all addressed skills, an informative error is raised rather than generating an empty or corrupted session.

4. **Secure Server-Side Answer Evaluation & Secret Concealment**:
   - The endpoint `GET /api/reassessment/{id}` returns questions as `QuestionPractice`, strictly omitting `correct_answer` and `explanation`.
   - Student answers are evaluated server-side upon calling `POST /api/reassessment/{id}/responses`.
   - Answers and explanations remain hidden from the client until after evaluation.

5. **Bayesian Skill Twin Integration & Idempotency**:
   - Submitting an answered question invokes `assessment_service.create_response`, which immediately triggers `skill_twin_service.process_response_for_skill_twin`.
   - Correct responses increment $\alpha \leftarrow \alpha + 1$; incorrect responses increment $\beta \leftarrow \beta + 1$.
   - Skipped questions (`is_answered=False`) do **NOT** update Bayesian $\alpha$ or $\beta$.
   - Duplicate submissions for the same question return `400 Bad Request` and prevent double-counting.
   - Skill Twin parameters are **NOT** mutated upon assessment generation or empty completion.

6. **Defensible Before-and-After Comparison**:
   - Post-remediation knowledge is compared against the immutable baseline:
     $$\Delta K = K_{\text{post}} - K_{\text{baseline}}$$
     $$\Delta \text{Uncertainty} = \text{Uncertainty}_{\text{post}} - \text{Uncertainty}_{\text{baseline}}$$
   - Thresholds:
     - $\Delta K \ge +0.05 \implies \text{ESTIMATED\_IMPROVEMENT}$
     - $\Delta K \le -0.05 \implies \text{POSSIBLE\_DECLINE}$
     - $-0.05 < \Delta K < +0.05 \implies \text{NO\_CLEAR\_CHANGE}$
     - Baseline had $< 3$ responses or $> 0.20$ uncertainty $\implies \text{INSUFFICIENT\_COMPARISON\_EVIDENCE}$
   - Reports include an explicit methodology disclaimer emphasizing that observed improvement reflects evidence under the current model rather than definitive absolute mastery.

---

## 3. Database Schema

### Table: `reassessment_attempts`

| Column | Type | Description |
|---|---|---|
| `id` | `Integer` (PK) | Unique attempt ID |
| `user_id` | `Integer` (FK) | Reference to `users.id` (CASCADE) |
| `remediation_plan_id` | `Integer` (FK) | Reference to `remediation_plans.id` (CASCADE) |
| `assessment_session_id` | `Integer` (FK) | Reference to `assessment_sessions.id` (CASCADE) |
| `target_skill_id` | `Integer` (FK) | Reference to `skills.id` (CASCADE) |
| `attempt_number` | `Integer` | 1-based attempt sequence for the remediation plan |
| `status` | `String` | `IN_PROGRESS`, `COMPLETED`, `ABANDONED` |
| `overall_comparison_status` | `String` | `PENDING`, `ESTIMATED_IMPROVEMENT`, `NO_CLEAR_CHANGE`, `POSSIBLE_DECLINE`, `INSUFFICIENT_EVIDENCE` |
| `baseline_snapshot` | `JSON` | Immutable snapshot of pre-remediation skill states |
| `results_summary` | `JSON` | Computed comparison report and skill breakdown |
| `created_at` | `DateTime(tz)` | Attempt creation timestamp |
| `completed_at` | `DateTime(tz)` | Attempt completion timestamp |

Alembic Migration: `h1i2j3k4l5m6_phase11_reassessment.py`.

---

## 4. API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/reassessment/plans/{plan_id}/start` | Start post-remediation reassessment session |
| `GET` | `/api/reassessment/{reassessment_id}` | Fetch attempt details and questions (answers omitted) |
| `POST` | `/api/reassessment/{reassessment_id}/responses` | Submit student response & atomically update Skill Twin |
| `POST` | `/api/reassessment/{reassessment_id}/complete` | Complete reassessment session & compute comparison |
| `GET` | `/api/reassessment/history` | List student reassessment history |
| `GET` | `/api/reassessment/{reassessment_id}/report` | Fetch structured Before-and-After comparison report |

---

## 5. Frontend UI

Located at `frontend/app/reassessment/page.tsx`:
- **Plan Launcher**: Allows student to start reassessment for any eligible plan or jump from a direct `?plan_id=` parameter.
- **Active Assessment Interface**: Clean question taker supporting MCQs and short answers, question skip option, progress tracking bar, and live submission feedback.
- **Comparison & Progress Report**: Visual badges for outcome statuses (`ESTIMATED_IMPROVEMENT`, `NO_CLEAR_CHANGE`, `POSSIBLE_DECLINE`, `INSUFFICIENT_COMPARISON_EVIDENCE`), $\Delta K$ change percentages, uncertainty reduction, and educational interpretations.
- **Historical Attempts Drawer**: Lists past attempts with timestamps and status indicators.
- **Cross-Navigation**: Direct links added in Dashboard navigation and Remediation Plan cards.

---

## 6. Test Suite Coverage

A comprehensive 24-test suite is implemented in `backend/tests/test_reassessment.py`:
1. `test_01_start_reassessment_eligible_plan`: Successfully starts reassessment on eligible plan.
2. `test_02_reject_unauthorized_plan_access`: Rejects unauthorized plan access (403).
3. `test_03_reject_start_unstarted_plan`: Rejects start on plan with 0 progress (400).
4. `test_04_selecting_questions_for_correct_skills`: Ensures questions map strictly to plan skills.
5. `test_05_avoiding_duplicate_questions_in_session`: Verifies no duplicate questions are returned.
6. `test_06_prioritizing_unattempted_questions`: Prioritizes fresh questions over previously answered questions.
7. `test_07_insufficient_question_bank_graceful`: Returns clear error when question bank lacks content.
8. `test_08_baseline_snapshot_correctness`: Verifies all pre-remediation parameters are accurately captured.
9. `test_09_baseline_immutability`: Ensures baseline snapshot does not mutate after posterior updates.
10. `test_10_insufficient_baseline_evidence_flagged`: Correctly flags sparse baseline evidence.
11. `test_11_correct_answer_evaluation`: Validates server-side evaluation for correct answers.
12. `test_12_incorrect_answer_evaluation`: Validates server-side evaluation for incorrect answers.
13. `test_13_skipped_answers_excluded_from_incorrect`: Verifies skipped questions don't count as incorrect or alter $\alpha/\beta$.
14. `test_14_bayesian_alpha_increments_on_correct`: Verifies $\alpha$ increments by 1 on correct answers.
15. `test_15_bayesian_beta_increments_on_incorrect`: Verifies $\beta$ increments by 1 on incorrect answers.
16. `test_16_duplicate_response_submission_idempotency`: Prevents double response submission and duplicate updates.
17. `test_17_skill_twin_not_mutated_on_reassessment_generation`: Verifies Skill Twin does not mutate on generation.
18. `test_18_skill_twin_not_mutated_on_empty_completion`: Verifies Skill Twin does not mutate on empty completion.
19. `test_19_multiple_attempts_increment_attempt_number`: Verifies sequential `attempt_number` assignment.
20. `test_20_historical_reports_remain_immutable`: Verifies historical reports remain immutable.
21. `test_21_before_after_comparison_calculation`: Verifies accurate $\Delta K$ and uncertainty reduction.
22. `test_22_status_estimated_improvement`: Verifies status assignment when $\Delta K \ge +0.05$.
23. `test_23_status_insufficient_comparison_evidence`: Verifies status assignment when baseline was insufficient.
24. `test_24_answer_keys_never_exposed`: Verifies answer keys and explanations are omitted on GET endpoints.

All 164 backend tests pass with 0 regressions. Frontend TypeScript compiles with 0 errors.
