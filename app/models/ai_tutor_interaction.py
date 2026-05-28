"""
AI Tutor Interaction — Every conversation turn with the AI Tutor.

Stores the student's question, the tutor's response, what help type was used,
and an embedding of the student's message. This enables:

  - Semantic search for "similar doubts": the tutor can find past interactions
    where a similar confusion was successfully resolved and use that as context
  - Feedback loop: the `was_helpful` flag (student-rated) filters only
    successful explanations when building future tutor context
  - Analytics: track which help types are most effective per topic
"""

from sqlalchemy import Boolean, Column, Integer, String, Text
from pgvector.sqlalchemy import Vector

from app.database.base import Base, TimestampMixin


class AITutorInteraction(Base, TimestampMixin):
    """A single tutor conversation turn (student question + AI response)."""

    __tablename__ = "ai_tutor_interactions"

    # ── References ────────────────────────────────────────────────────────────
    user_id = Column(
        String(100), nullable=False, index=True,
        comment="Student user_id from JWT",
    )
    question_id = Column(
        Integer, nullable=True, index=True,
        comment="FK to ai_questions.id — which question prompted the doubt",
    )
    quiz_id = Column(
        Integer, nullable=True,
        comment="FK to ai_quizzes.id — which quiz session this happened in",
    )
    session_id = Column(
        String(100), nullable=True, index=True,
        comment="Groups multiple turns into one conversation session",
    )

    # ── Conversation content ──────────────────────────────────────────────────
    student_message = Column(Text, nullable=False, comment="What the student asked")
    tutor_response = Column(Text, nullable=False, comment="What the AI tutor answered")

    help_type = Column(
        String(50), nullable=False, default="explanation",
        comment="hint | explanation | worked_example | rephrase | related_concept",
    )

    # ── Embedding for semantic search ─────────────────────────────────────────
    student_message_embedding = Column(
        Vector(1536), nullable=True,
        comment="Embedding of student_message for finding similar doubts",
    )

    # ── Feedback ──────────────────────────────────────────────────────────────
    was_helpful = Column(
        Boolean, nullable=True,
        comment="Student rating: was this explanation helpful? NULL = not rated",
    )

    # ── Metadata ──────────────────────────────────────────────────────────────
    model_used = Column(String(100), nullable=True, comment="Which LLM model was used")
    tokens_used = Column(Integer, nullable=True, comment="Total tokens consumed")
    latency_ms = Column(Integer, nullable=True, comment="Time to first token in ms")
