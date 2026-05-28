"""
Node 3: Insight Generator — Claude Sonnet produces student-readable insights.

Why LLM for this:
  Raw percentages are accurate but not actionable.  A student needs
  "Focus on Gravity this week because your accuracy dropped from 70%
  to 45% in the last 7 days" — not just "Gravity: 45%".

  Claude Sonnet has the reasoning ability to:
  - Identify the single most important topic to focus on
  - Create a concrete weekly plan
  - Predict improvement trajectories
  - Frame feedback encouragingly without being dishonest
"""

import json
import logging
import time

from app.ai.clients import get_anthropic_client
from app.ai.analytics.prompts import INSIGHT_SYSTEM_PROMPT, build_insight_prompt
from app.ai.analytics.state import AnalyticsState
from app.core.config import settings

logger = logging.getLogger(__name__)


def generate_insights(state: AnalyticsState) -> dict:
    """
    Call Claude Sonnet to generate structured student insights.

    Returns ``insights`` — a dict with headline, priority_topic,
    weekly_plan, strengths, recommendations, etc.

    Falls back to a minimal default if the LLM call fails.
    """
    overall = state.get("overall", {})
    total_q = overall.get("total_questions", 0)

    # Skip LLM call if the student has too few responses for meaningful insights
    if not total_q or int(total_q) < 5:
        logger.info(
            "Skipping insight generation — only %s questions answered", total_q,
        )
        return {
            "insights": {
                "headline": "Keep practising! Complete a few more quizzes for personalised insights.",
                "recommendations": ["Take at least 5 quizzes to unlock detailed analytics."],
            }
        }

    user_prompt = build_insight_prompt(
        overall=overall,
        topic_stats=state.get("topic_stats", []),
        mastered=state.get("mastered", []),
        developing=state.get("developing", []),
        struggling=state.get("struggling", []),
    )

    client = get_anthropic_client()
    start_time = time.time()

    try:
        message = client.messages.create(
            model=settings.AI_ANALYTICS_MODEL,
            max_tokens=1024,
            system=INSIGHT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )

        elapsed_ms = int((time.time() - start_time) * 1000)
        response_text = message.content[0].text.strip()

        # Strip markdown fences if present
        if response_text.startswith("```"):
            response_text = response_text.split("```")[1]
            if response_text.startswith("json"):
                response_text = response_text[4:]
            response_text = response_text.strip()

        insights = json.loads(response_text)

        logger.info(
            "Insights generated in %dms: headline='%s' priority='%s'",
            elapsed_ms,
            insights.get("headline", "")[:60],
            insights.get("priority_topic", ""),
        )

        return {"insights": insights}

    except json.JSONDecodeError as exc:
        logger.warning("Insight JSON parse error: %s", exc)
        return {
            "insights": {
                "headline": "Keep practising!",
                "recommendations": ["Complete more quizzes for detailed insights."],
            }
        }

    except Exception as exc:
        logger.error("Insight generation failed: %s", exc, exc_info=True)
        return {
            "insights": {
                "headline": "Analytics temporarily unavailable.",
                "recommendations": [],
            }
        }
