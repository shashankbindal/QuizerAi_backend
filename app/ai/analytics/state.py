"""
Analytics State — TypedDict shared by all 4 LangGraph nodes.

Data flows through this state as each node enriches it:
  1. aggregate → fills topic_stats and overall
  2. classify  → fills mastered, developing, struggling, new_difficulty
  3. insights  → fills insights dict
  4. update    → writes to DB, sets profile_updated = True
"""

from typing import TypedDict


class AnalyticsState(TypedDict, total=False):
    """Typed state flowing through the analytics LangGraph."""

    # ── Input ─────────────────────────────────────────────────────────────────
    user_id: str                # Student's user_id from JWT

    # ── Aggregated data (from Node 1) ─────────────────────────────────────────
    topic_stats: list[dict]     # Per-topic accuracy, time, confidence
    overall: dict               # Overall accuracy, total questions, quizzes taken

    # ── Classification (from Node 2) ──────────────────────────────────────────
    mastered: list[str]         # Topics with > 80% accuracy
    developing: list[str]       # Topics with 50–80% accuracy
    struggling: list[str]       # Topics with < 50% accuracy
    new_difficulty: str         # Adaptive difficulty: Easy | Moderate | Hard

    # ── AI Insights (from Node 3) ─────────────────────────────────────────────
    insights: dict              # Claude-generated recommendations

    # ── Output (from Node 4) ──────────────────────────────────────────────────
    profile_updated: bool       # True once the DB write succeeds
