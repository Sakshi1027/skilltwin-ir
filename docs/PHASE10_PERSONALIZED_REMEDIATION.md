# Phase 10 — Personalized Remediation Engine
## SkillTwin-IR: Explainable Technical Skill Remediation & Learning Plan Generation

---

## 1. Executive Summary

Phase 10 completes the bridge between diagnostic gap identification and actionable technical skill improvement in **SkillTwin-IR**. Building upon **Phase 7 (Dynamic Skill Twin)**, **Phase 8 (Skill Dependency Graph)**, and **Phase 9 (Explainable Root Cause Analysis)**, Phase 10 transforms evidence into an ordered, personalized remediation plan.

### Core Principles
1. **Evidence-Driven & Explainable**: Remediation priorities are derived directly from Phase 9 Root Cause Analysis candidates and strict prerequisite relationships, never from resume keyword matching or arbitrary heuristics.
2. **Topological Learning Order**: Skills are ordered according to the curriculum DAG's strict prerequisite structure. Prerequisite foundational gaps are scheduled before advanced or target skills.
3. **Deterministic Content**: Topic explanations and activities are generated from curated pedagogical templates by domain category, without non-deterministic LLM hallucinations.
4. **No Premature Mastery**: Completing learning activities updates the plan's progress tracking but does **not** mutate Bayesian alpha/beta parameters or claim validated skill mastery. Mastery verification is reserved for Phase 11 Reassessment.
5. **Historical Preservation**: Historical plans are immutably preserved. Generating a new plan for a student or skill creates a new independent record without overwriting previous plans.

---

## 2. Architecture & Remediation Workflow

```
┌────────────────────────────────────────────────────────┐
│                   Student Request                      │
│            POST /api/remediation/plans                │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│             Phase 9: Root Cause Analysis              │
│  - Evaluates target skill Bayesian state               │
│  - Traverses STRICT_PREREQUISITE ancestor edges        │
│  - Identifies POSSIBLE_FOUNDATIONAL_GAP candidates     │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│             Priority Classification Engine             │
│  - HIGH Priority: Possible Foundational Gaps           │
│  - MEDIUM Priority: Target Skill (or low baseline)     │
│  - LOW Priority: Adequate Prerequisites (Revision)     │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│         Phase 8: Topological Ordering (Kahn's)         │
│  - Filters strict prerequisite edges for active skills │
│  - Orders prerequisites before dependent target skills │
│  - Resolves ties deterministically by priority         │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│             Activity & Question Bank Mapping           │
│  - HIGH: Concept Review + Guided Practice + Questions  │
│  - MEDIUM: Concept Review + Practice Questions         │
│  - LOW: Concept Revision                               │
│  - Maps existing questions by difficulty (easy->hard)  │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│          Database Persistence & Progress State         │
│  - RemediationPlan (status: NOT_STARTED)               │
│  - RemediationActivity records with order indices      │
└────────────────────────────────────────────────────────┘
```

---

## 3. Data Models & Database Migration

### 3.1 SQLAlchemy Models (`app/models/remediation.py`)

#### `RemediationPlan`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `Integer` | Primary Key, Index | Unique plan identifier |
| `user_id` | `Integer` | FK `users.id` ON DELETE CASCADE, Index | Student owner |
| `target_skill_id` | `Integer` | FK `skills.id` ON DELETE CASCADE, Index | Goal technical skill |
| `status` | `String` | Default: `'NOT_STARTED'` | `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED`, `ABANDONED` |
| `total_activities` | `Integer` | Default: `0` | Total scheduled activities |
| `completed_activities` | `Integer` | Default: `0` | Number of completed/skipped activities |
| `estimated_duration_minutes` | `Integer` | Default: `0` | Sum of estimated activity durations |
| `created_at` | `DateTime` | `server_default=now()` | Creation timestamp |
| `updated_at` | `DateTime` | `onupdate=now()` | Last modification timestamp |

#### `RemediationActivity`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `Integer` | Primary Key, Index | Unique activity identifier |
| `plan_id` | `Integer` | FK `remediation_plans.id` ON DELETE CASCADE, Index | Parent plan |
| `skill_id` | `Integer` | FK `skills.id` ON DELETE CASCADE, Index | Focus skill |
| `activity_type` | `String` | Not Null | `CONCEPT_REVIEW`, `GUIDED_PRACTICE`, `QUESTION_PRACTICE`, `REVISION` |
| `title` | `String` | Not Null | User-facing descriptive title |
| `topic` | `String` | Nullable | Specific technical topic focus |
| `description` | `Text` | Nullable | Curated pedagogical guide |
| `priority` | `String` | Default: `'MEDIUM'` | `HIGH`, `MEDIUM`, `LOW` |
| `estimated_duration_minutes` | `Integer` | Default: `15` | Expected completion time |
| `status` | `String` | Default: `'NOT_STARTED'` | `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED`, `SKIPPED` |
| `order_index` | `Integer` | Default: `0` | Sequential execution order |
| `question_id` | `Integer` | FK `questions.id` ON DELETE SET NULL, Nullable | Associated question |
| `started_at` | `DateTime` | Nullable | Timestamp when student began activity |
| `completed_at` | `DateTime` | Nullable | Timestamp when finished or skipped |
| `created_at` | `DateTime` | `server_default=now()` | Record creation timestamp |

