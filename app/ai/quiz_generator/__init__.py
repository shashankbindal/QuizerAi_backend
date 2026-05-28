"""
AI Quiz Generator — LangGraph 6-node workflow.

Generates original, board-aligned questions using RAG + Claude Sonnet.

Workflow:
  Input Collector → Validator → RAG Retrieval → Question Generator
  → Quality Checker → (retry if < 0.75) → Formatter & Save

Entry point:
  ``from app.ai.quiz_generator.workflow import quiz_workflow``
  ``result = quiz_workflow.invoke(initial_state)``
"""

from app.ai.quiz_generator.workflow import quiz_workflow  # noqa: F401
