"""
AI Question Bank — Source of truth for board exam questions.

This table stores structured questions extracted from CBSE/ICSE board exam
PDFs along with their OpenAI embeddings (1536-dim vectors). It serves:

  - AI Quiz Generator: RAG retrieval corpus for grounding question generation
  - AI Tutor: context source when explaining a specific question
  - Semantic search: pgvector cosine distance for finding similar questions

Embeddings are computed by Amazon Titan Text Embeddings V1 via Bedrock and
stored in a pgvector `vector(1536)` column with an IVFFlat index for fast
approximate nearest-neighbour search.
"""

from sqlalchemy import Column, Index, Integer, String, Text, Float
from sqlalchemy.dialects.postgresql import JSONB
from pgvector.sqlalchemy import Vector

from app.database.base import Base, TimestampMixin


class AIQuestion(Base, TimestampMixin):
    """A single board exam question with its embedding vector."""

    __tablename__ = "ai_questions"

    # ── Identity ──────────────────────────────────────────────────────────────
    question_id = Column(
        String(100), unique=True, nullable=False, index=True,
        comment="Human-readable ID, e.g. 10_PHY_2023_MCQ_001",
    )
    question_text = Column(Text, nullable=False)
    question_type = Column(
        String(50), nullable=False,
        comment="MCQ | Short Answer | Long Answer | Numerical",
    )
    difficulty = Column(
        String(20), nullable=False,
        comment="Easy | Moderate | Hard",
    )

    # ── Classification ────────────────────────────────────────────────────────
    topic = Column(String(100), index=True, comment="Chapter or unit name")
    subtopic = Column(String(100), comment="Specific concept within topic")
    marks = Column(Integer, default=1)

    # ── Content ───────────────────────────────────────────────────────────────
    options = Column(
        JSONB, nullable=True,
        comment='MCQ options: {"A": "...", "B": "...", "C": "...", "D": "..."}',
    )
    correct_answer = Column(Text, comment="Correct answer text or option letter")
    explanation = Column(Text, comment="Detailed worked solution / rationale")

    # ── Metadata ──────────────────────────────────────────────────────────────
    # Named 'question_meta' in Python because SQLAlchemy's DeclarativeBase
    # reserves the attribute name 'metadata' for its own table registry.
    # The actual database column is still called 'metadata'.
    question_meta = Column(
        "metadata", JSONB, nullable=False,
        comment='{"class": "10", "subject": "Physics", "board": "CBSE", "year": "2023"}',
    )

    # ── pgvector embedding ────────────────────────────────────────────────────
    embedding = Column(
        Vector(1536), nullable=True,
        comment="Amazon Titan Text Embeddings V1 via Bedrock (1536 dimensions)",
    )

    # ── Indexes ───────────────────────────────────────────────────────────────
    __table_args__ = (
        # GIN index on metadata JSONB for fast filtering
        Index("ix_ai_questions_metadata", "metadata", postgresql_using="gin"),
        # Composite index for the most common filter combo
        Index("ix_ai_questions_type_difficulty", "question_type", "difficulty"),
    )
