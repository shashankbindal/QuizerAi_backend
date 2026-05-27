"""Notification orchestrator.

Responsibilities
----------------
* Create in-app ``Notification`` rows in PostgreSQL.
* Redis SET-NX deduplication (24 h TTL by default).
* Push real-time payloads to connected WebSocket clients.
* Enqueue Celery tasks for email / push delivery.
* Provide helpers for school-specific notification events.

WebSocket manager
-----------------
``ConnectionManager`` is an in-memory manager.  For multi-instance
deployments swap the ``send_personal`` / ``broadcast`` implementations
to use Redis Pub/Sub (the channel keys are already defined in
``app.cache.keys.CacheKey``).
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.cache.keys import CacheKey
from app.core.metrics import BROADCASTS_TOTAL, NOTIFICATIONS_CREATED, WS_CONNECTIONS
from app.models.notification import (
    BroadcastAudience,
    BroadcastChannel,
    BroadcastNotification,
    BroadcastStatus,
    Notification,
    NotificationChannel,
    NotificationPriority,
    NotificationType,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket connection manager (in-memory, single-instance)
# ─────────────────────────────────────────────────────────────────────────────

class ConnectionManager:
    def __init__(self) -> None:
        # "role:user_id"  →  set[WebSocket]
        self._connections: Dict[str, Set[WebSocket]] = {}

    @staticmethod
    def _key(user_type: str, user_id: int) -> str:
        return f"{user_type}:{user_id}"

    async def connect(self, ws: WebSocket, user_type: str, user_id: int) -> None:
        await ws.accept()
        key = self._key(user_type, user_id)
        self._connections.setdefault(key, set()).add(ws)
        WS_CONNECTIONS.labels(user_type=user_type).inc()
        logger.debug("[WS] Connected  %s (total=%d)", key, len(self._connections.get(key, [])))

    def disconnect(self, ws: WebSocket, user_type: str, user_id: int) -> None:
        key = self._key(user_type, user_id)
        self._connections.get(key, set()).discard(ws)
        if not self._connections.get(key):
            self._connections.pop(key, None)
        WS_CONNECTIONS.labels(user_type=user_type).dec()
        logger.debug("[WS] Disconnected %s", key)

    async def send_personal(self, payload: dict, user_type: str, user_id: int) -> None:
        key = self._key(user_type, user_id)
        dead: list[WebSocket] = []
        for ws in list(self._connections.get(key, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, user_type, user_id)

    async def broadcast_all(self, payload: dict) -> None:
        """Push to every connected client."""
        for key in list(self._connections):
            parts = key.split(":", 1)
            user_type, user_id_str = parts[0], parts[1]
            await self.send_personal(payload, user_type, int(user_id_str))


# Module-level singleton — imported by the WebSocket route and notification service
ws_manager = ConnectionManager()


# ─────────────────────────────────────────────────────────────────────────────
# Notification service
# ─────────────────────────────────────────────────────────────────────────────

class NotificationService:

    # ── Deduplication ─────────────────────────────────────────────────────────

    @staticmethod
    def _dedup_key(
        user_type: str,
        user_id: int,
        notification_type: str,
        reference_id: Optional[int],
    ) -> str:
        raw = f"{user_type}:{user_id}:{notification_type}:{reference_id}"
        return hashlib.md5(raw.encode()).hexdigest()

    @staticmethod
    async def _is_duplicate(dedup_key: str, ttl: int = 86_400) -> bool:
        """
        Return True if this notification was already sent within *ttl* seconds.
        Falls back to False (allow) if Redis is unreachable.
        """
        try:
            from app.cache.redis_client import get_redis
            redis = await get_redis()
            key = CacheKey.notif_dedup(dedup_key)
            result = await redis.set(key, "1", nx=True, ex=ttl)
            return result is None          # None → key existed → duplicate
        except Exception as exc:
            logger.warning("[NOTIF] Redis dedup unavailable (%s) — proceeding", exc)
            return False

    @staticmethod
    async def _invalidate_unread_cache(user_type: str, user_id: int) -> None:
        try:
            from app.cache.redis_client import get_redis
            redis = await get_redis()
            await redis.delete(CacheKey.unread_count(user_type, user_id))
        except Exception:
            pass

    # ── Core create (async — for route handlers / background tasks) ───────────

    @staticmethod
    async def create(
        db: Session,
        user_type: str,
        user_id: int,
        title: str,
        body: str,
        notification_type: NotificationType,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        channel: NotificationChannel = NotificationChannel.IN_APP,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        extra: Optional[dict] = None,
        send_email: bool = False,
        email_address: Optional[str] = None,
        dedup: bool = True,
    ) -> Optional[Notification]:
        """
        Persist a notification row, push it over WebSocket, and optionally
        enqueue an email delivery task.

        Returns the created ``Notification`` or ``None`` if deduplicated.
        """
        if dedup:
            dk = NotificationService._dedup_key(user_type, user_id, notification_type, reference_id)
            if await NotificationService._is_duplicate(dk):
                logger.info(
                    "[NOTIF] Dedup hit: %s/%s type=%s ref=%s",
                    user_type, user_id, notification_type, reference_id,
                )
                return None

        notif = Notification(
            user_type=user_type,
            user_id=user_id,
            title=title,
            body=body,
            notification_type=notification_type,
            priority=priority,
            channel=channel,
            reference_type=reference_type,
            reference_id=reference_id,
            extra=extra,
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)

        # Metrics
        NOTIFICATIONS_CREATED.labels(
            notification_type=notification_type.value,
            priority=priority.value,
        ).inc()

        # Invalidate cached unread count
        await NotificationService._invalidate_unread_cache(user_type, user_id)

        # Push over WebSocket (fire-and-forget)
        await ws_manager.send_personal(
            {
                "type":              "notification",
                "id":                notif.id,
                "title":             notif.title,
                "body":              notif.body,
                "notification_type": notif.notification_type,
                "priority":          notif.priority,
                "created_at":        notif.created_at.isoformat()
                                     if notif.created_at else None,
            },
            user_type,
            user_id,
        )

        # Enqueue email via Celery
        if send_email and email_address:
            try:
                from app.workers.tasks.notification_tasks import task_send_email
                task_send_email.apply_async(
                    args=[email_address, title, body],
                    queue="critical"
                    if priority == NotificationPriority.CRITICAL
                    else "standard",
                )
            except Exception as exc:
                logger.warning("[NOTIF] Email task enqueue failed: %s", exc)

        return notif

    # ── Core create (sync — for Celery workers that can't await) ─────────────

    @staticmethod
    def create_sync(
        db: Session,
        user_type: str,
        user_id: int,
        title: str,
        body: str,
        notification_type: NotificationType,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        channel: NotificationChannel = NotificationChannel.IN_APP,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        extra: Optional[dict] = None,
    ) -> Notification:
        """
        Synchronous version — no Redis dedup, no WebSocket push.
        Use from Celery tasks or synchronous code paths.
        """
        notif = Notification(
            user_type=user_type,
            user_id=user_id,
            title=title,
            body=body,
            notification_type=notification_type,
            priority=priority,
            channel=channel,
            reference_type=reference_type,
            reference_id=reference_id,
            extra=extra,
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)
        return notif

    # ── Read helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def get_list(
        db: Session,
        user_type: str,
        user_id: int,
        skip: int = 0,
        limit: int = 20,
        unread_only: bool = False,
    ) -> List[Notification]:
        q = db.query(Notification).filter(
            Notification.user_type == user_type,
            Notification.user_id == user_id,
        )
        if unread_only:
            q = q.filter(Notification.is_read == False)  # noqa: E712
        return q.order_by(Notification.created_at.desc()).offset(skip).limit(limit).all()

    @staticmethod
    def get_unread_count(db: Session, user_type: str, user_id: int) -> int:
        return (
            db.query(Notification)
            .filter(
                Notification.user_type == user_type,
                Notification.user_id == user_id,
                Notification.is_read == False,  # noqa: E712
            )
            .count()
        )

    # ── Mutation helpers ──────────────────────────────────────────────────────

    @staticmethod
    async def mark_read(
        db: Session,
        notification_id: int,
        user_type: str,
        user_id: int,
    ) -> Optional[Notification]:
        notif = (
            db.query(Notification)
            .filter(
                Notification.id == notification_id,
                Notification.user_type == user_type,
                Notification.user_id == user_id,
            )
            .first()
        )
        if notif and not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(notif)
            await NotificationService._invalidate_unread_cache(user_type, user_id)
        return notif

    @staticmethod
    async def mark_all_read(
        db: Session, user_type: str, user_id: int
    ) -> int:
        updated = (
            db.query(Notification)
            .filter(
                Notification.user_type == user_type,
                Notification.user_id == user_id,
                Notification.is_read == False,  # noqa: E712
            )
            .update(
                {
                    Notification.is_read: True,
                    Notification.read_at: datetime.now(timezone.utc),
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if updated:
            await NotificationService._invalidate_unread_cache(user_type, user_id)
        return updated

    # ── Broadcast helpers ─────────────────────────────────────────────────────

    @staticmethod
    def create_broadcast(
        db: Session,
        title: str,
        message: str,
        audience: BroadcastAudience,
        channel: BroadcastChannel,
        sent_by_id: int,
        recipient_emails: List[str],
        scheduled_at=None,
    ) -> BroadcastNotification:
        broadcast = BroadcastNotification(
            title=title,
            message=message,
            audience=audience,
            channel=channel,
            recipient_count=len(recipient_emails),
            status=BroadcastStatus.SCHEDULED if scheduled_at else BroadcastStatus.PENDING,
            scheduled_at=scheduled_at,
            sent_by_id=sent_by_id,
        )
        db.add(broadcast)
        db.commit()
        db.refresh(broadcast)

        BROADCASTS_TOTAL.labels(audience=audience.value, channel=channel.value).inc()

        if not scheduled_at:
            try:
                from app.workers.tasks.notification_tasks import task_process_broadcast
                task = task_process_broadcast.apply_async(
                    args=[broadcast.id, recipient_emails, title, message, channel],
                    queue="standard",
                )
                broadcast.celery_task_id = task.id
                db.commit()
            except Exception as exc:
                logger.error("[BROADCAST] Failed to enqueue Celery task: %s", exc)
                broadcast.status = BroadcastStatus.FAILED
                broadcast.error_message = str(exc)
                db.commit()

        return broadcast

    @staticmethod
    def get_broadcasts(
        db: Session, skip: int = 0, limit: int = 50
    ) -> List[BroadcastNotification]:
        return (
            db.query(BroadcastNotification)
            .order_by(BroadcastNotification.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    # ── School event triggers ─────────────────────────────────────────────────

    @staticmethod
    async def notify_new_school_registration(
        db: Session,
        institution_id: int,
        institution_name: str,
        admin_user_id: int = 1,
    ) -> None:
        """
        Notify the global admin when a new school registers.

        ``admin_user_id`` defaults to 1 (the seeded admin).  Update this when
        multi-admin support is introduced.
        """
        await NotificationService.create(
            db=db,
            user_type="global_admin",
            user_id=admin_user_id,
            title="New School Registration",
            body=(
                f'"{institution_name}" has submitted a registration request '
                f"and is awaiting verification."
            ),
            notification_type=NotificationType.SCHOOL_REGISTRATION,
            priority=NotificationPriority.HIGH,
            reference_type="institution",
            reference_id=institution_id,
            dedup=True,
        )

    @staticmethod
    async def notify_school_status_change(
        db: Session,
        institution_id: int,
        institution_name: str,
        new_status: str,
        admin_user_id: int = 1,
    ) -> None:
        """Notify the global admin when a school's status changes."""
        _status_map = {
            "approved":  ("School Approved",          NotificationPriority.MEDIUM),
            "rejected":  ("School Registration Rejected", NotificationPriority.HIGH),
            "suspended": ("School Suspended",          NotificationPriority.HIGH),
        }
        title, priority = _status_map.get(new_status, ("School Status Changed", NotificationPriority.MEDIUM))
        body = f'"{institution_name}" status has been updated to: {new_status}.'

        await NotificationService.create(
            db=db,
            user_type="global_admin",
            user_id=admin_user_id,
            title=title,
            body=body,
            notification_type=NotificationType.SCHOOL_STATUS_CHANGE,
            priority=priority,
            reference_type="institution",
            reference_id=institution_id,
            dedup=False,   # status changes should always be recorded
        )
