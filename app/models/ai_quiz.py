"""
AI Quiz — Record of every AI-generated quiz.

Each row represents one quiz session: the parameters used to generate it,
the generated questions (as JSONB), the quality score from the LLM-as-judge
node, and the completion status.

This table is separate from the teacher-created quiz system. Integration
between teacher quizzes and AI quizzes happens at the API layer, not the
data layer.

Used by:
  - AI Analytics: audit trail of what a student was tested on
  - AI Quiz Generator: stores output after the LangGraph workflow completes
"""

from sqlalchemy import Boolean, Column, Float, Integer, String, Text, DateTime

from sqlalchemy.dialects.postgresql import JSONB

from app.database.base import Base, TimestampMixin


class AIQuiz(Base, TimestampMixin):
    """A single AI-generated quiz record."""

    __tablename__ = "ai_quizzes"

    # ── Identity ──────────────────────────────────────────────────────────────
    quiz_id = Column(
        String(100), unique=True, nullable=False, index=True,
        comment="Unique quiz ID, e.g. QUIZ-A1B2C3D4E5F6",
    )

    # ── Who requested it ──────────────────────────────────────────────────────
    # Stores user_id as string from JWT token (not an FK).
    # This decouples AI tables from the user model — works with any auth system.
    user_id = Column(
        String(100), nullable=False, index=True,
        comment="user_id from JWT (string). Not a hard FK — decoupled from user tables.",
    )
    user_role = Column(
        String(50), nullable=True,
        comment="Role at time of generation: teacher, student, etc.",
    )

    # ── Generation parameters ─────────────────────────────────────────────────
    class_level = Column(String(10), comment="10 or 12")
    subject = Column(String(100))
    question_type = Column(String(50), comment="MCQ | Short Answer | Long Answer | Numerical")
    difficulty = Column(String(20), comment="Easy | Moderate | Hard")
    topic = Column(String(100), nullable=True, comment="Optional topic filter")
    num_questions = Column(Integer, default=5)

    # ── Generated output ──────────────────────────────────────────────────────
    questions = Column(
        JSONB, nullable=False,
        comment="Array of generated question objects",
    )
    quality_score = Column(
        Float, nullable=True,
        comment="0.0–1.0 from the LLM quality checker node",
    )
    quality_feedback = Column(Text, nullable=True, comment="Quality checker remarks")

    # ── Lifecycle ─────────────────────────────────────────────────────────────
    is_completed = Column(Boolean, default=False, comment="Student finished the quiz?")
    completed_at = Column(DateTime, nullable=True)

    # ── Async job tracking (Celery) ───────────────────────────────────────────
    celery_task_id = Column(
        String(100), nullable=True, index=True,
        comment="Celery task ID for async generation polling",
    )
    status = Column(
        String(30), default="pending",
        comment="pending | processing | completed | failed",
    )
    error_message = Column(Text, nullable=True, comment="Error details if failed")
