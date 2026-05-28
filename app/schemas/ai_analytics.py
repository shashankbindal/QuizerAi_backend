"""
AI Analytics Schemas — Response models for the analytics dashboard API.

These models serialize the learning profile and analytics data for the
frontend dashboard.
"""

from typing import Optional

from pydantic import BaseModel, Field


class TopicBreakdown(BaseModel):
    """Performance breakdown for a single topic."""

    topic: str
    total_questions: int = 0
    accuracy_pct: Optional[float] = None
    avg_time_secs: Optional[float] = None
    avg_confidence: Optional[float] = None
    days_practiced: int = 0
    recent_accuracy_pct: Optional[float] = None


class LearningProfileResponse(BaseModel):
    """The student's complete learning profile."""

    user_id: str
    overall_accuracy: float = Field(0.0, description="0.0–1.0 fraction")
    total_quizzes_taken: int = 0
    total_questions_answered: int = 0
    avg_time_per_question: float = 0.0

    topics_mastered: list[str] = []
    topics_struggling: list[str] = []
    current_difficulty: str = "Easy"

    recommended_topics: list = []
    strengths: dict = {}
    weaknesses: dict = {}
    insights: dict = {}

    model_config = {"from_attributes": True}


class AnalyticsDashboardResponse(BaseModel):
    """Full analytics dashboard data for the frontend."""

    success: bool = True
    profile: Optional[LearningProfileResponse] = None
    topic_breakdown: list[TopicBreakdown] = []
    message: Optional[str] = None
