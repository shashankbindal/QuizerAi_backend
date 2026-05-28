"""
AI Analytics — Adaptive learning engine (LangGraph 4-node workflow).

Processes student quiz responses to build a continuously-updated learning
profile.  Runs in the background after every quiz completion.

Workflow:
  Data Aggregator → Gap Classifier → Insight Generator → Profile Updater

Key feature: Adaptive Difficulty
  Students don't manually select Easy/Moderate/Hard.  The analytics engine
  tracks accuracy and auto-adjusts ``current_difficulty`` in the learning
  profile.  The quiz generator reads this value to set difficulty.

Entry point:
  ``from app.ai.analytics.workflow import analytics_workflow``
  ``analytics_workflow.invoke({"user_id": "123"})``
"""

from app.ai.analytics.workflow import analytics_workflow  # noqa: F401
