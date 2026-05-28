"""
Node 2: Gap Classifier — Classify topics and set adaptive difficulty.

Classification bands:
  - Mastered (>80%):    skip in future quizzes, or use as warm-up
  - Developing (50-80%): include in next quiz, tutor available on demand
  - Struggling (<50%):  priority topic, generate targeted drill quiz

Adaptive difficulty logic:
  - Overall > 80% → upgrade to Hard
  - Overall 50-80% → set to Moderate
  - Overall < 50% → downgrade to Easy

These thresholds are calibrated for CBSE board exam context.  A student
who consistently scores 80%+ on "Moderate" questions is ready for "Hard".
"""

import logging

from app.ai.analytics.state import AnalyticsState

logger = logging.getLogger(__name__)


def classify_gaps(state: AnalyticsState) -> dict:
    """
    Classify each topic and determine the new adaptive difficulty.

    Pure computation — no DB or LLM calls.  Fast and deterministic.
    """
    mastered: list[str] = []
    developing: list[str] = []
    struggling: list[str] = []

    for topic in state.get("topic_stats", []):
        acc = float(topic.get("accuracy_pct") or 0)
        topic_name = topic.get("topic", "Unknown")

        if acc >= 80:
            mastered.append(topic_name)
        elif acc >= 50:
            developing.append(topic_name)
        else:
            struggling.append(topic_name)

    # ── Adaptive difficulty ───────────────────────────────────────────────
    overall_acc = float(state.get("overall", {}).get("overall_accuracy") or 0)

    if overall_acc >= 80:
        new_difficulty = "Hard"
    elif overall_acc >= 50:
        new_difficulty = "Moderate"
    else:
        new_difficulty = "Easy"

    logger.info(
        "Gap classification: mastered=%d developing=%d struggling=%d → difficulty=%s",
        len(mastered), len(developing), len(struggling), new_difficulty,
    )

    return {
        "mastered": mastered,
        "developing": developing,
        "struggling": struggling,
        "new_difficulty": new_difficulty,
    }
