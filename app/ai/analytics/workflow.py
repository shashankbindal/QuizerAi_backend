"""
Analytics Workflow — LangGraph graph definition.

A simple linear 4-node pipeline (no conditionals):

    aggregate → classify → insights → update → END

This runs in the background after every quiz completion via Celery.
The student sees their score immediately; analytics updates silently
within 3–5 seconds.

Usage:
    from app.ai.analytics.workflow import analytics_workflow

    analytics_workflow.invoke({"user_id": "123"})
"""

import logging

from langgraph.graph import END, StateGraph

from app.ai.analytics.state import AnalyticsState
from app.ai.analytics.nodes import (
    aggregate_performance,
    classify_gaps,
    generate_insights,
    update_learning_profile,
)

logger = logging.getLogger(__name__)


def _build_analytics_graph() -> StateGraph:
    """
    Construct the 4-node analytics graph.

    Compiled once at module load time and reused for every analytics run.
    """
    graph = StateGraph(AnalyticsState)

    graph.add_node("aggregate", aggregate_performance)
    graph.add_node("classify", classify_gaps)
    graph.add_node("insights", generate_insights)
    graph.add_node("update", update_learning_profile)

    graph.set_entry_point("aggregate")

    graph.add_edge("aggregate", "classify")
    graph.add_edge("classify", "insights")
    graph.add_edge("insights", "update")
    graph.add_edge("update", END)

    return graph.compile()


analytics_workflow = _build_analytics_graph()
