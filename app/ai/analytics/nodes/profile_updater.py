"""
Node 4: Profile Updater — Write computed learning state to the database.

Why persist:
  - Quiz generator reads ``current_difficulty`` to auto-set difficulty
  - Tutor reads ``topics_struggling`` to personalise explanations
  - Frontend dashboard reads ``recommended_topics`` for the study plan
  - This table is the platform's "memory" of each student

Uses PostgreSQL UPSERT (INSERT ... ON CONFLICT DO UPDATE) so the first
quiz creates the profile and subsequent quizzes update it.
"""

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import text as sa_text

from app.ai.analytics.state import AnalyticsState
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)


def update_learning_profile(state: AnalyticsState) -> dict:
    """
    Write the computed analytics state to ai_learning_profiles.

    Creates the profile on first call (INSERT), updates on subsequent
    calls (ON CONFLICT DO UPDATE).

    Returns ``profile_updated: True`` on success.
    """
    user_id = state["user_id"]
    overall = state.get("overall", {})
    insights = state.get("insights", {})

    # Convert accuracy from percentage (0-100) to fraction (0.0-1.0)
    accuracy_pct = float(overall.get("overall_accuracy") or 0)
    accuracy_fraction = accuracy_pct / 100.0

    db = SessionLocal()
    try:
        db.execute(
            sa_text("""
                INSERT INTO ai_learning_profiles (
                    user_id,
                    overall_accuracy,
                    topics_mastered,
                    topics_struggling,
                    current_difficulty,
                    total_quizzes_taken,
                    total_questions_answered,
                    avg_time_per_question,
                    recommended_topics,
                    strengths,
                    weaknesses,
                    insights,
                    last_adapted,
                    created_at,
                    updated_at
                ) VALUES (
                    :user_id,
                    :accuracy,
                    :mastered,
                    :struggling,
                    :difficulty,
                    :quizzes_taken,
                    :total_questions,
                    :avg_time,
                    :recommendations,
                    :strengths,
                    :weaknesses,
                    :insights,
                    :now,
                    :now,
                    :now
                )
                ON CONFLICT (user_id) DO UPDATE SET
                    overall_accuracy        = EXCLUDED.overall_accuracy,
                    topics_mastered         = EXCLUDED.topics_mastered,
                    topics_struggling       = EXCLUDED.topics_struggling,
                    current_difficulty      = EXCLUDED.current_difficulty,
                    total_quizzes_taken     = EXCLUDED.total_quizzes_taken,
                    total_questions_answered = EXCLUDED.total_questions_answered,
                    avg_time_per_question   = EXCLUDED.avg_time_per_question,
                    recommended_topics      = EXCLUDED.recommended_topics,
                    strengths               = EXCLUDED.strengths,
                    weaknesses              = EXCLUDED.weaknesses,
                    insights                = EXCLUDED.insights,
                    last_adapted            = EXCLUDED.last_adapted,
                    updated_at              = EXCLUDED.updated_at
            """),
            {
                "user_id": user_id,
                "accuracy": accuracy_fraction,
                "mastered": state.get("mastered", []),
                "struggling": state.get("struggling", []),
                "difficulty": state.get("new_difficulty", "Easy"),
                "quizzes_taken": int(overall.get("quizzes_taken") or 0),
                "total_questions": int(overall.get("total_questions") or 0),
                "avg_time": float(overall.get("avg_time") or 0),
                "recommendations": json.dumps(insights.get("recommendations", [])),
                "strengths": json.dumps(state.get("mastered", [])),
                "weaknesses": json.dumps(state.get("struggling", [])),
                "insights": json.dumps(insights),
                "now": datetime.now(timezone.utc),
            },
        )
        db.commit()

        logger.info(
            "Learning profile updated: user=%s accuracy=%.1f%% difficulty=%s "
            "mastered=%d struggling=%d",
            user_id, accuracy_pct, state.get("new_difficulty"),
            len(state.get("mastered", [])), len(state.get("struggling", [])),
        )

        return {"profile_updated": True}

    except Exception as exc:
        db.rollback()
        logger.error("Profile update failed: %s", exc, exc_info=True)
        return {"profile_updated": False}

    finally:
        db.close()
