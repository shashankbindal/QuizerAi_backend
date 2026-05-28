"""
Node 2: Validator — Ensure all parameters are valid before hitting DB or LLM.

Why needed:
  If we pass an invalid difficulty to pgvector, the SQL returns no results.
  If we pass 0 questions, Claude generates garbage.  Fail fast with clear
  error messages that the API can return as a 400 response.
"""

import logging

from app.ai.quiz_generator.state import QuizState

logger = logging.getLogger(__name__)

# ── Valid parameter sets ──────────────────────────────────────────────────────

VALID_CLASSES = {"10", "12"}

VALID_SUBJECTS = {
    "Physics", "Chemistry", "Biology", "Mathematics",
    "Social Science", "English", "Economics", "Accountancy",
    "Business Studies", "History", "Geography", "Political Science",
}

VALID_QUESTION_TYPES = {"MCQ", "Short Answer", "Long Answer", "Numerical"}

VALID_DIFFICULTIES = {"Easy", "Moderate", "Hard"}


def validate_inputs(state: QuizState) -> dict:
    """
    Validate all quiz generation parameters.

    Returns a dict with ``validation_errors`` — an empty list if everything
    is valid, or a list of human-readable error strings if not.
    """
    errors: list[str] = []

    if state.get("class_level") not in VALID_CLASSES:
        errors.append(
            f"class_level must be '10' or '12', got '{state.get('class_level')}'"
        )

    if state.get("subject") not in VALID_SUBJECTS:
        errors.append(
            f"subject '{state.get('subject')}' is not supported. "
            f"Valid: {', '.join(sorted(VALID_SUBJECTS))}"
        )

    if state.get("question_type") not in VALID_QUESTION_TYPES:
        errors.append(
            f"question_type must be one of {sorted(VALID_QUESTION_TYPES)}, "
            f"got '{state.get('question_type')}'"
        )

    if state.get("difficulty") not in VALID_DIFFICULTIES:
        errors.append(
            f"difficulty must be one of {sorted(VALID_DIFFICULTIES)}, "
            f"got '{state.get('difficulty')}'"
        )

    num_q = state.get("num_questions", 0)
    if not (1 <= num_q <= 20):
        errors.append(f"num_questions must be between 1 and 20, got {num_q}")

    if errors:
        logger.warning("Validation failed: %s", errors)
    else:
        logger.info("Validation passed")

    return {"validation_errors": errors}
