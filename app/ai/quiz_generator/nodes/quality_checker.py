"""
Node 5: Quality Checker — LLM-as-judge to score generated questions.

Why needed:
  Claude occasionally generates questions that are mislabelled difficulty
  (a Hard question tagged as Easy), or MCQs with two correct answers, or
  explanations that are wrong.  Rather than shipping bad content to students,
  we score the output and auto-retry if it fails the threshold.

Uses Claude Haiku (not Sonnet) for the quality check — it's cheaper and
fast enough for simple scoring tasks.

If quality_score < threshold AND retry_count < max_retries, the workflow
loops back to the generator node for another attempt.
"""

import json
import logging
import time

from app.ai.clients import get_anthropic_client
from app.ai.quiz_generator.prompts import build_quality_check_prompt
from app.ai.quiz_generator.state import QuizState
from app.core.config import settings

logger = logging.getLogger(__name__)


def check_quality(state: QuizState) -> dict:
    """
    Score the generated questions on 5 dimensions (100 total).

    Returns ``quality_score`` (0.0–1.0) and ``quality_feedback`` (string).
    On parse failure, defaults to 0.5 (assume acceptable) to avoid
    infinite retry loops.
    """
    questions = state.get("generated_questions", [])

    if not questions:
        logger.warning("No questions to check — scoring as 0.0")
        return {
            "quality_score": 0.0,
            "quality_feedback": "No questions were generated",
        }

    eval_prompt = build_quality_check_prompt(
        question_type=state["question_type"],
        class_level=state["class_level"],
        subject=state["subject"],
        difficulty=state["difficulty"],
        questions_json=json.dumps(questions, indent=2),
    )

    client = get_anthropic_client()
    start_time = time.time()

    try:
        message = client.messages.create(
            model=settings.AI_QUALITY_CHECK_MODEL,
            max_tokens=512,
            messages=[{"role": "user", "content": eval_prompt}],
        )

        elapsed_ms = int((time.time() - start_time) * 1000)
        response_text = message.content[0].text.strip()

        # Strip markdown fences if present
        if response_text.startswith("```"):
            response_text = response_text.split("```")[1]
            if response_text.startswith("json"):
                response_text = response_text[4:]
            response_text = response_text.strip()

        evaluation = json.loads(response_text)
        score = evaluation.get("total_score", 50) / 100.0
        feedback = evaluation.get("feedback", "")

        logger.info(
            "Quality check: score=%.2f pass=%s feedback='%s' (%dms)",
            score, score >= settings.AI_QUIZ_QUALITY_THRESHOLD,
            feedback[:100], elapsed_ms,
        )

        return {
            "quality_score": score,
            "quality_feedback": feedback,
        }

    except (json.JSONDecodeError, KeyError) as exc:
        logger.warning(
            "Quality check parse error: %s — defaulting to 0.5", exc,
        )
        return {
            "quality_score": 0.5,
            "quality_feedback": f"Evaluation parse error: {exc}",
        }

    except Exception as exc:
        logger.error("Quality check failed: %s", exc, exc_info=True)
        return {
            "quality_score": 0.5,
            "quality_feedback": f"Quality check error: {exc}",
        }
