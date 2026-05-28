"""
Quiz Generator Nodes — The 6 processing steps of the quiz workflow.

Each node is a pure function: ``(QuizState) → QuizState``.
Nodes only read from and write to the state dict — no side effects
outside of DB writes in the formatter node.

Node execution order:
  1. input_collector  — normalise raw input
  2. validator        — check parameters are valid
  3. rag_retriever    — fetch similar questions from pgvector
  4. question_generator — create original questions via Claude
  5. quality_checker  — score questions with LLM-as-judge
  6. formatter        — package output + save to DB
"""

from app.ai.quiz_generator.nodes.input_collector import collect_input           # noqa: F401
from app.ai.quiz_generator.nodes.validator import validate_inputs               # noqa: F401
from app.ai.quiz_generator.nodes.rag_retriever import retrieve_context          # noqa: F401
from app.ai.quiz_generator.nodes.question_generator import generate_questions   # noqa: F401
from app.ai.quiz_generator.nodes.quality_checker import check_quality           # noqa: F401
from app.ai.quiz_generator.nodes.formatter import format_and_save              # noqa: F401
