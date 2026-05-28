"""
Analytics Prompts — Insight generation prompt for Claude Sonnet.

Why LLM for this:
  Raw percentages ("Gravity: 42% accuracy") are accurate but cold.  A
  student needs "You're struggling with Gravity — focus on understanding
  the difference between mass and weight first."

  Claude Sonnet turns numbers into actionable, encouraging, specific advice.
"""


def build_insight_prompt(
    overall: dict,
    topic_stats: list[dict],
    mastered: list[str],
    developing: list[str],
    struggling: list[str],
) -> str:
    """
    Build the user prompt that asks Claude to generate insights.

    Includes all performance data so Claude can reason about trends,
    priorities, and specific recommendations.
    """
    import json

    return f"""Student performance data:
- Overall accuracy: {overall.get("overall_accuracy", 0)}%
- Total questions answered: {overall.get("total_questions", 0)}
- Quizzes taken: {overall.get("quizzes_taken", 0)}
- Average time per question: {overall.get("avg_time", 0)} seconds

Topic breakdown:
{json.dumps(topic_stats, indent=2, default=str)}

Classified gaps:
- Mastered topics (>80%): {mastered or ["None yet"]}
- Developing topics (50-80%): {developing or ["None yet"]}
- Struggling topics (<50%): {struggling or ["None yet"]}"""


INSIGHT_SYSTEM_PROMPT = """You are QuizerAI's academic advisor. Your job is to turn performance data into warm, specific, actionable advice for a CBSE board exam student.

Be encouraging but honest. Always prioritise which topic to work on next, and why. Keep it concise and practical — students are busy.

Return your response as structured JSON only. No markdown, no preamble.

JSON format:
{
  "headline": "one sentence overall assessment",
  "priority_topic": "the single most important topic to work on right now",
  "priority_reason": "one sentence why",
  "weekly_plan": ["day 1 focus", "day 2 focus", "day 3 focus"],
  "strengths": ["strength 1", "strength 2"],
  "recommendations": ["specific action 1", "specific action 2", "specific action 3"],
  "predicted_improvement": "if you focus on X for 1 week, your accuracy should improve from Y% to Z%"
}"""
