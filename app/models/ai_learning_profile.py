"""
AI Learning Profile — Continuously-updated record of a student's learning state.

This is the "memory" of the platform. It stores:
  - Overall accuracy and quiz count
  - Which topics are mastered vs. struggling
  - Current adaptive difficulty level
  - AI-generated recommendations (from the Analytics workflow)
  - Strengths and weaknesses (as JSONB for flexibility)

Read by:
  - AI Quiz Generator: reads `current_difficulty` to auto-set difficulty
  - AI Tutor: reads `topics_struggling` to personalise explanations
  - Frontend dashboard: reads `recommended_topics` for the study plan
  - AI Analytics: writes all fields after every quiz completion

One profile per user_id (UNIQUE constraint). Created on first quiz completion.
"""

from sqlalchemy import Column, Float, Integer, String, DateTime
from sqlalchemy.dialects.postgresql import JSONB, ARRAY

from app.database.base import Base, TimestampMixin


class AILearningProfile(Base, TimestampMixin):
    """A student's learning state, updated after every quiz."""

    __tablename__ = "ai_learning_profiles"

    # ── Identity ──────────────────────────────────────────────────────────────
    user_id = Column(
        String(100), unique=True, nullable=False, index=True,
        comment="Student user_id (unique per student — one profile each)",
    )

    # ── Performance metrics ───────────────────────────────────────────────────
    overall_accuracy = Column(
        Float, default=0.0,
        comment="Fraction 0.0–1.0 (not percentage)",
    )
    total_quizzes_taken = Column(Integer, default=0)
    total_questions_answered = Column(Integer, default=0)
    avg_time_per_question = Column(
        Float, default=0.0, comment="Average seconds per question",
    )

    # ── Topic classification ──────────────────────────────────────────────────
    topics_mastered = Column(
        ARRAY(String), default=[],
        comment="Topics with > 80% accuracy",
    )
    topics_struggling = Column(
        ARRAY(String), default=[],
        comment="Topics with < 50% accuracy",
    )

    # ── Adaptive difficulty ───────────────────────────────────────────────────
    current_difficulty = Column(
        String(20), default="Easy",
        comment="Auto-set by analytics: Easy | Moderate | Hard",
    )
    optimal_question_type = Column(
        String(50), nullable=True,
        comment="Question type the student performs best on",
    )

    # ── AI-generated recommendations ──────────────────────────────────────────
    recommended_topics = Column(
        JSONB, default=[],
        comment='[{"topic": "Gravity", "priority": "high", "reason": "..."}]',
    )
    strengths = Column(JSONB, default={}, comment="AI-identified strengths")
    weaknesses = Column(JSONB, default={}, comment="AI-identified weaknesses")
    insights = Column(
        JSONB, default={},
        comment="Full AI insight payload from last analytics run",
    )

    # ── Timestamps ────────────────────────────────────────────────────────────
    last_adapted = Column(
        DateTime, nullable=True,
        comment="When difficulty was last auto-adjusted",
    )
