"""
Quiz Generator Workflow — LangGraph graph definition.

Assembles the 6 nodes into a directed graph with conditional edges:

    collect → validate →─── (errors?) ──→ END
                        └── (valid) ────→ retrieve → generate → quality
                                                                  │
                                          ┌─── (score < 0.75 ────┘
                                          │    AND retries < 3)
                                          ↓
                                       generate  ← (loop back)
                                          │
                                          └─── (score >= 0.75 ──→ format → END
                                               OR retries == 3)

Usage:
    from app.ai.quiz_generator.workflow import quiz_workflow

    result = quiz_workflow.invoke({
        "user_id": "123",
        "class_level": "10",
        "subject": "Physics",
        "question_type": "MCQ",
        "difficulty": "Easy",
        "num_questions": 5,
    })

    if result.get("validation_errors"):
        # Bad input — return 400
        ...
    else:
        quiz = result["final_quiz"]
"""

import logging

from langgraph.graph import END, StateGraph

from app.ai.quiz_generator.state import QuizState
from app.ai.quiz_generator.nodes import (
    collect_input,
    validate_inputs,
    retrieve_context,
    generate_questions,
    check_quality,
    format_and_save,
)
from app.core.config import settings

logger = logging.getLogger(__name__)


# ── Conditional routing functions ─────────────────────────────────────────────

def route_after_validation(state: QuizState) -> str:
    """After validation: proceed to retrieval if valid, else end."""
    if state.get("validation_errors"):
        return END
    return "retrieve"


def route_after_quality(state: QuizState) -> str:
    """
    After quality check: accept, retry, or give up.

    - score >= threshold → accept and format
    - score < threshold AND retries < max → loop back to generate
    - retries >= max → accept best effort and format
    """
    score = state.get("quality_score", 0.0)
    retry_count = state.get("retry_count", 0)
    threshold = settings.AI_QUIZ_QUALITY_THRESHOLD
    max_retries = settings.AI_QUIZ_MAX_RETRIES

    if score >= threshold:
        logger.info("Quality passed (%.2f >= %.2f)", score, threshold)
        return "format"

    if retry_count >= max_retries:
        logger.warning(
            "Quality below threshold (%.2f) after %d retries — accepting best effort",
            score, retry_count,
        )
        return "format"

    logger.info(
        "Quality below threshold (%.2f < %.2f), retry %d/%d",
        score, threshold, retry_count + 1, max_retries,
    )
    return "generate"


def _increment_retry(state: QuizState) -> dict:
    """Bump the retry counter before re-entering the generate node."""
    return {"retry_count": state.get("retry_count", 0) + 1}


# ── Build the LangGraph ──────────────────────────────────────────────────────

def _build_quiz_graph() -> StateGraph:
    """
    Construct the 6-node quiz generation graph.

    The graph is compiled once at module load time and reused for every
    quiz generation request.
    """
    graph = StateGraph(QuizState)

    # Add all 6 nodes
    graph.add_node("collect", collect_input)
    graph.add_node("validate", validate_inputs)
    graph.add_node("retrieve", retrieve_context)
    graph.add_node("generate", generate_questions)
    graph.add_node("quality", check_quality)
    graph.add_node("format", format_and_save)
    # Helper node: increment retry counter before looping back
    graph.add_node("bump_retry", _increment_retry)

    # Entry point
    graph.set_entry_point("collect")

    # Linear edges
    graph.add_edge("collect", "validate")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "quality")
    graph.add_edge("bump_retry", "generate")
    graph.add_edge("format", END)

    # Conditional edges
    graph.add_conditional_edges(
        "validate",
        route_after_validation,
        {"retrieve": "retrieve", END: END},
    )
    graph.add_conditional_edges(
        "quality",
        route_after_quality,
        {"format": "format", "generate": "bump_retry"},
    )

    return graph.compile()


# ── Module-level compiled workflow ────────────────────────────────────────────

quiz_workflow = _build_quiz_graph()