### 3.2 Alembic Migration (`alembic/versions/g1h2i3j4k5l6_phase10_remediation.py`)
- Revision ID: `g1h2i3j4k5l6`
- Down Revision: `e2f3a4b5c6d7` (Phase 8)
- Creates `remediation_plans` and `remediation_activities` tables with foreign keys and cascade options.

---

## 4. Priority Rules & Pedagogical Templates

### 4.1 Priority Assignment Rules
1. **HIGH Priority (`PRIORITY_HIGH`)**:
   - Awarded to strict prerequisite ancestors classified as `POSSIBLE_FOUNDATIONAL_GAP` by Root Cause Analysis (Bayesian knowledge estimate < 0.45 with verified response evidence).
   - Generates three complementary activity tiers: `CONCEPT_REVIEW` (20 min), `GUIDED_PRACTICE` (30 min), and up to 3 `QUESTION_PRACTICE` activities (10 min each).
2. **MEDIUM Priority (`PRIORITY_MEDIUM`)**:
   - Awarded to the target skill when performance is weak or evidence is baseline/uncertain.
   - Generates `CONCEPT_REVIEW` (20 min) and up to 2 `QUESTION_PRACTICE` activities (10 min each).
3. **LOW Priority (`PRIORITY_LOW`)**:
   - Awarded to adequate or moderate strict prerequisites to reinforce knowledge.
   - Generates quick `REVISION` activities (10 min).

### 4.2 Deterministic Topic Templates
Topic and activity descriptions are curated deterministically by skill category:
- **Programming Languages**: Syntax, data types, control flow, and idiomatic coding patterns.
- **Data Structures & Algorithms**: Definition, properties, structural invariants, and time complexities.
- **Web Development**: Component architecture, state lifecycle, and client-server integration.
- **Databases**: Schema normalization, indexing, query formulation, and relational constraints.
- **Machine Learning**: Mathematical foundations, objective functions, and evaluation metrics.

---

## 5. Status Transitions & State Machines

### 5.1 Activity State Machine
```
   ┌───────────────┐
   │  NOT_STARTED  │
   └──┬─────────┬──┘
      │         │
      │         ▼
      │    ┌─────────┐
      │    │ SKIPPED │
      │    └─────────┘
      ▼
┌─────────────┐
│ IN_PROGRESS │
└──────┬──────┘
       │
       ├──────────────┐
       ▼              ▼
┌───────────┐   ┌─────────┐
│ COMPLETED │   │ SKIPPED │
└───────────┘   └─────────┘
```
- Forward-only state transitions.
- Attempting backward transitions (e.g., `COMPLETED` -> `NOT_STARTED`) raises `ValueError: Invalid activity status transition`.
- Setting `IN_PROGRESS` records `started_at`.
- Setting `COMPLETED` or `SKIPPED` records `completed_at`.

### 5.2 Plan Auto-Transition Logic
- When any activity enters `IN_PROGRESS` or completes, a `NOT_STARTED` plan automatically moves to `IN_PROGRESS`.
- When all activities reach terminal states (`COMPLETED` or `SKIPPED`), the plan automatically transitions to `COMPLETED`.
- Manual transitions to `ABANDONED` are supported via `PATCH /api/remediation/plans/{id}/status`.

---

## 6. Question Bank Mapping & Fallback Resilience

- Practice questions linked to skills via `QuestionSkill` are queried and sorted by difficulty: `easy` -> `medium` -> `hard`.
- If a skill currently has no questions in the question bank, the engine gracefully creates `CONCEPT_REVIEW` and `GUIDED_PRACTICE` activities with `question_id = None`. The plan generation never fails due to missing question content.

---

## 7. API Reference

### 7.1 Generate Plan
- **Endpoint**: `POST /api/remediation/plans`
- **Request Body**:
  ```json
  {
    "user_id": 1,
    "target_skill_id": 2
  }
  ```
- **Response** (`201 Created`):
  ```json
  {
    "id": 1,
    "user_id": 1,
    "target_skill_id": 2,
    "target_skill_name": "FastAPI",
    "target_skill_category": "Web Development",
    "status": "NOT_STARTED",
    "total_activities": 5,
    "completed_activities": 0,
    "estimated_duration_minutes": 80,
    "progress_percentage": 0.0,
    "activities": [
      {
        "id": 1,
        "plan_id": 1,
        "skill_id": 1,
        "skill_name": "Python",
        "activity_type": "CONCEPT_REVIEW",
        "title": "Review: Python Fundamentals",
        "priority": "HIGH",
        "estimated_duration_minutes": 20,
        "status": "NOT_STARTED",
        "order_index": 0,
        "question_id": null
      }
    ]
  }
  ```

