"""
AI Tutor API Routes — WebSocket streaming + REST management endpoints.

Endpoints:
  WS   /ws              — Real-time streaming tutor (token-by-token)
  GET  /sessions        — List student's tutor sessions
  GET  /sessions/{id}   — Get interactions for a specific session
  POST /feedback        — Rate a tutor interaction (was_helpful)

WebSocket Protocol:
  Client sends (JSON):
    {
      "student_message": "Why does F=ma?",
      "help_type": "explanation",        // optional, default "explanation"
      "question_id": 42,                 // optional
      "quiz_id": 7,                      // optional
      "session_id": "abc-123"            // optional, auto-generated if omitted
    }

  Server sends (JSON, repeated):
    {"type": "token", "content": "Because"}
    {"type": "token", "content": " force"}
    ...
    {"type": "done"}

  On error:
    {"type": "error", "message": "..."}

Authentication:
  WebSocket connections pass the JWT as a query parameter:
    ws://host/api/v1/ai/tutor/ws?token=<jwt>

  REST endpoints use standard Bearer token via Depends(get_current_user).
"""

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.ai_session import AISession
from app.models.ai_tutor_interaction import AITutorInteraction
from app.schemas.ai_tutor import (
    TutorFeedbackRequest,
    TutorInteractionResponse,
    TutorSessionResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ── WS /ws — Real-time streaming tutor ─────────────────────────────────────

@router.websocket("/ws")
async def tutor_websocket(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token"),
):
    """
    WebSocket endpoint for real-time AI tutoring.

    Authentication is via query parameter because WebSocket doesn't support
    the Authorization header during the handshake in all browsers.

    Flow:
      1. Client connects with ?token=<jwt>
      2. Server validates JWT and accepts the connection
      3. Client sends JSON messages with student questions
      4. Server streams responses token-by-token
      5. Either side can close the connection
    """
    # ── Authenticate via query-param JWT ──────────────────────────────────
    user_id = _authenticate_ws(token)
    if not user_id:
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    await websocket.accept()
    logger.info("Tutor WebSocket connected: user=%s", user_id)

    # ── Message loop ─────────────────────────────────────────────────────
    try:
        while True:
            data = await websocket.receive_json()

            # Validate the incoming message
            student_message = data.get("student_message", "").strip()
            if not student_message:
                await websocket.send_json({
                    "type": "error",
                    "message": "student_message is required and cannot be empty.",
                })
                continue

            if len(student_message) > 2000:
                await websocket.send_json({
                    "type": "error",
                    "message": "student_message must be 2000 characters or fewer.",
                })
                continue

            help_type = data.get("help_type", "explanation")
            valid_help_types = {
                "hint", "explanation", "worked_example",
                "rephrase", "related_concept",
            }
            if help_type not in valid_help_types:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Invalid help_type. Must be one of: {', '.join(sorted(valid_help_types))}",
                })
                continue

            question_id: Optional[int] = data.get("question_id")
            quiz_id: Optional[int] = data.get("quiz_id")
            session_id: Optional[str] = data.get("session_id")

            # Auto-generate session_id on first message if not provided
            if not session_id:
                session_id = str(uuid.uuid4())

            # Ensure session record exists (fire-and-forget)
            _ensure_session_record(user_id, session_id, student_message)

            # Stream the tutor response
            from app.ai.tutor.stream_handler import stream_tutor_response

            await stream_tutor_response(
                websocket=websocket,
                user_id=user_id,
                student_message=student_message,
                help_type=help_type,
                question_id=question_id,
                quiz_id=quiz_id,
                session_id=session_id,
            )

    except WebSocketDisconnect:
        logger.info("Tutor WebSocket disconnected: user=%s", user_id)

    except Exception as exc:
        logger.error("Tutor WebSocket error: user=%s err=%s", user_id, exc, exc_info=True)
        try:
            await websocket.send_json({
                "type": "error",
                "message": "An unexpected error occurred. Please reconnect.",
            })
        except Exception:
            pass  # Connection may already be closed


# ── GET /sessions — List student's tutor sessions ──────────────────────────

