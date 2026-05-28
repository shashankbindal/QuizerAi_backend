"""
AI Quiz Generation API Routes.

Endpoints:
  POST /generate        — Generate a quiz (sync, returns full quiz)
  POST /generate-async  — Generate a quiz via Celery (returns task_id)
  GET  /job/{task_id}   — Poll async job status
  POST /submit-answer   — Submit a single answer
  POST /complete        — Mark a quiz as complete (triggers analytics)
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.api.dependencies import get_current_user
from app.database.session import SessionLocal
from app.models.ai_quiz import AIQuiz
from app.models.ai_student_response import AIStudentResponse
from app.models.ai_learning_profile import AILearningProfile
from app.schemas.ai_quiz import (
    CompleteQuizRequest,
    GenerateQuizRequest,
    QuizGenerateResponse,
    QuizJobResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ── POST /generate — Synchronous quiz generation ─────────────────────────────

@router.post("/generate", response_model=QuizGenerateResponse)
def generate_quiz(
    req: GenerateQuizRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate an AI quiz synchronously.

    If ``difficulty`` is omitted, reads the student's adaptive difficulty
    from their learning profile (auto-set by the analytics engine).

    Returns the complete quiz with questions, or validation errors.
    """
    from app.ai.quiz_generator.workflow import quiz_workflow

    user_id = current_user["user_id"]

    # Adaptive difficulty: read from learning profile if not specified
    difficulty = req.difficulty
    if not difficulty:
        difficulty = _get_adaptive_difficulty(user_id)

    # Build initial state for the LangGraph workflow
    initial_state = {
        "user_id": user_id,
        "class_level": req.class_level,
        "subject": req.subject,
        "question_type": req.question_type,
        "difficulty": difficulty,
        "num_questions": req.num_questions,
        "topic": req.topic,
    }

    # Run the 6-node workflow
    result = quiz_workflow.invoke(initial_state)

    # Check for validation errors
    if result.get("validation_errors"):
        raise HTTPException(status_code=400, detail=result["validation_errors"])

    final_quiz = result.get("final_quiz")
    if not final_quiz:
        raise HTTPException(status_code=500, detail="Quiz generation failed")

    return QuizGenerateResponse(success=True, data=final_quiz)


# ── POST /generate-async — Asynchronous quiz generation via Celery ──────────

