"""
Tutor Stream Handler — WebSocket streaming logic for real-time tutoring.

This is the core of the tutor experience.  It:
  1. Builds context from the database (question, student answer, learning profile)
  2. Assembles a system prompt with pedagogically-correct instructions
  3. Streams Claude Haiku's response token-by-token over WebSocket
  4. Saves the interaction asynchronously (doesn't block the stream)

Why streaming matters:
  An educational explanation is 200–400 words.  Waiting 3 seconds for the
  full response feels broken.  Streaming the first token in < 800ms makes
  the experience feel instant and alive.

Why Haiku (not Sonnet):
  Speed is the top priority for tutoring.  Haiku streams first token in
  ~300ms vs Sonnet's ~800ms.  For explanation tasks, Haiku quality is
  sufficient.
"""

import logging
import time
import uuid
from typing import Optional

from fastapi import WebSocket

from app.ai.clients import get_anthropic_client
from app.ai.tutor.context_builder import build_tutor_context
from app.ai.tutor.prompts import build_system_prompt
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.ai_tutor_interaction import AITutorInteraction

logger = logging.getLogger(__name__)


async def stream_tutor_response(
    websocket: WebSocket,
    user_id: str,
    student_message: str,
    help_type: str = "explanation",
    question_id: Optional[int] = None,
    quiz_id: Optional[int] = None,
    session_id: Optional[str] = None,
) -> None:
    """
    Stream an AI tutor response over WebSocket.

    Protocol:
      Server sends: {"type": "token", "content": "..."} (repeated)
      Server sends: {"type": "done"} (once, at the end)
      Server sends: {"type": "error", "message": "..."} (on failure)

    Args:
        websocket: The FastAPI WebSocket connection (already accepted).
        user_id: Student's user_id from JWT.
        student_message: The student's question or doubt.
        help_type: One of: hint, explanation, worked_example, rephrase, related_concept.
        question_id: Optional PK of ai_questions row for context.
        quiz_id: Optional PK of ai_quizzes row for context.
        session_id: Optional session grouping ID.
    """
    start_time = time.time()

    # ── 1. Build context (blocking DB call — runs before streaming) ───────
    try:
        ctx = build_tutor_context(user_id, question_id, student_message, help_type)
        system_prompt = build_system_prompt(ctx)
    except Exception as exc:
        logger.error("Context building failed: %s", exc, exc_info=True)
        await websocket.send_json({
            "type": "error",
            "message": "Failed to build context. Please try again.",
        })
        return

    # ── 2. Stream from Claude Haiku via Bedrock ───────────────────────────
    client = get_anthropic_client()
    full_response_parts: list[str] = []
    first_token_time: Optional[float] = None
    input_tokens = 0
    output_tokens = 0

    try:
        with client.messages.stream(
            model=settings.AI_TUTOR_MODEL,
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": student_message}],
        ) as stream:
            for text_chunk in stream.text_stream:
                if first_token_time is None:
                    first_token_time = time.time()

                full_response_parts.append(text_chunk)
                await websocket.send_json({
                    "type": "token",
                    "content": text_chunk,
                })

            # Get usage stats from the final message
            final_message = stream.get_final_message()
            input_tokens = final_message.usage.input_tokens
            output_tokens = final_message.usage.output_tokens

        await websocket.send_json({"type": "done"})

    except Exception as exc:
        logger.error("Tutor streaming failed: %s", exc, exc_info=True)
        await websocket.send_json({
            "type": "error",
            "message": "Tutor response failed. Please try again.",
        })
        return

    # ── 3. Calculate metrics ──────────────────────────────────────────────
    total_time_ms = int((time.time() - start_time) * 1000)
    first_token_ms = (
        int((first_token_time - start_time) * 1000)
        if first_token_time else None
    )

    logger.info(
        "Tutor response complete: user=%s help_type=%s "
        "first_token=%sms total=%dms tokens_in=%d tokens_out=%d",
        user_id, help_type, first_token_ms, total_time_ms,
        input_tokens, output_tokens,
    )

    # ── 4. Save interaction asynchronously ────────────────────────────────
    # This runs after the response is fully sent — doesn't block the student.
    full_response = "".join(full_response_parts)
    _save_interaction(
        user_id=user_id,
        question_id=question_id,
        quiz_id=quiz_id,
        session_id=session_id or str(uuid.uuid4()),
        student_message=student_message,
        student_vector=ctx.get("student_vector"),
        tutor_response=full_response,
        help_type=help_type,
        model_used=settings.AI_TUTOR_MODEL,
        tokens_used=(input_tokens + output_tokens),
        latency_ms=first_token_ms,
    )


def _save_interaction(
    user_id: str,
    question_id: Optional[int],
    quiz_id: Optional[int],
    session_id: str,
    student_message: str,
    student_vector: Optional[list[float]],
    tutor_response: str,
    help_type: str,
    model_used: str,
    tokens_used: int,
    latency_ms: Optional[int],
) -> None:
    """
    Save the tutor interaction to the database.

    This is a fire-and-forget operation — errors are logged but don't
    affect the student's experience.
    """
    db = SessionLocal()
    try:
        interaction = AITutorInteraction(
            user_id=user_id,
            question_id=question_id,
            quiz_id=quiz_id,
            session_id=session_id,
            student_message=student_message,
            tutor_response=tutor_response,
            help_type=help_type,
            student_message_embedding=student_vector,
            model_used=model_used,
            tokens_used=tokens_used,
            latency_ms=latency_ms,
        )
        db.add(interaction)
        db.commit()

        logger.debug("Tutor interaction saved: user=%s session=%s", user_id, session_id)

    except Exception as exc:
        db.rollback()
        logger.error("Failed to save tutor interaction: %s", exc, exc_info=True)

    finally:
        db.close()
