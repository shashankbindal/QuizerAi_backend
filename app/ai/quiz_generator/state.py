"""
Quiz Generator State — TypedDict shared by all 6 LangGraph nodes.

Every node reads from and writes to this single state object.  LangGraph
passes it between nodes automatically.  Fields are grouped by lifecycle:

  1. Input fields    — set by the API caller
  2. Processing      — set by intermediate nodes
  3. Output fields   — set by the final node (formatter)
"""

from typing import Optional, TypedDict


class QuizState(TypedDict, total=False):
    """Typed state flowing through the quiz generation LangGraph."""

    # ── 1. Input (from API request) ───────────────────────────────────────────
    user_id: str               # JWT user_id of the requester
    class_level: str           # "10" or "12"
    subject: str               # "Physics", "Chemistry", etc.
    question_type: str         # "MCQ", "Short Answer", "Long Answer", "Numerical"
    difficulty: str            # "Easy", "Moderate", "Hard"
    num_questions: int         # 1–20
    topic: Optional[str]       # optional topic filter

    # ── 2. Processing (set by nodes) ──────────────────────────────────────────
    validation_errors: list[str]         # from validator node
    retrieved_context: list[dict]        # from RAG retriever
    generated_questions: list[dict]      # from question generator
    quality_score: float                 # 0.0–1.0 from quality checker
    quality_feedback: str                # feedback text from quality checker
    retry_count: int                     # how many regeneration attempts

    # ── 3. Output (final) ────────────────────────────────────────────────────
    final_quiz: dict                     # packaged quiz for the frontend
    quiz_db_id: Optional[int]            # PK of the saved ai_quizzes row