@router.post("/generate-async")
def generate_quiz_async(
    req: GenerateQuizRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate an AI quiz asynchronously via Celery.

    Returns a task_id immediately. The client polls GET /job/{task_id}
    to check when the quiz is ready.

    Use this when the frontend wants a non-blocking UX (show a progress
    indicator while the quiz generates in the background).
    """
    from app.workers.tasks.ai_tasks import task_generate_quiz_async

    user_id = current_user["user_id"]

    # Adaptive difficulty: read from learning profile if not specified
    difficulty = req.difficulty
    if not difficulty:
        difficulty = _get_adaptive_difficulty(user_id)

    initial_state = {
        "user_id": user_id,
        "class_level": req.class_level,
        "subject": req.subject,
        "question_type": req.question_type,
        "difficulty": difficulty,
        "num_questions": req.num_questions,
        "topic": req.topic,
    }

    # Dispatch to Celery worker
    task = task_generate_quiz_async.delay(initial_state)

    return {
        "success": True,
        "task_id": task.id,
        "message": "Quiz generation started. Poll /job/{task_id} for status.",
    }


# ── GET /job/{task_id} — Poll async job status ────────────────────────────

@router.get("/job/{task_id}", response_model=QuizJobResponse)
def poll_quiz_job(
    task_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Poll the status of an async quiz generation job.

    Returns:
      - status: pending | processing | completed | failed
      - quiz: The generated quiz (only when status == "completed")
      - error: Error message (only when status == "failed")
    """
    from celery.result import AsyncResult
    from app.workers.celery_app import celery_app

    result = AsyncResult(task_id, app=celery_app)

    if result.state == "PENDING":
        return QuizJobResponse(task_id=task_id, status="pending")

    if result.state in ("STARTED", "PROCESSING"):
        return QuizJobResponse(task_id=task_id, status="processing")

    if result.state == "SUCCESS":
        task_result = result.result or {}
        if task_result.get("success"):
            return QuizJobResponse(
                task_id=task_id,
                status="completed",
                quiz=task_result.get("quiz"),
            )
        else:
            errors = task_result.get("errors", ["Unknown error"])
            return QuizJobResponse(
                task_id=task_id,
                status="failed",
                error="; ".join(errors) if errors else "Quiz generation failed",
            )

    if result.state == "FAILURE":
        return QuizJobResponse(
            task_id=task_id,
            status="failed",
            error=str(result.info) if result.info else "Quiz generation failed",
        )

    # Any other state (RETRY, REVOKED, etc.)
    return QuizJobResponse(task_id=task_id, status="processing")


# ── POST /submit-answer — Submit a single answer ─────────────────────────────

@router.post("/submit-answer", response_model=SubmitAnswerResponse)
def submit_answer(
    req: SubmitAnswerRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Submit a student's answer to a quiz question.

    Automatically grades the answer by comparing with the correct answer
    stored in the quiz's questions JSONB.
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        # Fetch the quiz to find the correct answer
        quiz = db.query(AIQuiz).filter(AIQuiz.id == req.quiz_id).first()
        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        # Auto-grade: find the matching question in the quiz's JSONB
        is_correct = None
        correct_answer = None
        explanation = None

        for q in (quiz.questions or []):
            # Match by question_number or question_id
            if q.get("question_number") == req.question_id or q.get("question_id") == str(req.question_id):
                correct_answer = q.get("correct_answer", "")
                explanation = q.get("explanation", "")
                # Simple string comparison (case-insensitive, stripped)
                is_correct = (
                    req.selected_answer.strip().lower()
                    == str(correct_answer).strip().lower()
                )
                break

        # Save the response
        response = AIStudentResponse(
            quiz_id=req.quiz_id,
            question_id=req.question_id,
            user_id=user_id,
            selected_answer=req.selected_answer,
            is_correct=is_correct,
            time_taken_seconds=req.time_taken_seconds,
            confidence_level=req.confidence_level,
            response_meta={
                "topic": quiz.topic,
                "difficulty": quiz.difficulty,
                "subject": quiz.subject,
            },
        )
        db.add(response)
        db.commit()

        return SubmitAnswerResponse(
            success=True,
            is_correct=is_correct,
            correct_answer=correct_answer,
            explanation=explanation,
        )

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error("Submit answer failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to submit answer")
    finally:
        db.close()


# ── POST /complete — Mark quiz complete, trigger analytics ────────────────────

@router.post("/complete")
def complete_quiz(
    req: CompleteQuizRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    """
    Mark a quiz as completed and trigger the analytics workflow.

    The student sees their results immediately.  Analytics runs in the
    background via BackgroundTasks (3–5 seconds).
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        quiz = db.query(AIQuiz).filter(AIQuiz.id == req.quiz_id).first()
        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        quiz.is_completed = True
        quiz.completed_at = datetime.now(timezone.utc)
        db.commit()

    except HTTPException:
        raise
    finally:
        db.close()

    # Run analytics in background — student doesn't wait
    background_tasks.add_task(_run_analytics_background, user_id)

    return {"success": True, "message": "Quiz completed. Analytics updating in background."}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_adaptive_difficulty(user_id: str) -> str:
    """Read the student's current difficulty from their learning profile."""
    db = SessionLocal()
    try:
        profile = (
            db.query(AILearningProfile)
            .filter(AILearningProfile.user_id == user_id)
            .first()
        )
        if profile and profile.current_difficulty:
            return profile.current_difficulty
    finally:
        db.close()

    return "Easy"  # default for new students


def _run_analytics_background(user_id: str) -> None:
    """Background task that runs the analytics workflow."""
    try:
        from app.ai.analytics.workflow import analytics_workflow
        analytics_workflow.invoke({"user_id": user_id})
        logger.info("Background analytics completed for user=%s", user_id)
    except Exception as exc:
        logger.error("Background analytics failed for user=%s: %s", user_id, exc)
