"""
AI Session — Groups multiple tutor interactions into a conversation.

A session represents a single "tutoring conversation" a student has.
Multiple turns (stored in ai_tutor_interactions) share the same session_id.
The session stores summary metadata: how many turns, which agent was used,
input type, and a title for display.

This replaces the previous TODO stub.
"""

from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.database.base import Base, TimestampMixin


class AISession(Base, TimestampMixin):
    """A tutor conversation session (may contain multiple turns)."""

    __tablename__ = "ai_sessions"

    # ── Identity ──────────────────────────────────────────────────────────────
    session_id = Column(
        String(100), unique=True, nullable=False, index=True,
        comment="UUID-based session identifier",
    )
    user_id = Column(
        String(100), nullable=False, index=True,
        comment="Student user_id from JWT",
    )

    # ── Session metadata ──────────────────────────────────────────────────────
    session_type = Column(
        String(50), default="tutor",
        comment="tutor | summarize",
    )
    title = Column(
        String(255), nullable=True,
        comment="Auto-generated title from first message",
    )
    agent_used = Column(
        String(50), nullable=True,
        comment="maths | explanation | mentor | roadmap | system_qa",
    )
    input_type = Column(
        String(20), default="text",
        comment="text | image | pdf | voice",
    )
    total_turns = Column(Integer, default=0, comment="Number of conversation turns")

    # ── Context ───────────────────────────────────────────────────────────────
    context_snapshot = Column(
        JSONB, nullable=True,
        comment="Snapshot of learning profile at session start",
    )
    summary = Column(
        Text, nullable=True,
        comment="AI-generated summary of the session (for context in future sessions)",
    )
