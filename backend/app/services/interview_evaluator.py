"""
app/services/interview_evaluator.py  —  Phase 14 (Audited)

Deterministic Mock Interview Answer Evaluator (no LLM dependency).

Known & Documented Scope:
  - Uses normalized lexical/concept matching + optional question.evaluation_criteria
    (key_concepts, expected_points, synonyms, problem_solving_applicable).
  - Does NOT perform semantic/LLM understanding.
  - Guards against:
      * Keyword stuffing (low lexical diversity)
      * Irrelevant long essays (length gated on technical overlap)
      * Contradictory negations of positive reference concepts
      * Empty / ultra-short unassessable responses
      * Manufacturing scores for dimensions without criteria (problem_solving_approach
        is marked None when not applicable, scaling max_score to 8.0 instead of 10.0)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from app.models.question import Question
from app.models.mock_interview import (
    EVAL_STATUS_EVALUATED,
    EVAL_STATUS_PARTIALLY_ASSESSABLE,
    EVAL_STATUS_INSUFFICIENT_EVIDENCE,
    EVAL_STATUS_UNANSWERED,
)


_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as",
    "and", "or", "but", "if", "then", "than", "that", "this", "these",
    "those", "it", "its", "they", "them", "their", "we", "you", "your",
    "can", "could", "will", "would", "should", "may", "might", "do",
    "does", "did", "have", "has", "had", "only", "which",
    "what", "when", "where", "how", "why", "who", "whom", "into", "onto",
    "also", "very", "more", "most", "such", "each", "other", "all", "any",
    "both", "used", "using", "use", "example", "creates", "create",
}

_NEGATION_TOKENS = {
    "not", "never", "no", "cannot", "cant", "can't", "doesnt", "doesn't",
    "dont", "don't", "isnt", "isn't", "arent", "aren't", "false", "impossible",
    "neither", "nor", "without",
}

_REASONING_MARKERS = {
    "because", "since", "therefore", "thus", "whereas", "while", "however",
    "allows", "ensures", "prevents", "complexity", "time", "space", "memory",
    "order", "pointer", "reference", "index", "hash", "stack", "queue",
    "tree", "graph", "tradeoff", "overhead", "invariant", "constant", "linear",
}


def _tokenize_raw(text: str) -> List[str]:
    if not text:
        return []
    return re.findall(r"[a-zA-Z0-9_+#'.-]+", text.lower())


def _tokenize_concepts(text: str) -> List[str]:
    if not text:
        return []
    raw_tokens = re.findall(r"[a-zA-Z0-9_+#]+", text.lower())
    seen: List[str] = []
    for tok in raw_tokens:
        if len(tok) >= 2 and tok not in _STOPWORDS and tok not in _NEGATION_TOKENS and tok not in seen:
            seen.append(tok)
    return seen


def _apply_synonyms(text: str, synonyms: Dict[str, str]) -> str:
    lowered = text.lower()
    for alt, canonical in (synonyms or {}).items():
        if alt and canonical:
            lowered = lowered.replace(alt.lower(), canonical.lower())
    return lowered


def _detect_contradiction(answer_raw_tokens: List[str], ref_text: str, key_concepts: List[str]) -> bool:
    """
    Detect when a student explicitly negates a key reference concept that is
    NOT negated in the reference answer/explanation.
    """
    ref_raw = set(_tokenize_raw(ref_text))
    ref_has_neg = bool(ref_raw & _NEGATION_TOKENS)
    if ref_has_neg:
        return False

    key_set = set(key_concepts)
    for idx, tok in enumerate(answer_raw_tokens):
        clean_tok = tok.strip(".,;:!?")
        if clean_tok in _NEGATION_TOKENS:
            # Look ahead up to 4 tokens for a key concept
            window = [t.strip(".,;:!?") for t in answer_raw_tokens[idx + 1 : idx + 5]]
            if any(w in key_set for w in window):
                return True
    return False


@dataclass
class EvaluationOutcome:
    evaluation_status: str
    score: Optional[float]
    max_score: float
    feedback: Dict[str, Any]
    evaluation_metadata: Dict[str, Any]


def evaluate_interview_answer(
    question: Question,
    answer_text: Optional[str],
    is_answered: bool,
    skill_names: Optional[List[str]] = None,
) -> EvaluationOutcome:
    """
    Deterministically evaluate a student's mock interview answer.
    Never manufactures a score when reference criteria are missing,
    and never rewards keyword stuffing, irrelevant length, or contradictions.
    """
    # 1. Unanswered
    if not is_answered or answer_text is None or not answer_text.strip():
        return EvaluationOutcome(
            evaluation_status=EVAL_STATUS_UNANSWERED,
            score=None,
            max_score=8.0,
            feedback={
                "technical_correctness": 0.0,
                "completeness": 0.0,
                "conceptual_understanding": 0.0,
                "explanation_quality": 0.0,
                "problem_solving_approach": None,
                "missing_concepts": [],
                "strengths": [],
                "improvement_suggestions": ["No answer was submitted for this question."],
                "reference_explanation": question.explanation or question.correct_answer,
                "confidence": "none",
            },
            evaluation_metadata={
                "evidence_sufficiency": "none",
                "criteria_used": "unanswered_check",
            },
        )

    cleaned_answer = answer_text.strip()
    ref_answer = (question.correct_answer or "").strip()
    ref_explanation = (question.explanation or "").strip()
    criteria = question.evaluation_criteria if isinstance(question.evaluation_criteria, dict) else {}

    # 2. Question lacks reference answer, explanation, AND criteria -> insufficient evidence
    if not ref_answer and not ref_explanation and not criteria.get("key_concepts"):
        return EvaluationOutcome(
            evaluation_status=EVAL_STATUS_INSUFFICIENT_EVIDENCE,
            score=None,
            max_score=8.0,
            feedback={
                "technical_correctness": None,
                "completeness": None,
                "conceptual_understanding": None,
                "explanation_quality": None,
                "problem_solving_approach": None,
                "missing_concepts": [],
                "strengths": ["Answer recorded for review."],
                "improvement_suggestions": [
                    "This question lacks an automated reference rubric; cannot assign a deterministic score."
                ],
                "reference_explanation": None,
                "confidence": "insufficient",
            },
            evaluation_metadata={
                "evidence_sufficiency": "insufficient_question_rubric",
                "criteria_used": "none",
            },
        )

    synonyms = criteria.get("synonyms") or {}
    normalized_answer = _apply_synonyms(cleaned_answer, synonyms)

    raw_tokens = _tokenize_raw(normalized_answer)
    raw_meaningful = [
        t.strip(".,;:!?")
        for t in raw_tokens
        if len(t.strip(".,;:!?")) >= 2 and t.strip(".,;:!?") not in _STOPWORDS
    ]
    answer_tokens = _tokenize_concepts(normalized_answer)
    answer_token_set = set(answer_tokens)
    word_count = len(cleaned_answer.split())

    ref_ans_tokens = _tokenize_concepts(ref_answer)
    ref_exp_tokens = _tokenize_concepts(ref_explanation)
    criteria_concepts = [c.lower() for c in (criteria.get("key_concepts") or []) if isinstance(c, str)]
    combined_ref_tokens = list(dict.fromkeys(criteria_concepts + ref_ans_tokens + ref_exp_tokens))

    exact_norm_ans = re.sub(r"\s+", " ", normalized_answer.lower())
    exact_norm_ref = re.sub(r"\s+", " ", ref_answer.lower())
    direct_ref_match = bool(exact_norm_ref and exact_norm_ref in exact_norm_ans)

    # Very short / unassessable response check
    if word_count < 3 and not direct_ref_match:
        return EvaluationOutcome(
            evaluation_status=EVAL_STATUS_INSUFFICIENT_EVIDENCE,
            score=None,
            max_score=8.0,
            feedback={
                "technical_correctness": None,
                "completeness": None,
                "conceptual_understanding": None,
                "explanation_quality": None,
                "problem_solving_approach": None,
                "missing_concepts": combined_ref_tokens[:5],
                "strengths": [],
                "improvement_suggestions": [
                    "Response is too brief to assess conceptual understanding. Provide a clear explanation."
                ],
                "reference_explanation": ref_explanation or ref_answer,
                "confidence": "insufficient",
            },
            evaluation_metadata={
                "evidence_sufficiency": "insufficient_answer_length",
                "criteria_used": "length_and_concept_check",
            },
        )

    # Keyword-stuffing detection (low lexical diversity on non-trivial length)
    lexical_diversity = (len(set(raw_meaningful)) / len(raw_meaningful)) if raw_meaningful else 1.0
    keyword_stuffing = (len(raw_meaningful) >= 8 and lexical_diversity < 0.45)

    # Contradiction detection
    contradiction = _detect_contradiction(
        raw_tokens,
        f"{ref_answer} {ref_explanation}",
        criteria_concepts or ref_ans_tokens,
    )

    # Problem-solving applicability
    problem_solving_applicable = bool(criteria.get("problem_solving_applicable")) or (
        question.difficulty in ("medium", "hard") and bool(criteria)
    )
    max_score = 10.0 if problem_solving_applicable else 8.0

    # Wrong MCQ option selected verbatim
    wrong_mcq_selected = False
    if question.options and isinstance(question.options, list) and not direct_ref_match:
        for opt in question.options:
            opt_norm = re.sub(r"\s+", " ", str(opt).strip().lower())
            if opt_norm and opt_norm != exact_norm_ref and opt_norm == exact_norm_ans:
                wrong_mcq_selected = True
                break

    matched_concepts = [t for t in combined_ref_tokens if t in answer_token_set]
    missing_concepts = [t for t in combined_ref_tokens if t not in answer_token_set]

    # 3. Dimension 1: Technical Correctness (0..2.0)
    if contradiction or wrong_mcq_selected:
        tech_score = 0.0
    elif direct_ref_match:
        tech_score = 2.0
    elif criteria_concepts:
        core_hits = len(answer_token_set & set(criteria_concepts)) / len(criteria_concepts)
        tech_score = round(min(2.0, core_hits * 2.5), 2)
    elif ref_ans_tokens:
        overlap_ans = len(answer_token_set & set(ref_ans_tokens)) / len(ref_ans_tokens)
        tech_score = round(min(2.0, overlap_ans * 2.2), 2)
    else:
        overlap_exp = len(answer_token_set & set(ref_exp_tokens)) / max(1, len(ref_exp_tokens))
        tech_score = round(min(2.0, overlap_exp * 2.5), 2)

    # 4. Dimension 2: Completeness (0..2.0)
    if contradiction or wrong_mcq_selected or tech_score == 0.0:
        completeness_score = 0.0
    elif combined_ref_tokens:
        completeness_ratio = len(matched_concepts) / len(combined_ref_tokens)
        completeness_score = round(min(2.0, completeness_ratio * 2.4), 2)
    else:
        completeness_score = 0.0

    # 5. Dimension 3: Conceptual Understanding (0..2.0)
    reasoning_hits = len(answer_token_set & _REASONING_MARKERS)
    if contradiction or wrong_mcq_selected or tech_score == 0.0:
        concept_score = 0.0
    elif keyword_stuffing:
        concept_score = 0.4
    elif tech_score >= 1.5 and (reasoning_hits >= 1 or len(matched_concepts) >= 2):
        concept_score = 2.0
    elif tech_score >= 1.0 or len(matched_concepts) >= 2:
        concept_score = 1.4
    elif len(matched_concepts) >= 1:
        concept_score = 0.8
    else:
        concept_score = 0.0

    # 6. Dimension 4: Explanation Quality (0..2.0)
    # Gated on technical relevance: long irrelevant essays or stuffed keywords get 0.0
    if contradiction or keyword_stuffing or tech_score == 0.0:
        exp_score = 0.0
    elif len(answer_tokens) >= 12 and tech_score >= 1.0:
        exp_score = 2.0
    elif len(answer_tokens) >= 7 and tech_score >= 0.5:
        exp_score = 1.5
    elif len(answer_tokens) >= 4 and tech_score >= 0.5:
        exp_score = 1.0
    else:
        exp_score = 0.4

    # 7. Dimension 5: Problem-Solving Approach (0..2.0, or None if not applicable)
    approach_score: Optional[float] = None
    if problem_solving_applicable:
        if contradiction or tech_score == 0.0:
            approach_score = 0.0
        elif keyword_stuffing:
            approach_score = 0.0
        elif reasoning_hits >= 2 and tech_score >= 1.0:
            approach_score = 2.0
        elif reasoning_hits >= 1 or (tech_score >= 1.5 and len(answer_tokens) >= 6):
            approach_score = 1.5
        elif tech_score >= 0.8:
            approach_score = 1.0
        else:
            approach_score = 0.2

    total_score = round(
        min(
            max_score,
            tech_score + completeness_score + concept_score + exp_score + (approach_score or 0.0),
        ),
        2,
    )

    if keyword_stuffing:
        eval_status = EVAL_STATUS_PARTIALLY_ASSESSABLE
        confidence = "low"
    else:
        eval_status = EVAL_STATUS_EVALUATED
        confidence = "high" if (criteria or (ref_answer and ref_explanation)) else "moderate"

    is_dsa = any(
        s.lower() in {"arrays", "hashing", "linked lists", "stacks", "queues", "trees", "graphs", "dynamic programming"}
        for s in (skill_names or [])
    )

    strengths: List[str] = []
    if not contradiction and not keyword_stuffing:
        if tech_score >= 1.5:
            strengths.append("Core technical concepts align with the reference criteria.")
        if len(matched_concepts) >= 2:
            strengths.append(f"Addressed key concepts: {', '.join(matched_concepts[:4])}.")
        if exp_score >= 1.5:
            strengths.append("Structured explanation with distinct technical terms.")

    suggestions: List[str] = []
    if contradiction:
        suggestions.append("Your answer appears to contradict a core reference statement; review the underlying principle.")
    if keyword_stuffing:
        suggestions.append("Repeated keywords detected without sufficient explanation; write complete technical sentences.")
    if tech_score < 1.5 and not contradiction:
        suggestions.append("Ensure core technical terminology and primary definitions are stated accurately.")
    if missing_concepts and not contradiction:
        suggestions.append(f"Consider covering: {', '.join(missing_concepts[:5])}.")
    if is_dsa:
        suggestions.append(
            "Note: Mock interview evaluates conceptual explanation only; runtime code correctness is verified in the Coding Environment."
        )

    return EvaluationOutcome(
        evaluation_status=eval_status,
        score=total_score,
        max_score=max_score,
        feedback={
            "technical_correctness": tech_score,
            "completeness": completeness_score,
            "conceptual_understanding": concept_score,
            "explanation_quality": exp_score,
            "problem_solving_approach": approach_score,
            "missing_concepts": missing_concepts[:6],
            "strengths": strengths,
            "improvement_suggestions": suggestions,
            "reference_explanation": ref_explanation or ref_answer,
            "confidence": confidence,
        },
        evaluation_metadata={
            "evidence_sufficiency": "sufficient" if eval_status == EVAL_STATUS_EVALUATED else "partial",
            "criteria_used": "deterministic_rubric_v2",
            "matched_concepts_count": len(matched_concepts),
            "reference_concepts_count": len(combined_ref_tokens),
            "keyword_stuffing_detected": keyword_stuffing,
            "contradiction_detected": contradiction,
            "wrong_mcq_selected": wrong_mcq_selected,
            "lexical_diversity": round(lexical_diversity, 3),
            "dsa_conceptual_only_note": is_dsa,
        },
    )
