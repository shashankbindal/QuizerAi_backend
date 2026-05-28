"""
AI Quiz Schemas — Request/response models for the quiz generation API.

These Pydantic models handle:
  - Input validation (GenerateQuizRequest)
  - Response serialization (QuizResponse, QuizStatusResponse)
  - Answer submission (SubmitAnswerRequest)
"""

from typing import Optional

from pydantic import BaseModel, Field


# ── Quiz Generation ───────────────────────────────────────────────────────────

class GenerateQuizRequest(BaseModel):
    """Request body for POST /api/v1/ai/quiz/generate."""

    class_level: str = Field(
        ..., description="Class level: '10' or '12'",
        examples=["10"],
    )
    subject: str = Field(
        ..., description="Subject name, title-cased",
        examples=["Physics"],
    )
    question_type: str = Field(
        ..., description="MCQ | Short Answer | Long Answer | Numerical",
        examples=["MCQ"],
    )
    difficulty: Optional[str] = Field(
        None,
        description="Easy | Moderate | Hard. If omitted, reads from learning profile (adaptive).",
    )
    num_questions: int = Field(
        5, ge=1, le=20,
        description="Number of questions to generate (1–20)",
    )
    topic: Optional[str] = Field(
        None, description="Optional topic filter (e.g. 'Newton Laws')",
    )


class QuizQuestionResponse(BaseModel):
    """A single generated question in the quiz response."""

    question_number: int
    question_text: str
    question_type: str
    difficulty: str
    topic: Optional[str] = None
    marks: int = 1
    options: Optional[dict] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None


class QuizMetadataResponse(BaseModel):
    """Metadata about the generated quiz."""

    class_level: Optional[str] = Field(None, alias="class")
    subject: Optional[str] = None
    question_type: Optional[str] = None
    difficulty: Optional[str] = None
    topic: Optional[str] = None
    total_marks: int = 0
    quality_score: float = 0.0


class QuizResponse(BaseModel):
    """Full quiz response returned by the generation endpoint."""

    quiz_id: str
    metadata: QuizMetadataResponse
    questions: list[dict]
    total_questions: int


class QuizGenerateResponse(BaseModel):
    """Wrapper response for quiz generation."""

    success: bool
    data: Optional[QuizResponse] = None
    errors: Optional[list[str]] = None


# ── Async Job Polling ─────────────────────────────────────────────────────────

class QuizJobResponse(BaseModel):
    """Response for async quiz generation status polling."""

    task_id: str
    status: str = Field(description="pending | processing | completed | failed")
    quiz: Optional[QuizResponse] = None
    error: Optional[str] = None


# ── Answer Submission ─────────────────────────────────────────────────────────

class SubmitAnswerRequest(BaseModel):
    """Request body for submitting a single answer."""

    quiz_id: int = Field(..., description="PK of the ai_quizzes row")
    question_id: Optional[int] = Field(None, description="PK of ai_questions row (optional)")
    selected_answer: str = Field(..., description="The student's answer")
    time_taken_seconds: Optional[int] = Field(None, ge=0, description="Seconds spent")
    confidence_level: Optional[int] = Field(None, ge=1, le=5, description="1=guessing, 5=certain")


class SubmitAnswerResponse(BaseModel):
    """Response after submitting an answer."""

    success: bool
    is_correct: Optional[bool] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None


class CompleteQuizRequest(BaseModel):
    """Request body for marking a quiz as complete."""

    quiz_id: int = Field(..., description="PK of the ai_quizzes row")