### 7.2 List User Plans
- **Endpoint**: `GET /api/remediation/plans?user_id=1`
- **Response** (`200 OK`): Array of `RemediationPlanListItem` summaries sorted by newest first.

### 7.3 Get Specific Plan
- **Endpoint**: `GET /api/remediation/plans/{plan_id}?user_id=1`
- **Response** (`200 OK`): Full `RemediationPlanRead` object with all associated activities.

### 7.4 Update Activity Status
- **Endpoint**: `PATCH /api/remediation/activities/{activity_id}?user_id=1`
- **Request Body**: `{"status": "IN_PROGRESS"}` or `{"status": "COMPLETED"}` or `{"status": "SKIPPED"}`
- **Response** (`200 OK`): Updated `RemediationActivityRead` object.

### 7.5 Update Plan Status
- **Endpoint**: `PATCH /api/remediation/plans/{plan_id}/status?user_id=1`
- **Request Body**: `{"status": "ABANDONED"}`
- **Response** (`200 OK`): Updated `RemediationPlanRead` object.

---

## 8. Verification & Test Suite

The test suite in `backend/tests/test_remediation.py` covers 20 dedicated test cases across all critical requirements:

| # | Test Case Function | Verification Scope | Status |
|---|---|---|---|
| 1 | `test_generate_plan_with_foundational_gaps` | High-priority allocation for strict RCA gap skills | **PASSED** |
| 2 | `test_generate_plan_with_adequate_prerequisites` | Low-priority revision for adequate prerequisites | **PASSED** |
| 3 | `test_generate_plan_isolated_skill` | Plan generation for skills without prerequisites | **PASSED** |
| 4 | `test_topological_dependency_ordering` | Strict Kahn's DAG ordering (prereqs before targets) | **PASSED** |
| 5 | `test_activity_priority_assignment` | Correct priority tiering (HIGH, MEDIUM, LOW) | **PASSED** |
| 6 | `test_questions_mapped_to_activities` | Real question bank question association | **PASSED** |
| 7 | `test_skill_without_questions_generates_concept_review` | Graceful fallback when question bank is empty | **PASSED** |
| 8 | `test_activity_status_transition_start` | `started_at` timestamp on transition to `IN_PROGRESS` | **PASSED** |
| 9 | `test_activity_status_transition_complete` | `completed_at` timestamp on transition to `COMPLETED` | **PASSED** |
| 10 | `test_activity_status_transition_skip` | `completed_at` timestamp on transition to `SKIPPED` | **PASSED** |
| 11 | `test_invalid_activity_status_transition` | Rejection of backward transitions (`ValueError`) | **PASSED** |
| 12 | `test_plan_progress_calculation` | Accurate progress percentage calculation | **PASSED** |
| 13 | `test_plan_auto_transition_in_progress` | Auto-advancement of plan to `IN_PROGRESS` | **PASSED** |
| 14 | `test_plan_auto_transition_completed` | Auto-advancement of plan to `COMPLETED` | **PASSED** |
| 15 | `test_plan_manual_status_update` | Valid manual plan status updates (e.g. `ABANDONED`) | **PASSED** |
| 16 | `test_invalid_plan_status_transition` | Rejection of illegal plan status transitions | **PASSED** |
| 17 | `test_user_ownership_validation` | `403 Forbidden` on cross-student plan/activity access | **PASSED** |
| 18 | `test_historical_plans_preserved` | Prior plans are not overwritten on new generation | **PASSED** |
| 19 | `test_regenerate_same_skill_creates_new_plan` | New independent plan ID on repeated target request | **PASSED** |
| 20 | `test_skill_twin_parameters_not_mutated` | Zero mutation of Skill Twin alpha, beta, and estimate | **PASSED** |
| 21 | `test_target_skill_insufficient_evidence_with_prereq_gap` | Check 1: Target has 0 responses, prereq has verified gap | **PASSED** |
| 22 | `test_skipped_activities_do_not_count_as_completed` | Check 2: SKIPPED does not count toward completed activities | **PASSED** |
| 23 | `test_plan_not_completed_if_any_activity_skipped_or_incomplete` | Check 2: Plan is NOT marked COMPLETED if any activity is skipped | **PASSED** |
| 24 | `test_repeated_completion_requests_do_not_corrupt_progress` | Check 2: Repeated completion requests are idempotent and safe | **PASSED** |

### Test Suite Totals:
- **Phase 10 Tests**: 24 passed / 24 total.
- **Full Backend Suite**: 140 passed / 140 total (0 regressions).
- **Frontend TypeScript**: 0 errors (`npx tsc --noEmit` clean).
