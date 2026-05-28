"""
Node 1: Data Aggregator — Compute all performance metrics using SQL.

Why SQL instead of Python:
  Aggregating 1000 responses in SQL is ~10ms.  Fetching all rows into Python
  and aggregating there would be ~500ms + memory cost.  PostgreSQL's aggregate
  functions and window functions are purpose-built for this.

Computes:
  - Per-topic: accuracy %, avg time, avg confidence, days practiced, recent trend
  - Overall: total accuracy, total questions, quizzes taken, avg time
"""

import logging

from sqlalchemy import text as sa_text

from app.ai.analytics.state import AnalyticsState
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)


def aggregate_performance(state: AnalyticsState) -> dict:
    """
    Run SQL aggregations on the student's response history.

    Returns ``topic_stats`` and ``overall`` dicts that downstream nodes use
    for classification and insight generation.
    """
    user_id = state["user_id"]
    db = SessionLocal()

    try:
        # ── Per-topic stats ───────────────────────────────────────────────
        result = db.execute(
            sa_text("""
                SELECT
                    COALESCE(metadata->>'topic', 'Unknown')               AS topic,
                    COUNT(*)                                              AS total_questions,
                    ROUND(100.0 * SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)
                          / COUNT(*), 1)                                  AS accuracy_pct,
                    ROUND(AVG(time_taken_seconds)::numeric, 1)            AS avg_time_secs,
                    ROUND(AVG(confidence_level)::numeric, 2)              AS avg_confidence,
                    COUNT(DISTINCT DATE(created_at))                      AS days_practiced,
                    ROUND(100.0 * SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)
                          FILTER (WHERE created_at > NOW() - INTERVAL '7 days')
                          / NULLIF(COUNT(*) FILTER (
                              WHERE created_at > NOW() - INTERVAL '7 days'), 0), 1)
                                                                          AS recent_accuracy_pct
                FROM ai_student_responses
                WHERE user_id = :user_id
                GROUP BY metadata->>'topic'
                ORDER BY accuracy_pct ASC
            """),
            {"user_id": user_id},
        )
        rows = result.fetchall()
        columns = result.keys()
        topic_stats = [dict(zip(columns, row)) for row in rows]

        # ── Overall stats ─────────────────────────────────────────────────
        result = db.execute(
            sa_text("""
                SELECT
                    COUNT(*)                                              AS total_questions,
                    ROUND(100.0 * SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)
                          / NULLIF(COUNT(*), 0), 1)                       AS overall_accuracy,
                    ROUND(AVG(time_taken_seconds)::numeric, 1)            AS avg_time,
                    COUNT(DISTINCT quiz_id)                               AS quizzes_taken
                FROM ai_student_responses
                WHERE user_id = :user_id
            """),
            {"user_id": user_id},
        )
        row = result.fetchone()
        overall_columns = result.keys()
        overall = dict(zip(overall_columns, row)) if row else {}

        logger.info(
            "Analytics aggregation: user=%s topics=%d total_questions=%s accuracy=%s%%",
            user_id, len(topic_stats),
            overall.get("total_questions", 0),
            overall.get("overall_accuracy", 0),
        )

        return {"topic_stats": topic_stats, "overall": overall}

    except Exception as exc:
        logger.error("Analytics aggregation failed: %s", exc, exc_info=True)
        return {"topic_stats": [], "overall": {}}

    finally:
        db.close()
