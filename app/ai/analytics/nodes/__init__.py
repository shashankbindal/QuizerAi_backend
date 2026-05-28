"""
Analytics Nodes — The 4 processing steps of the analytics workflow.

Node execution order:
  1. data_aggregator   — SQL aggregation of student responses
  2. gap_classifier    — classify topics as mastered/developing/struggling
  3. insight_generator — Claude Sonnet generates actionable recommendations
  4. profile_updater   — write updated learning profile to DB
"""

from app.ai.analytics.nodes.data_aggregator import aggregate_performance     # noqa: F401
from app.ai.analytics.nodes.gap_classifier import classify_gaps              # noqa: F401
from app.ai.analytics.nodes.insight_generator import generate_insights       # noqa: F401
from app.ai.analytics.nodes.profile_updater import update_learning_profile   # noqa: F401