@router.get("/sessions", response_model=list[TutorSessionResponse])
def list_tutor_sessions(
    limit: int = Query(20, ge=1, le=100, description="Max sessions to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    current_user: dict = Depends(get_current_user),
):
    """
    List the student's tutor conversation sessions.

    Returns sessions ordered by most recent first, with basic metadata
    (title, total turns, agent used).
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        sessions = (
            db.query(AISession)
            .filter(
                AISession.user_id == user_id,
                AISession.session_type == "tutor",
            )
            .order_by(AISession.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        return [
            TutorSessionResponse(
                session_id=s.session_id,
                title=s.title,
                total_turns=s.total_turns or 0,
                agent_used=s.agent_used,
                created_at=s.created_at.isoformat() if s.created_at else "",
            )
            for s in sessions
        ]

    finally:
        db.close()


# ── GET /sessions/{session_id} — Get interactions for a session ────────────

@router.get(
    "/sessions/{session_id}",
    response_model=list[TutorInteractionResponse],
)
def get_session_interactions(
    session_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieve all tutor interactions for a specific session.

    Returns interactions ordered chronologically (oldest first) so the
    frontend can render them as a conversation thread.
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        interactions = (
            db.query(AITutorInteraction)
            .filter(
                AITutorInteraction.user_id == user_id,
                AITutorInteraction.session_id == session_id,
            )
            .order_by(AITutorInteraction.created_at.asc())
            .all()
        )

        if not interactions:
            raise HTTPException(
                status_code=404,
                detail="Session not found or has no interactions.",
            )

        return [
            TutorInteractionResponse(
                id=i.id,
                session_id=i.session_id,
                student_message=i.student_message,
                tutor_response=i.tutor_response,
                help_type=i.help_type,
                was_helpful=i.was_helpful,
                created_at=i.created_at.isoformat() if i.created_at else "",
            )
            for i in interactions
        ]

    finally:
        db.close()


# ── POST /feedback — Rate a tutor interaction ──────────────────────────────

@router.post("/feedback")
def submit_feedback(
    req: TutorFeedbackRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Submit feedback on a tutor interaction (was it helpful?).

    This feedback drives the quality of future tutor responses:
    only interactions rated as helpful are used as context for
    similar future questions (via semantic search).
    """
    user_id = current_user["user_id"]
    db = SessionLocal()

    try:
        interaction = (
            db.query(AITutorInteraction)
            .filter(
                AITutorInteraction.id == req.interaction_id,
                AITutorInteraction.user_id == user_id,
            )
            .first()
        )

        if not interaction:
            raise HTTPException(
                status_code=404,
                detail="Interaction not found or doesn't belong to you.",
            )

        interaction.was_helpful = req.was_helpful
        db.commit()

        return {
            "success": True,
            "message": "Feedback recorded. Thank you!",
        }

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error("Feedback submission failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save feedback")
    finally:
        db.close()


# ── Helpers ──────────────────────────────────────────────────────────────────

def _authenticate_ws(token: str) -> Optional[str]:
    """
    Validate a JWT token for WebSocket authentication.

    Returns the user_id if valid, None otherwise.
    WebSocket can't use Depends(get_current_user) because the auth header
    isn't available during the HTTP → WS upgrade handshake.
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id: str = payload.get("sub")
        if not user_id:
            return None
        return user_id
    except JWTError:
        return None


def _ensure_session_record(
    user_id: str,
    session_id: str,
    first_message: str,
) -> None:
    """
    Create an AISession record if it doesn't already exist.

    The title is derived from the first message (truncated to 100 chars).
    This is fire-and-forget — errors are logged but don't block the response.
    """
    db = SessionLocal()
    try:
        existing = (
            db.query(AISession)
            .filter(AISession.session_id == session_id)
            .first()
        )
        if existing:
            # Increment turn count
            existing.total_turns = (existing.total_turns or 0) + 1
            db.commit()
            return

        # Create new session
        title = first_message[:100].strip()
        if len(first_message) > 100:
            title += "..."

        session = AISession(
            session_id=session_id,
            user_id=user_id,
            session_type="tutor",
            title=title,
            total_turns=1,
        )
        db.add(session)
        db.commit()

    except Exception as exc:
        db.rollback()
        logger.error("Failed to create/update session record: %s", exc)
    finally:
        db.close()
