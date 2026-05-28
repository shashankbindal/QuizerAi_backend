"""Notification API — REST endpoints + WebSocket.

Endpoints
---------
GET    /                        list my notifications
GET    /unread-count            bell badge count
PATCH  /{id}/read               mark one read
POST   /mark-all-read           mark all read
GET    /broadcast/              list sent broadcasts (admin)
POST   /broadcast/              compose & send (admin)
GET    /preferences             get my preferences
PATCH  /preferences             update my preferences
POST   /device-token            register FCM token
WS     /ws?token=<jwt>          real-time stream
"""
from __future__ import annotations

import logging
from typing import List

from fastapi import (
    APIRouter, Depends, HTTPException, Query,
    WebSocket, WebSocketDisconnect, status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db, require_global_admin
from app.core.security import decode_token
from app.database.session import SessionLocal
from app.models.institution import Institution, InstitutionStatus
from app.models.notification import (
    BroadcastAudience, DeviceToken, NotificationPreference,
)
from app.schemas.notification import (
    BroadcastCreate, BroadcastOut,
    DeviceTokenCreate, DeviceTokenOut,
    NotificationOut, PreferenceOut, PreferenceUpdate,
    UnreadCountOut,
)
from app.services.notification.notification_service import (
    NotificationService, ws_manager,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# In-app notifications
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[NotificationOut])
async def list_notifications(
    skip:        int  = Query(0,     ge=0),
    limit:       int  = Query(20,    ge=1, le=100),
    unread_only: bool = Query(False),
    db:          Session = Depends(get_db),
    current_user: dict  = Depends(get_current_user),
):
    """Return a paginated list of the caller's in-app notifications."""
    return NotificationService.get_list(
        db,
        user_type=current_user["role"],
        user_id=int(current_user["user_id"]),
        skip=skip,
        limit=limit,
        unread_only=unread_only,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
async def get_unread_count(
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(get_current_user),
):
    """Return the number of unread notifications for the bell badge."""
    count = NotificationService.get_unread_count(
        db,
        user_type=current_user["role"],
        user_id=int(current_user["user_id"]),
    )
    return {"unread_count": count}


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: int,
    db:              Session = Depends(get_db),
    current_user:    dict    = Depends(get_current_user),
):
    notif = await NotificationService.mark_read(
        db,
        notification_id=notification_id,
        user_type=current_user["role"],
        user_id=int(current_user["user_id"]),
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notif


@router.post("/mark-all-read")
async def mark_all_read(
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(get_current_user),
):
    count = await NotificationService.mark_all_read(
        db,
        user_type=current_user["role"],
        user_id=int(current_user["user_id"]),
    )
    return {"marked_read": count}


# ─────────────────────────────────────────────────────────────────────────────
# Broadcast notifications (global admin only)
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/broadcast/", response_model=List[BroadcastOut])
def list_broadcasts(
    skip:  int = Query(0,  ge=0),
    limit: int = Query(50, ge=1, le=200),
    db:    Session = Depends(get_db),
    _:     dict    = Depends(require_global_admin),
):
    return NotificationService.get_broadcasts(db, skip=skip, limit=limit)


@router.post(
    "/broadcast/",
    response_model=BroadcastOut,
    status_code=status.HTTP_201_CREATED,
)
def create_broadcast(
    payload:      BroadcastCreate,
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(require_global_admin),
):
    """Compose and dispatch (or schedule) a bulk notification."""
    # Resolve recipient emails from the institutions table
    q = db.query(Institution.official_email)
    if payload.audience == BroadcastAudience.PAID:
        q = q.filter(Institution.status == InstitutionStatus.APPROVED)
    elif payload.audience == BroadcastAudience.PENDING:
        q = q.filter(
            Institution.status.in_([
                InstitutionStatus.PENDING_VERIFICATION,
                InstitutionStatus.UNDER_REVIEW,
            ])
        )
    # BroadcastAudience.ALL — no extra filter

    emails = [row[0] for row in q.all() if row[0]]

    broadcast = NotificationService.create_broadcast(
        db=db,
        title=payload.title,
        message=payload.message,
        audience=payload.audience,
        channel=payload.channel,
        sent_by_id=int(current_user["user_id"]),
        recipient_emails=emails,
        scheduled_at=payload.scheduled_at,
    )
    return broadcast


# ─────────────────────────────────────────────────────────────────────────────
# Notification preferences
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/preferences", response_model=PreferenceOut)
def get_preferences(
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(get_current_user),
):
    pref = (
        db.query(NotificationPreference)
        .filter(
            NotificationPreference.user_type == current_user["role"],
            NotificationPreference.user_id   == int(current_user["user_id"]),
        )
        .first()
    )
    if not pref:
        pref = NotificationPreference(
            user_type=current_user["role"],
            user_id=int(current_user["user_id"]),
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.patch("/preferences", response_model=PreferenceOut)
def update_preferences(
    payload:      PreferenceUpdate,
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(get_current_user),
):
    pref = (
        db.query(NotificationPreference)
        .filter(
            NotificationPreference.user_type == current_user["role"],
            NotificationPreference.user_id   == int(current_user["user_id"]),
        )
        .first()
    )
    if not pref:
        pref = NotificationPreference(
            user_type=current_user["role"],
            user_id=int(current_user["user_id"]),
        )
        db.add(pref)

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(pref, field, value)
    db.commit()
    db.refresh(pref)
    return pref


# ─────────────────────────────────────────────────────────────────────────────
# Device tokens (FCM push)
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/device-token",
    response_model=DeviceTokenOut,
    status_code=status.HTTP_201_CREATED,
)
def register_device_token(
    payload:      DeviceTokenCreate,
    db:           Session = Depends(get_db),
    current_user: dict    = Depends(get_current_user),
):
    user_type = current_user["role"]
    user_id   = int(current_user["user_id"])

    existing = (
        db.query(DeviceToken)
        .filter(
            DeviceToken.user_type == user_type,
            DeviceToken.user_id   == user_id,
            DeviceToken.token     == payload.token,
        )
        .first()
    )
    if existing:
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return existing

    token = DeviceToken(
        user_type=user_type,
        user_id=user_id,
        token=payload.token,
        platform=payload.platform,
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket — real-time notification stream
# ─────────────────────────────────────────────────────────────────────────────

@router.websocket("/ws")
async def ws_endpoint(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token"),
):
    """
    Real-time notification stream.

    Connect: ``ws://host/api/v1/notifications/ws?token=<jwt>``

    Messages sent from server:
      ``{"type":"unread_count","count":N}``              — on connect
      ``{"type":"notification","id":N,"title":"…",…}``  — new notification

    Client → server ping/pong keep-alive:
      Send ``"ping"`` → receive ``"pong"``
    """
    payload = decode_token(token)
    if not payload:
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    user_id_str = payload.get("sub")
    role        = payload.get("role")
    if not user_id_str or not role:
        await websocket.close(code=4002, reason="Missing token claims")
        return

    user_id = int(user_id_str)
    await ws_manager.connect(websocket, role, user_id)
    logger.info("[WS] %s/%s connected", role, user_id)

    try:
        # Send current unread count immediately on connect
        db = SessionLocal()
        try:
            count = NotificationService.get_unread_count(db, role, user_id)
            await websocket.send_json({"type": "unread_count", "count": count})
        finally:
            db.close()

        # Keep the connection alive; react to client pings
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("[WS] Error for %s/%s: %s", role, user_id, exc)
    finally:
        ws_manager.disconnect(websocket, role, user_id)
        logger.info("[WS] %s/%s disconnected", role, user_id)
