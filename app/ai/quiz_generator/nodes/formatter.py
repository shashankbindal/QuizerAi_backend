"""
Node 6: Formatter & Save — Package the quiz for the frontend and persist to DB.

Why save to DB:
  The quiz record must exist so student_responses can reference it.
  Analytics needs the quiz record to know what the student was tested on.
  The Celery task status tracking also depends on this record.
"""

import json
import logging
import uuid

from app.ai.quiz_generator.state import QuizState
from app.database.session import SessionLocal
from app.models.ai_quiz import AIQuiz

logger = logging.getLogger(__name__)


def format_and_save(state: QuizState) -> dict:
    """
    Package the generated questions into a quiz dict and save to ai_quizzes.

    Returns ``final_quiz`` (the API response payload) and ``quiz_db_id``
    (the primary key of the saved row).
    """
    questions = state.get("generated_questions", [])
    quiz_id = f"QUIZ-{uuid.uuid4().hex[:12].upper()}"

    # Build the response payload
    final_quiz = {
        "quiz_id": quiz_id,
        "metadata": {
            "class": state.get("class_level"),
            "subject": state.get("subject"),
            "question_type": state.get("question_type"),
            "difficulty": state.get("difficulty"),
            "topic": state.get("topic"),
            "total_marks": sum(q.get("marks", 1) for q in questions),
            "quality_score": round(state.get("quality_score", 0.0), 3),
        },
        "questions": questions,
        "total_questions": len(questions),
    }

    # Persist to database
    db = SessionLocal()
    db_id = None
    try:
        quiz_row = AIQuiz(
            quiz_id=quiz_id,
            user_id=state.get("user_id", "unknown"),
            class_level=state.get("class_level"),
            subject=state.get("subject"),
            question_type=state.get("question_type"),
            difficulty=state.get("difficulty"),
            topic=state.get("topic"),
            num_questions=len(questions),
            questions=questions,
            quality_score=state.get("quality_score"),
            quality_feedback=state.get("quality_feedback"),
            status="completed",
        )
        db.add(quiz_row)
        db.commit()
        db.refresh(quiz_row)
        db_id = quiz_row.id

        logger.info(
            "Quiz saved: quiz_id=%s db_id=%d questions=%d quality=%.2f",
            quiz_id, db_id, len(questions),
            state.get("quality_score", 0.0),
        )

    except Exception as exc:
        db.rollback()
        logger.error("Failed to save quiz to DB: %s", exc, exc_info=True)

    finally:
        db.close()

    return {
        "final_quiz": final_quiz,
        "quiz_db_id": db_id,
    }
