"""
AI Analytics API Routes — Dashboard data and on-demand analytics triggers.

Endpoints:
  GET  /dashboard           — Full analytics dashboard for the student
  GET  /topic/{topic}       — Detailed breakdown for a single topic
  POST /refresh             — Manually trigger analytics recalculation
  GET  /leaderboard         — Class leaderboard (top performers by accuracy)

The analytics workflow runs automatically after every quiz completion
(see quiz_gen.py /complete endpoint). These endpoints let the student
view the results and optionally force a refresh.
"""

import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, text as sa_text

from app.api.dependencies import get_current_user
from app.database.session import SessionLocal
from app.models.ai_learning_profile import AILearningProfile
from app.models.ai_student_response import AIStudentResponse
from app.schemas.ai_analytics import (
    AnalyticsDashboardResponse,
    LearningProfileResponse,
    TopicBreakdown,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ── GET /dashboard — Full analytics dashboard ──────────────────────────────

@router.get("/dashboard", response_model=AnalyticsDashboardResponse)
def get_dashboard(
    current_user: dict = Depends(get_current_user),
):
    """
    Return the student's complete analytics dashboard.

    Includes:
      - Learning profile (accuracy, difficulty, mastered/struggling topics)
      - Per-topic breakdown (accuracy, avg time, confidence, recent trend)
      - AI-generated insights and recommendations

    If no profile exists yet (student hasn't completed any quizzes),
    returns a message indicating this.
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        # ── Fetch learning profile ───────────────────────────────────────
        profile = (
            db.query(AILearningProfile)
            .filter(AILearningProfile.user_id == user_id)
            .first()
        )

        if not profile:
            return AnalyticsDashboardResponse(
                success=True,
                profile=None,
                topic_breakdown=[],
                message="No analytics data yet. Complete a quiz to see your dashboard!",
            )

        profile_data = LearningProfileResponse(
            user_id=profile.user_id,
            overall_accuracy=profile.overall_accuracy or 0.0,
            total_quizzes_taken=profile.total_quizzes_taken or 0,
            total_questions_answered=profile.total_questions_answered or 0,
            avg_time_per_question=profile.avg_time_per_question or 0.0,
            topics_mastered=profile.topics_mastered or [],
            topics_struggling=profile.topics_struggling or [],
            current_difficulty=profile.current_difficulty or "Easy",
            recommended_topics=profile.recommended_topics or [],
            strengths=profile.strengths or {},
            weaknesses=profile.weaknesses or {},
            insights=profile.insights or {},
        )

        # ── Per-topic breakdown from student responses ───────────────────
        topic_breakdown = _get_topic_breakdown(db, user_id)

        return AnalyticsDashboardResponse(
            success=True,
            profile=profile_data,
            topic_breakdown=topic_breakdown,
        )

    except Exception as exc:
        logger.error("Dashboard fetch failed: user=%s err=%s", user_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load dashboard")
    finally:
        db.close()


# ── GET /topic/{topic} — Single topic deep-dive ───────────────────────────

@router.get("/topic/{topic}", response_model=TopicBreakdown)
def get_topic_detail(
    topic: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Detailed analytics for a single topic.

    Returns accuracy, average time, confidence, and recent trend
    for the specified topic.
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        result = db.execute(
            sa_text("""
                SELECT
                    COUNT(*)                                              AS total_questions,
                    ROUND(AVG(CASE WHEN is_correct THEN 1.0 ELSE 0.0 END) * 100, 1)
                                                                          AS accuracy_pct,
                    ROUND(AVG(time_taken_seconds)::numeric, 1)           AS avg_time_secs,
                    ROUND(AVG(confidence_level)::numeric, 1)             AS avg_confidence,
                    COUNT(DISTINCT DATE(created_at))                      AS days_practiced,
                    ROUND(
                        AVG(
                            CASE WHEN created_at > NOW() - INTERVAL '7 days'
                                 THEN CASE WHEN is_correct THEN 1.0 ELSE 0.0 END
                                 ELSE NULL
                            END
                        ) * 100, 1
                    )                                                     AS recent_accuracy_pct
                FROM ai_student_responses
                WHERE user_id = :user_id
                  AND metadata->>'topic' = :topic
            """),
            {"user_id": user_id, "topic": topic},
        )
        row = result.fetchone()

        if not row or row[0] == 0:
            raise HTTPException(
                status_code=404,
                detail=f"No data found for topic '{topic}'.",
            )

        return TopicBreakdown(
            topic=topic,
            total_questions=row[0] or 0,
            accuracy_pct=float(row[1]) if row[1] is not None else None,
            avg_time_secs=float(row[2]) if row[2] is not None else None,
            avg_confidence=float(row[3]) if row[3] is not None else None,
            days_practiced=row[4] or 0,
            recent_accuracy_pct=float(row[5]) if row[5] is not None else None,
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Topic detail failed: user=%s topic=%s err=%s", user_id, topic, exc)
        raise HTTPException(status_code=500, detail="Failed to load topic data")
    finally:
        db.close()


# ── POST /refresh — Manually trigger analytics ────────────────────────────

@router.post("/refresh")
def refresh_analytics(
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    """
    Manually trigger the analytics workflow for the current student.

    Normally analytics runs automatically after quiz completion. This
    endpoint lets the student (or frontend) force a refresh if needed.

    The workflow runs in the background — the response is immediate.
    """
    user_id = current_user["user_id"]

    background_tasks.add_task(_run_analytics_background, user_id)

    return {
        "success": True,
        "message": "Analytics refresh started. Check back in a few seconds.",
    }


# ── GET /leaderboard — Class leaderboard ──────────────────────────────────

@router.get("/leaderboard")
def get_leaderboard(
    limit: int = Query(10, ge=1, le=50, description="Top N students"),
    current_user: dict = Depends(get_current_user),
):
    """
    Return a leaderboard of top students by overall accuracy.

    Only shows students who have completed at least 3 quizzes to avoid
    noise from single-quiz outliers.

    NOTE: user_ids are returned as-is. The frontend should resolve them
    to display names via the user service.
    """
    db = SessionLocal()

    try:
        profiles = (
            db.query(AILearningProfile)
            .filter(AILearningProfile.total_quizzes_taken >= 3)
            .order_by(AILearningProfile.overall_accuracy.desc())
            .limit(limit)
            .all()
        )

        return {
            "success": True,
            "leaderboard": [
                {
                    "rank": idx + 1,
                    "user_id": p.user_id,
                    "overall_accuracy": round((p.overall_accuracy or 0) * 100, 1),
                    "total_quizzes": p.total_quizzes_taken or 0,
                    "total_questions": p.total_questions_answered or 0,
                    "current_difficulty": p.current_difficulty or "Easy",
                }
                for idx, p in enumerate(profiles)
            ],
        }

    except Exception as exc:
        logger.error("Leaderboard fetch failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load leaderboard")
    finally:
        db.close()


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get_topic_breakdown(db, user_id: str) -> list[TopicBreakdown]:
    """
    Aggregate per-topic stats from ai_student_responses.

    Groups by the 'topic' field in the JSONB metadata column.
    Returns a list of TopicBreakdown models sorted by total questions desc.
    """
    try:
        result = db.execute(
            sa_text("""
                SELECT
                    metadata->>'topic'                                    AS topic,
                    COUNT(*)                                              AS total_questions,
                    ROUND(AVG(CASE WHEN is_correct THEN 1.0 ELSE 0.0 END) * 100, 1)
                                                                          AS accuracy_pct,
                    ROUND(AVG(time_taken_seconds)::numeric, 1)           AS avg_time_secs,
                    ROUND(AVG(confidence_level)::numeric, 1)             AS avg_confidence,
                    COUNT(DISTINCT DATE(created_at))                      AS days_practiced,
                    ROUND(
                        AVG(
                            CASE WHEN created_at > NOW() - INTERVAL '7 days'
                                 THEN CASE WHEN is_correct THEN 1.0 ELSE 0.0 END
                                 ELSE NULL
                            END
                        ) * 100, 1
                    )                                                     AS recent_accuracy_pct
                FROM ai_student_responses
                WHERE user_id = :user_id
                  AND metadata->>'topic' IS NOT NULL
                GROUP BY metadata->>'topic'
                ORDER BY COUNT(*) DESC
            """),
            {"user_id": user_id},
        )

        return [
            TopicBreakdown(
                topic=row[0] or "Unknown",
                total_questions=row[1] or 0,
                accuracy_pct=float(row[2]) if row[2] is not None else None,
                avg_time_secs=float(row[3]) if row[3] is not None else None,
                avg_confidence=float(row[4]) if row[4] is not None else None,
                days_practiced=row[5] or 0,
                recent_accuracy_pct=float(row[6]) if row[6] is not None else None,
            )
            for row in result.fetchall()
        ]

    except Exception as exc:
        logger.warning("Topic breakdown query failed: %s", exc)
        return []


def _run_analytics_background(user_id: str) -> None:
    """Background task that runs the analytics workflow."""
    try:
        from app.ai.analytics.workflow import analytics_workflow
        analytics_workflow.invoke({"user_id": user_id})
        logger.info("Analytics refresh completed for user=%s", user_id)
    except Exception as exc:
        logger.error("Analytics refresh failed for user=%s: %s", user_id, exc)
