"""
AI Celery Tasks — Async quiz generation and analytics processing.

Tasks:
  task_generate_quiz_async  — Run quiz workflow in a Celery worker
  task_run_analytics        — Run analytics workflow in a Celery worker

Why Celery instead of BackgroundTasks?
  BackgroundTasks run in the FastAPI process — if the server restarts,
  the task is lost. Celery tasks survive restarts, can be retried, and
  are visible in the Celery monitoring tools (Flower).

  For quiz generation (which takes 5–15 seconds), Celery is the right
  choice. For analytics (3–5 seconds), either works — we use both:
  BackgroundTasks in the /complete endpoint for speed, and this Celery
  task for scheduled or manual re-runs.
"""

import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.workers.tasks.ai_tasks.task_generate_quiz_async",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    queue="standard",
)
def task_generate_quiz_async(self, initial_state: dict) -> dict:
    """
    Generate a quiz asynchronously via the LangGraph workflow.

    Args:
        initial_state: Dict with keys: user_id, class_level, subject,
                       question_type, difficulty, num_questions, topic.

    Returns:
        Dict with: success (bool), quiz (dict or None), errors (list or None).

    The frontend polls GET /api/v1/ai/quiz/job/{task_id} to check status.
    Task states:
      PENDING   → Queued, not started
      STARTED   → Worker picked it up
      SUCCESS   → Quiz generated (result in task.result)
      FAILURE   → Generation failed (error in task.result)
    """
    from app.ai.quiz_generator.workflow import quiz_workflow
    from app.database.session import SessionLocal
    from app.models.ai_quiz import AIQuiz

    user_id = initial_state.get("user_id", "unknown")
    logger.info("Async quiz generation started: user=%s task=%s", user_id, self.request.id)

    try:
        # Update task metadata for polling
        self.update_state(state="PROCESSING", meta={"user_id": user_id})

        # Run the 6-node LangGraph workflow
        result = quiz_workflow.invoke(initial_state)

        # Check for validation errors
        if result.get("validation_errors"):
            logger.warning("Quiz validation failed: %s", result["validation_errors"])
            return {
                "success": False,
                "quiz": None,
                "errors": result["validation_errors"],
            }

        final_quiz = result.get("final_quiz")
        if not final_quiz:
            return {
                "success": False,
                "quiz": None,
                "errors": ["Quiz generation failed — no output produced"],
            }

        # Update the AIQuiz record with the Celery task_id
        quiz_id = final_quiz.get("quiz_id")
        if quiz_id:
            db = SessionLocal()
            try:
                quiz = db.query(AIQuiz).filter(AIQuiz.quiz_id == quiz_id).first()
                if quiz:
                    quiz.celery_task_id = self.request.id
                    quiz.status = "completed"
                    db.commit()
            except Exception as db_exc:
                logger.warning("Failed to update quiz task_id: %s", db_exc)
                db.rollback()
            finally:
                db.close()

        logger.info("Async quiz generation completed: user=%s quiz=%s", user_id, quiz_id)

        return {
            "success": True,
            "quiz": final_quiz,
            "errors": None,
        }

    except Exception as exc:
        logger.error(
            "Async quiz generation failed: user=%s err=%s",
            user_id, exc, exc_info=True,
        )

        # Retry on transient errors (API rate limits, timeouts)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        return {
            "success": False,
            "quiz": None,
            "errors": [f"Quiz generation failed: {str(exc)}"],
        }


@celery_app.task(
    name="app.workers.tasks.ai_tasks.task_run_analytics",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
    queue="standard",
)
def task_run_analytics(self, user_id: str) -> dict:
    """
    Run the full analytics workflow for a student.

    This is the Celery version of the background analytics task.
    Use this for:
      - Scheduled analytics updates (e.g., nightly batch)
      - Manual refresh via the /analytics/refresh endpoint
      - Retry-safe analytics after transient failures

    Args:
        user_id: The student's user_id.

    Returns:
        Dict with: success (bool), message (str).
    """
    from app.ai.analytics.workflow import analytics_workflow

    logger.info("Analytics task started: user=%s task=%s", user_id, self.request.id)

    try:
        analytics_workflow.invoke({"user_id": user_id})

        logger.info("Analytics task completed: user=%s", user_id)
        return {
            "success": True,
            "message": f"Analytics updated for user {user_id}",
        }

    except Exception as exc:
        logger.error(
            "Analytics task failed: user=%s err=%s",
            user_id, exc, exc_info=True,
        )

        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        return {
            "success": False,
            "message": f"Analytics failed for user {user_id}: {str(exc)}",
        }
