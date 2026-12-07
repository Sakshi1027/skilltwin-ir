"""
app/services/skill_twin_service.py
Phase 7 — Dynamic Skill Twin

Beta-Bernoulli Bayesian knowledge estimation with separate performance dimensions.

ALGORITHM
---------
Prior: alpha_0 = 2, beta_0 = 2  (weak, neutral prior — equivalent to 4 pseudo-observations)

For each eligible answered response for skill s:
  if correct  → alpha += 1
  if incorrect→ beta  += 1

Knowledge estimate (posterior mean):
  K = alpha / (alpha + beta)

Posterior variance:
  Var(K) = (alpha * beta) / ((alpha + beta)^2 * (alpha + beta + 1))

Uncertainty (posterior standard deviation):
  uncertainty = sqrt(Var(K))

Observed response count:
  n = alpha + beta - 4     # subtracts the initial 4 prior pseudo-observations

ELIGIBILITY RULES
-----------------
A response is eligible if ALL of the following hold:
  1. It belongs to a valid assessment session owned by the student.
  2. is_answered is True  (skipped questions must NOT contribute evidence).
  3. skill_twin_processed is False  (idempotency: never count the same response twice).
  4. The question maps to the skill via question_skills.

PERFORMANCE DIMENSIONS
----------------------
  knowledge_estimate  — Bayesian posterior mean (this file)
  time_efficiency     — median response_time_seconds across eligible answered responses
                        (raw seconds; no calibrated expected-time baseline in Phase 7)
  error_stability     — fraction of responses NOT classified by error_type;
                        UNAVAILABLE if error_type is never populated
  hint_dependency     — eligible answered attempts that used hints / total eligible answered
                        UNAVAILABLE if hint tracking is not supported
  retention           — requires ≥2 sessions separated by MIN_RETENTION_GAP_HOURS (24h default)
                        UNAVAILABLE from single-session data
  pressure_performance— requires explicitly timed sessions (not implemented in Phase 7)
                        UNAVAILABLE

RESUME EVIDENCE SEPARATION
---------------------------
Resume-detected skills (student_skills.source='resume') are NOT processed here.
Only evaluated student responses update alpha/beta.

IDEMPOTENCY
-----------
response.skill_twin_processed is set to True atomically within the same DB transaction
that updates skill_states.  On a retried POST, the response already exists in the DB and
its skill_twin_processed flag is already True, so the Skill Twin update is skipped.
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Any

from sqlalchemy.orm import Session

from app.models.skill_state import SkillState
from app.models.response import Response
from app.models.assessment import AssessmentSession
from app.models.question_skill import QuestionSkill
from app.models.skill import Skill

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PRIOR_ALPHA: Decimal = Decimal("2.0")
PRIOR_BETA:  Decimal = Decimal("2.0")

# Minimum time gap between sessions to count as a retention measurement
MIN_RETENTION_GAP_HOURS: int = 24

# Evidence availability statuses
STATUS_AVAILABLE   = "available"
STATUS_INSUFFICIENT= "insufficient_evidence"
STATUS_UNSUPPORTED = "not_yet_supported"

# ---------------------------------------------------------------------------
# Internal maths helpers
# ---------------------------------------------------------------------------

def _compute_knowledge(alpha: Decimal, beta: Decimal) -> tuple[float, float]:
    """
    Returns (knowledge_estimate, uncertainty) from alpha and beta.

    knowledge_estimate = alpha / (alpha + beta)
    uncertainty        = sqrt((alpha * beta) / ((alpha + beta)^2 * (alpha + beta + 1)))
    """
    a = float(alpha)
    b = float(beta)
    total = a + b
    k = a / total
    var = (a * b) / (total ** 2 * (total + 1))
    return k, math.sqrt(var)


def _observed_count(alpha: Decimal, beta: Decimal) -> int:
    """n = alpha + beta - 4  (removes the two prior pseudo-observations per parameter)."""
    return max(0, int(round(float(alpha + beta - PRIOR_ALPHA - PRIOR_BETA))))


# ---------------------------------------------------------------------------
# CRUD helpers
# ---------------------------------------------------------------------------

def get_or_create_skill_state(db: Session, user_id: int, skill_id: int) -> SkillState:
    """
    Retrieve existing SkillState for (user_id, skill_id) or create a new one
    with the neutral Bayesian prior (alpha=2, beta=2, K=0.5).
    """
    state = (
        db.query(SkillState)
        .filter(SkillState.user_id == user_id, SkillState.skill_id == skill_id)
        .first()
    )
    if state is None:
        k, unc = _compute_knowledge(PRIOR_ALPHA, PRIOR_BETA)
        state = SkillState(
            user_id=user_id,
            skill_id=skill_id,
            alpha=PRIOR_ALPHA,
            beta=PRIOR_BETA,
            knowledge_estimate=Decimal(str(k)),
            uncertainty=Decimal(str(unc)),
            observed_response_count=0,
        )
        db.add(state)
        db.flush()   # get id without committing
    return state


# ---------------------------------------------------------------------------
# Bayesian update
# ---------------------------------------------------------------------------

def update_bayesian_knowledge(
    db: Session,
    state: SkillState,
    is_correct: bool,
) -> SkillState:
    """
    Apply one Bernoulli observation to (alpha, beta) and recompute derived fields.
    Does NOT commit — caller must commit.
    """
    if is_correct:
        state.alpha = state.alpha + Decimal("1")
    else:
        state.beta = state.beta + Decimal("1")

    k, unc = _compute_knowledge(state.alpha, state.beta)
    state.knowledge_estimate      = Decimal(str(round(k,   6)))
    state.uncertainty             = Decimal(str(round(unc, 6)))
    state.observed_response_count = _observed_count(state.alpha, state.beta)
    state.updated_at              = datetime.now(timezone.utc)
    return state


# ---------------------------------------------------------------------------
# Performance dimensions
# ---------------------------------------------------------------------------

def _get_eligible_responses_for_skill(
    db: Session, user_id: int, skill_id: int
) -> List[Response]:
    """
    Return all answered (is_answered=True) responses for questions mapped to skill_id,
    where the session belongs to user_id.
    """
    return (
        db.query(Response)
        .join(AssessmentSession, Response.assessment_session_id == AssessmentSession.id)
        .join(QuestionSkill, QuestionSkill.question_id == Response.question_id)
        .filter(
            AssessmentSession.user_id == user_id,
            QuestionSkill.skill_id   == skill_id,
            Response.is_answered     == True,       # noqa: E712
        )
        .distinct()
        .order_by(Response.submitted_at.asc())
        .all()
    )


def update_performance_dimensions(
    db: Session,
    state: SkillState,
    user_id: int,
) -> SkillState:
    """
    Recompute all performance dimensions for the given SkillState from scratch.
    Safe to call after every response update.
    Does NOT commit — caller must commit.
    """
    responses = _get_eligible_responses_for_skill(db, user_id, state.skill_id)

    if not responses:
        return state  # nothing to compute yet

    # ---- Time efficiency ---------------------------------------------------
    # We store median response time in seconds as the raw aggregate.
    # No calibrated expected-time baseline exists in Phase 7.
    times = [r.response_time_seconds for r in responses if r.response_time_seconds is not None]
    if times:
        state.time_efficiency = float(statistics.median(times))

    # ---- Hint dependency ---------------------------------------------------
    # Hint tracking is not yet implemented in assessment or question models.
    # Set to -1.0 as sentinel: not yet supported.
    state.hint_dependency = -1.0

    # ---- Error stability ---------------------------------------------------
    # Meaningful only when error_type is actually populated.
    # Set to -1.0 as sentinel when no error classifications exist.
    classified = [r for r in responses if r.error_type is not None]
    if classified:
        # error_stability = fraction of responses WITHOUT a classification (no error)
        # (higher = fewer classified errors)
        no_error = sum(1 for r in responses if r.error_type is None)
        state.error_stability = no_error / len(responses)
    else:
        state.error_stability = -1.0  # sentinel: no error classifications available

    # ---- Retention ---------------------------------------------------------
    # Requires responses from ≥2 sessions separated by ≥MIN_RETENTION_GAP_HOURS.
    # The earliest session containing eligible answered responses serves as the
    # baseline session. Only sessions starting ≥24 hours after this baseline
    # provide retention evidence. Inactivity does NOT infer forgetting.
    session_ids = list({r.assessment_session_id for r in responses})
    if len(session_ids) < 2:
        state.retention = -1.0
    else:
        # Normalize timezone-awareness so SQLite (naive) and Postgres (aware) both work
        def _as_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
            if dt is None:
                return None
            if dt.tzinfo is not None:
                return dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt

        # Find sessions ordered chronologically by started_at
        sessions = (
            db.query(AssessmentSession)
            .filter(AssessmentSession.id.in_(session_ids))
            .order_by(AssessmentSession.started_at.asc())
            .all()
        )
        baseline_session = sessions[0]
        base_dt = _as_utc_naive(baseline_session.started_at)
        if not base_dt:
            state.retention = -1.0
        else:
            gap_threshold = timedelta(hours=MIN_RETENTION_GAP_HOURS)
            delayed_sessions = [
                s for s in sessions[1:]
                if s.started_at and (_as_utc_naive(s.started_at) - base_dt) >= gap_threshold
            ]
            if not delayed_sessions:
                state.retention = -1.0
            else:
                delayed_session_ids = {s.id for s in delayed_sessions}
                delayed_responses = [
                    r for r in responses
                    if r.assessment_session_id in delayed_session_ids
                ]
                if delayed_responses:
                    correct = sum(1 for r in delayed_responses if r.is_correct)
                    state.retention = correct / len(delayed_responses)
                else:
                    state.retention = -1.0

    # ---- Pressure performance ----------------------------------------------
    # Not available in Phase 7: assessment_sessions has no is_timed field.
    state.pressure_performance = -1.0  # sentinel: not yet supported

    return state


# ---------------------------------------------------------------------------
# Main entry point: process one response
# ---------------------------------------------------------------------------

def process_response_for_skill_twin(
    db: Session,
    response: Response,
) -> None:
    """
    Called immediately after a Response is persisted to the database.

    Idempotency: If response.skill_twin_processed is already True, this is a
    no-op. This handles retried requests that reach the DB after the first
    commit.

    For each skill associated with the question:
      1. get_or_create_skill_state
      2. If is_answered, update Bayesian knowledge
      3. Update performance dimensions
      4. Mark response as processed

    All changes are flushed but NOT committed — the caller (the router) must
    commit the transaction.
    """
    # Idempotency guard — do nothing if already processed
    if response.skill_twin_processed:
        return

    # Eligibility: must be answered (not skipped)
    if not response.is_answered:
        response.skill_twin_processed = True  # mark so we don't re-check
        return

    # Retrieve session to get user_id
    session = db.query(AssessmentSession).filter(
        AssessmentSession.id == response.assessment_session_id
    ).first()
    if session is None:
        return  # orphaned response — skip

    user_id = session.user_id

    # Find associated skills
    question_skills = (
        db.query(QuestionSkill)
        .filter(QuestionSkill.question_id == response.question_id)
        .all()
    )

    # Deduplicate skill_ids (a question could theoretically link the same skill twice)
    seen_skill_ids: set[int] = set()

    for qs in question_skills:
        if qs.skill_id in seen_skill_ids:
            continue
        seen_skill_ids.add(qs.skill_id)

        state = get_or_create_skill_state(db, user_id=user_id, skill_id=qs.skill_id)
        update_bayesian_knowledge(db, state, is_correct=response.is_correct)
        update_performance_dimensions(db, state, user_id=user_id)

    # Mark response as processed (idempotency)
    response.skill_twin_processed = True
    db.flush()


# ---------------------------------------------------------------------------
# Read: full Skill Twin for a user
# ---------------------------------------------------------------------------

def get_student_skill_twin(
    db: Session, user_id: int
) -> List[Dict[str, Any]]:
    """
    Return one record per skill state for the given user, enriched with
    skill metadata and evidence-availability annotations.
    """
    states = (
        db.query(SkillState)
        .join(Skill, SkillState.skill_id == Skill.id)
        .filter(SkillState.user_id == user_id)
        .order_by(Skill.name.asc())
        .all()
    )

    result = []
    for state in states:
        skill = state.skill

        # --- Knowledge ---------------------------------------------------------
        alpha = float(state.alpha)
        beta  = float(state.beta)
        k     = float(state.knowledge_estimate)
        unc   = float(state.uncertainty)
        n     = state.observed_response_count

        knowledge_dim = {
            "value":  round(k,   4),
            "uncertainty": round(unc, 4),
            "alpha": round(alpha, 2),
            "beta":  round(beta,  2),
            "observed_response_count": n,
            "status": STATUS_AVAILABLE if n > 0 else STATUS_INSUFFICIENT,
            "note": (
                "Bayesian posterior mean (Beta-Bernoulli, weak neutral prior α=2, β=2). "
                "Not a validated mastery or interview-readiness score."
            ),
        }

        # --- Time efficiency ---------------------------------------------------
        raw_time = float(state.time_efficiency)
        time_dim = {
            "median_response_time_seconds": round(raw_time, 1) if n > 0 else None,
            "status": STATUS_AVAILABLE if n > 0 else STATUS_INSUFFICIENT,
            "note": (
                "Median response time in seconds across eligible answered responses. "
                "No calibrated expected-time baseline exists; normalization is not performed."
            ),
        }

        # --- Error stability ---------------------------------------------------
        es_val = float(state.error_stability)
        if n == 0 or es_val < 0:
            error_dim = {
                "value": None,
                "status": STATUS_INSUFFICIENT,
                "note": "No error_type classifications recorded. Cannot compute error stability.",
            }
        else:
            error_dim = {
                "value": round(es_val, 4),
                "status": STATUS_AVAILABLE,
                "note": "Fraction of answered responses without an error_type classification.",
            }

        # --- Hint dependency --------------------------------------------------
        # Hint tracking is not yet implemented in the question bank or assessment sessions.
        # Report "not_yet_supported" with null value rather than a misleading zero.
        hint_dim = {
            "value": None,
            "status": STATUS_UNSUPPORTED,
            "note": (
                "Hint tracking is not currently supported in assessment or practice sessions."
            ),
        }

        # --- Retention --------------------------------------------------------
        ret_val = float(state.retention)
        if n == 0 or ret_val < 0:
            retention_dim = {
                "value": None,
                "status": STATUS_INSUFFICIENT,
                "note": (
                    f"Retention requires responses from ≥2 sessions separated by "
                    f"≥{MIN_RETENTION_GAP_HOURS} hours from the baseline session. Insufficient evidence."
                ),
            }
        else:
            retention_dim = {
                "value": round(ret_val, 4),
                "status": STATUS_AVAILABLE,
                "note": (
                    f"Accuracy in qualifying session(s) conducted at least {MIN_RETENTION_GAP_HOURS} "
                    f"hours after the initial baseline session."
                ),
            }

        # --- Pressure performance ---------------------------------------------
        pressure_dim = {
            "value": None,
            "status": STATUS_UNSUPPORTED,
            "note": (
                "Pressure performance requires explicitly timed assessment sessions. "
                "Not implemented in Phase 7."
            ),
        }

        result.append({
            "skill_id":              skill.id,
            "skill_name":            skill.name,
            "skill_category":        skill.category,
            "alpha":                 round(alpha, 2),
            "beta":                  round(beta,  2),
            "knowledge_estimate":    round(k,   4),
            "uncertainty":           round(unc, 4),
            "observed_response_count": n,
            "last_updated_at":       state.updated_at.isoformat() if state.updated_at else None,
            "dimensions": {
                "knowledge":          knowledge_dim,
                "time_efficiency":    time_dim,
                "error_stability":    error_dim,
                "hint_dependency":    hint_dim,
                "retention":          retention_dim,
                "pressure_performance": pressure_dim,
            },
        })

    return result


def recompute_skill_state_from_evidence(
    db: Session, user_id: int, skill_id: int
) -> Optional[SkillState]:
    """
    Recompute alpha/beta from scratch by replaying all eligible answered
    responses for (user_id, skill_id). Useful for backfill or repair.

    Does NOT commit — caller must commit.
    """
    state = get_or_create_skill_state(db, user_id=user_id, skill_id=skill_id)

    # Reset to prior
    state.alpha                   = PRIOR_ALPHA
    state.beta                    = PRIOR_BETA
    state.observed_response_count = 0

    responses = _get_eligible_responses_for_skill(db, user_id=user_id, skill_id=skill_id)
    for r in responses:
        if r.is_answered:
            update_bayesian_knowledge(db, state, is_correct=r.is_correct)

    update_performance_dimensions(db, state, user_id=user_id)
    db.flush()
    return state
