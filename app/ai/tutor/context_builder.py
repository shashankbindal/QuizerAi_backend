"""
Tutor Context Builder — Assemble everything the AI Tutor needs from the DB.

This is the "intelligence" behind the tutor.  A single function call fetches:
  1. The question being discussed (text, options, correct answer, explanation)
  2. The student's answer (what they chose, whether it was correct)
  3. The student's learning profile (struggling topics, accuracy, difficulty)
  4. Similar past tutor interactions that were rated helpful (semantic search)

All of this comes from one or two PostgreSQL queries — only possible because
we use a unified database with pgvector.  Separate databases would require
4 network round-trips and app-level joins.
"""

import logging

from sqlalchemy import text as sa_text

from app.ai.embeddings import embed_text
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)


def build_tutor_context(
    user_id: str,
    question_id: int | None,
    student_message: str,
    help_type: str,
) -> dict:
    """
    Build the full context dict that the prompt builder needs.

    Args:
        user_id: Student's user_id from JWT.
        question_id: PK of the ai_questions row (can be None for free-form questions).
        student_message: What the student is asking / their doubt.
        help_type: One of: hint, explanation, worked_example, rephrase, related_concept.

    Returns:
        A dict with keys:
          - question_context: dict of question + student answer + learning profile
          - past_interactions: list of (student_message, tutor_response) tuples
          - student_message: the original message
          - help_type: the requested help type
          - student_vector: embedding of the student message (for logging)
    """
    # Embed the student message (used for semantic search + saved for future lookups)
    student_vector = embed_text(student_message)

    question_context = {}
    past_interactions = []

    db = SessionLocal()
    try:
        # ── Query 1: Question details + student's answer + learning profile ───
        if question_id:
            result = db.execute(
                sa_text("""
                    SELECT
                        q.question_text,
                        q.question_type,
                        q.difficulty,
                        q.topic,
                        q.subtopic,
                        q.options,
                        q.correct_answer,
                        q.explanation,
                        sr.selected_answer,
                        sr.is_correct,
                        sr.confidence_level,
                        lp.topics_struggling,
                        lp.overall_accuracy,
                        lp.current_difficulty
                    FROM ai_questions q
                    LEFT JOIN ai_student_responses sr
                        ON sr.question_id = q.id
                        AND sr.user_id = :user_id
                    LEFT JOIN ai_learning_profiles lp
                        ON lp.user_id = :user_id
                    WHERE q.id = :question_id
                    ORDER BY sr.created_at DESC NULLS LAST
                    LIMIT 1
                """),
                {"user_id": user_id, "question_id": question_id},
            )
            row = result.fetchone()
            if row:
                columns = result.keys()
                question_context = dict(zip(columns, row))
        else:
            # No specific question — just get the learning profile
            result = db.execute(
                sa_text("""
                    SELECT
                        topics_struggling,
                        overall_accuracy,
                        current_difficulty
                    FROM ai_learning_profiles
                    WHERE user_id = :user_id
                """),
                {"user_id": user_id},
            )
            row = result.fetchone()
            if row:
                columns = result.keys()
                question_context = dict(zip(columns, row))

        # ── Query 2: Similar past tutor interactions (semantic search) ────────
        # Find cases where a similar student confusion was successfully resolved.
        # Only includes interactions rated as helpful (was_helpful = true).
        topic = question_context.get("topic")
        if topic and student_vector:
            try:
                result = db.execute(
                    sa_text("""
                        SELECT student_message, tutor_response
                        FROM ai_tutor_interactions
                        WHERE help_type != 'hint'
                          AND was_helpful = true
                          AND student_message_embedding IS NOT NULL
                          AND student_message_embedding <=> :vec ::vector < 0.4
                        ORDER BY student_message_embedding <=> :vec ::vector
                        LIMIT 3
                    """),
                    {"vec": str(student_vector)},
                )
                past_interactions = result.fetchall()
            except Exception as exc:
                # pgvector query can fail if no embeddings exist yet
                logger.debug("Past interactions search failed: %s", exc)

    except Exception as exc:
        logger.error("Context builder query failed: %s", exc, exc_info=True)

    finally:
        db.close()

    logger.info(
        "Tutor context built: question_id=%s has_answer=%s past_interactions=%d",
        question_id,
        bool(question_context.get("selected_answer")),
        len(past_interactions),
    )

    return {
        "question_context": question_context,
        "past_interactions": past_interactions,
        "student_message": student_message,
        "help_type": help_type,
        "student_vector": student_vector,
    }
