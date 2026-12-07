# Phase 15 — Explainable, Evidence-Based Readiness Prediction

## 1. Architecture Overview

Phase 15 provides a deterministic, read-only **Role Readiness Assessment** (`GET /api/readiness/{user_id}/{role_id}`) and **Readiness Dashboard** (`/readiness`).

It reuses existing persisted models without duplicating or mutating Skill Twin state:
- `Role` & `RoleSkill` (target role requirements, `importance`, `required_level`)
- `SkillState` (Phase 7 Bayesian posterior `knowledge_estimate`, `uncertainty`, `observed_response_count`)
- `SkillDependency` (Phase 8 `STRICT_PREREQUISITE` graph edges)
- `StudentSkill` (resume-detected skills — informational only)
- `CodingSubmission` (Phase 13 coding attempts/passes)
- `ReassessmentAttempt` (Phase 11 reassessment trend)
- `InterviewSession` (Phase 14 Mock Interview analytics — displayed strictly as a separate supporting signal)

---

## 2. Skill-Level Evidence Classification Rules

Reuses Phase 9 RCA thresholds (`MIN_OBSERVATIONS = 3`, `ADEQUATE_KNOWLEDGE = 0.65`, `LOW_KNOWLEDGE = 0.45`, `MAX_UNCERTAINTY = 0.20`):

1. **`PREREQUISITE_GAP`**: A `STRICT_PREREQUISITE` ancestor has verified low mastery (`n >= 3`, `uncertainty <= 0.20`, `K < 0.45`).
2. **`NOT_ASSESSED`**: No `SkillState` or `observed_response_count == 0` (resume-only skills fall here — never `DEMONSTRATED`).
3. **`INSUFFICIENT_EVIDENCE`**: `0 < n < 3` or `uncertainty > 0.20`.
4. **`DEMONSTRATED`**: `n >= 3`, `uncertainty <= 0.20`, `K >= max(0.65, required_level)`, and no strict prerequisite gap.
5. **`NEEDS_IMPROVEMENT`**: `n >= 3`, `uncertainty <= 0.20`, and `K < max(0.65, required_level)`.

---

## 3. Readiness Calculation & Separation of Metrics

- **`evidence_coverage_pct`**: Percentage of all required role skills with sufficient verified evidence (`n >= 3` and `uncertainty <= 0.20`).
- **`assessed_skill_readiness` (`0..100`, also exposed as `readiness_estimate` for backwards compatibility)**: Importance-weighted ratio computed **strictly across sufficiently assessed role skills** (never presented as full role readiness when `evidence_coverage_pct < 100%`):
  $$\text{assessed\_skill\_readiness} = 100 \times \frac{\sum_{i \in \text{assessed}} \text{importance}_i \cdot \min\left(1.0, \frac{K_i}{\text{required\_level}_i}\right)}{\sum_{i \in \text{assessed}} \text{importance}_i}$$
- **`readiness_status` (Overall Role-Level Status)**:
  - `INSUFFICIENT_EVIDENCE`: `evidence_coverage_pct < 50%` or `0` sufficiently assessed skills (`assessed_skill_readiness = None`).
  - `PARTIAL_EVIDENCE`: `50% <= evidence_coverage_pct < 80%`, OR `80% <= evidence_coverage_pct < 100%` when assessed skills are strong (communicating that required role skills remain unassessed; a role is never labelled `READY` while any required skill lacks sufficient evidence).
  - `READY`: `evidence_coverage_pct == 100%`, `assessed_skill_readiness >= 80.0`, `0` `NEEDS_IMPROVEMENT`, and `0` `PREREQUISITE_GAP`.
  - `DEVELOPING`: `evidence_coverage_pct >= 80%` and `55.0 <= assessed_skill_readiness < 80.0` (or `>= 65.0` with a prerequisite gap).
  - `NOT_READY`: `evidence_coverage_pct >= 80%` and `assessed_skill_readiness < 55.0` (or `< 65.0` with a verified prerequisite gap).
- **Confidence Level**: `HIGH` (coverage $\ge 80\%$, avg uncertainty $\le 0.15$), `MODERATE` (coverage $\ge 50\%$, avg uncertainty $\le 0.20$), `LOW`, or `INSUFFICIENT`.
- **Supporting Signals**: Coding counts, Reassessment trends, and Mock Interview scores are displayed separately and never double-counted or mixed into Bayesian readiness.

---

## 3A. Assessment Question Bank Coverage
- Every role-mapped skill across `Software Engineer` (9 skills), `Data Analyst` (6 skills), and `ML Engineer` (9 skills) now has dedicated MCQ assessment questions (`seed_questions.py`) mapped via `QuestionSkill` for Phase 5/6 diagnostic and practice evaluation.
- Newly added coverage includes 4 MCQs each (spanning `easy`, `medium`, and `hard`) for **Statistics and Probability**, **Data Analysis**, **Data Preprocessing**, and **Model Evaluation**, plus 3 MCQs for **Dynamic Programming**.
- Answer keys (`correct_answer`, `explanation`) remain excluded from `QuestionPractice` / pre-submission API payloads (`GET /questions`), and seeding is idempotent with zero fabricated `SkillState` evidence.

---

## 4. Known Limitations
1. This is a deterministic prototype readiness estimate grounded in observed assessment and coding evidence; it is **not** a validated hiring prediction model.
2. When `RoleSkill` requirements are sparse or unconfigured for a custom role, readiness returns `INSUFFICIENT_EVIDENCE`.
