"""
AI Tutor Schemas — Request/response models for the tutor API.

The tutor uses WebSocket for streaming, but also has REST endpoints for
session management and interaction history.
"""

from typing import Optional

from pydantic import BaseModel, Field


class TutorChatRequest(BaseModel):
    """
    Request body sent via WebSocket JSON message.

    The student sends this as a JSON object over the WebSocket connection.
    """

    student_message: str = Field(
        ..., min_length=1, max_length=2000,
        description="The student's question or doubt",
    )
    help_type: str = Field(
        "explanation",
        description="hint | explanation | worked_example | rephrase | related_concept",
    )
    question_id: Optional[int] = Field(
        None, description="PK of ai_questions row (for context)",
    )
    quiz_id: Optional[int] = Field(
        None, description="PK of ai_quizzes row (for context)",
    )
    session_id: Optional[str] = Field(
        None, description="Session grouping ID (auto-generated if omitted)",
    )


class TutorInteractionResponse(BaseModel):
    """A single tutor interaction for history listing."""

    id: int
    session_id: Optional[str] = None
    student_message: str
    tutor_response: str
    help_type: str
    was_helpful: Optional[bool] = None
    created_at: str

    model_config = {"from_attributes": True}


class TutorFeedbackRequest(BaseModel):
    """Request body for rating a tutor interaction."""

    interaction_id: int = Field(..., description="PK of ai_tutor_interactions row")
    was_helpful: bool = Field(..., description="Was the tutor's response helpful?")


class TutorSessionResponse(BaseModel):
    """Summary of a tutor session."""

    session_id: str
    title: Optional[str] = None
    total_turns: int = 0
    agent_used: Optional[str] = None
    created_at: str

    model_config = {"from_attributes": True}
