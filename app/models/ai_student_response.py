"""
AI Student Response — Every answer a student submits to an AI quiz question.

This is the primary data source for AI Analytics. Each row records:
  - Which question was answered and what the student chose
  - Whether it was correct
  - How long they took (time pressure vs. understanding)
  - Their self-reported confidence (calibration signal)

The AI Tutor also reads from this table: if a student got a question wrong,
the tutor knows their specific wrong answer and can address exactly why it's
incorrect, rather than giving a generic explanation.
"""

from sqlalchemy import Boolean, Column, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database.base import Base, TimestampMixin


class AIStudentResponse(Base, TimestampMixin):
    """A single answer submission for an AI quiz question."""

    __tablename__ = "ai_student_responses"

    # ── References ────────────────────────────────────────────────────────────
    # Using string IDs + integer IDs to keep flexibility.
    # quiz_id references ai_quizzes.id (integer PK)
    quiz_id = Column(
        Integer, nullable=False, index=True,
        comment="FK to ai_quizzes.id",
    )
    question_id = Column(
        Integer, nullable=True, index=True,
        comment="FK to ai_questions.id (NULL if question was AI-generated and not in bank)",
    )
    user_id = Column(
        String(100), nullable=False, index=True,
        comment="user_id from JWT (string). The student who answered.",
    )

    # ── Answer data ───────────────────────────────────────────────────────────
    selected_answer = Column(Text, comment="What the student chose / typed")
    is_correct = Column(Boolean, nullable=True, comment="Graded by the system")
    time_taken_seconds = Column(
        Integer, nullable=True,
        comment="How many seconds the student spent on this question",
    )
    confidence_level = Column(
        Integer, nullable=True,
        comment="Self-reported: 1 (guessing) to 5 (certain)",
    )

    # ── Context snapshot ──────────────────────────────────────────────────────
    # Named 'response_meta' in Python because SQLAlchemy's DeclarativeBase
    # reserves the attribute name 'metadata' for its own table registry.
    # The actual database column is still called 'metadata'.
    response_meta = Column(
        "metadata", JSONB, nullable=True,
        comment='Snapshot: {"topic": "Mechanics", "difficulty": "Hard", "felt_difficulty": 3}',
    )
