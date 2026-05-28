"""
Node 1: Input Collector — Normalise and clean incoming request parameters.

Why needed:
  The API receives raw strings from the frontend. Some might be slightly
  malformed ("physics" instead of "Physics", extra whitespace, etc.).
  Normalise here so all downstream nodes work with clean data.
"""

import logging

from app.ai.quiz_generator.state import QuizState

logger = logging.getLogger(__name__)


def collect_input(state: QuizState) -> dict:
    """
    Normalise input parameters.

    - Strips whitespace from all string fields
    - Title-cases the subject ("physics" → "Physics")
    - Capitalises difficulty ("easy" → "Easy")
    - Defaults num_questions to 5 if missing
    - Initialises retry_count and validation_errors
    """
    cleaned = {
        "class_level":   str(state.get("class_level", "")).strip(),
        "subject":       state.get("subject", "").strip().title(),
        "question_type": state.get("question_type", "").strip(),
        "difficulty":    state.get("difficulty", "").strip().capitalize(),
        "num_questions": int(state.get("num_questions", 5)),
        "topic":         (state.get("topic", "") or "").strip() or None,
        "retry_count":   0,
        "validation_errors": [],
    }

    logger.info(
        "Quiz input collected: class=%s subject=%s type=%s difficulty=%s n=%d topic=%s",
        cleaned["class_level"], cleaned["subject"], cleaned["question_type"],
        cleaned["difficulty"], cleaned["num_questions"], cleaned["topic"],
    )
    return cleaned
