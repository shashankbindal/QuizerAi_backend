"""Celery tasks for async notification delivery.

Queue assignments
-----------------
``standard`` (default)  — email, push, broadcast processing, cleanup
``critical``            — reserved for high-priority single emails
                          (e.g. password reset)
"""
from __future__ import annotations

import logging
from typing import List

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Single email delivery
# ─────────────────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.workers.tasks.notification_tasks.task_send_email",
    max_retries=3,
    default_retry_delay=60,
    queue="standard",
)
def task_send_email(
    self,
    to_email: str,
    subject: str,
    body: str,
    cta_url: str = "",
    cta_label: str = "",
) -> dict:
    try:
        from app.services.email.email_service import send_notification_email
        success = send_notification_email(to_email, subject, body, cta_url, cta_label)
        return {"success": success, "to": to_email}
    except Exception as exc:
        logger.error("[TASK:email] Failed for %s: %s", to_email, exc)
        raise self.retry(exc=exc)


# ─────────────────────────────────────────────────────────────────────────────
# FCM push delivery
# ─────────────────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.workers.tasks.notification_tasks.task_send_push",
    max_retries=3,
    default_retry_delay=30,
    queue="standard",
)
def task_send_push(
    self,
    device_token: str,
    title: str,
    body: str,
    data: dict | None = None,
) -> dict:
    try:
        from app.services.notification.push_service import FCMService
        success = FCMService.send(device_token, title, body, data)
        return {"success": success, "token_prefix": device_token[:20]}
    except Exception as exc:
        logger.error("[TASK:push] Failed: %s", exc)
        raise self.retry(exc=exc)


# ─────────────────────────────────────────────────────────────────────────────
# Broadcast processing
# ─────────────────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.workers.tasks.notification_tasks.task_process_broadcast",
    max_retries=2,
    default_retry_delay=120,
    queue="standard",
)
def task_process_broadcast(
    self,
    broadcast_id: int,
    recipient_emails: List[str],
    subject: str,
    message: str,
    channel: str,
) -> dict:
    """
    Deliver a broadcast notification to all specified recipients.

    1. Mark the broadcast row as PROCESSING.
    2. Send emails (if channel is 'email' or 'both').
    3. Mark as DELIVERED / FAILED with final counts.
    """
    from datetime import datetime, timezone

    from app.database.session import SessionLocal
    from app.models.notification import BroadcastNotification, BroadcastStatus

    sent = 0
    failed = 0

    # ── Mark as processing ────────────────────────────────────────────────────
    db = SessionLocal()
    try:
        bc = db.query(BroadcastNotification).filter(BroadcastNotification.id == broadcast_id).first()
        if bc:
            bc.status = BroadcastStatus.PROCESSING
            db.commit()
    except Exception as exc:
        logger.warning("[TASK:broadcast] Could not set PROCESSING status: %s", exc)
    finally:
        db.close()

    # ── Send emails ───────────────────────────────────────────────────────────
    if channel in ("email", "both"):
        from app.services.email.email_service import send_email

        html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"/></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:'Helvetica Neue',Arial,sans-serif">
  <table role="presentation" cellpadding="0" cellspacing="0"
         style="width:100%;max-width:600px;margin:40px auto;background:#fff;
                border-radius:16px;box-shadow:0 4px 24px rgba(0,0,0,.08);overflow:hidden">
    <tr>
      <td style="background:linear-gradient(135deg,#252064,#2cc2ca);padding:32px 40px;text-align:center">
        <h1 style="color:#fff;font-size:22px;font-weight:700;margin:0">QuizerAI</h1>
      </td>
    </tr>
    <tr>
      <td style="padding:36px 40px">
        <h2 style="color:#1a1a2e;font-size:20px;font-weight:600;margin:0 0 16px">{subject}</h2>
        <p style="color:#444;font-size:15px;line-height:1.7;margin:0">{message}</p>
      </td>
    </tr>
    <tr>
      <td style="background:#f9f9fb;padding:20px 40px;border-top:1px solid #eee;text-align:center">
        <p style="color:#9ca3af;font-size:12px;margin:0">
          &copy; QuizerAI Platform &middot; Automated message &mdash; do not reply.
        </p>
      </td>
    </tr>
  </table>
</body>
</html>"""

        for email_addr in recipient_emails:
            try:
                ok = send_email(email_addr, subject, html, message)
                if ok:
                    sent += 1
                else:
                    failed += 1
            except Exception as exc:
                logger.error("[TASK:broadcast] Email to %s: %s", email_addr, exc)
                failed += 1

    # ── Mark final status ─────────────────────────────────────────────────────
    db = SessionLocal()
    try:
        bc = db.query(BroadcastNotification).filter(BroadcastNotification.id == broadcast_id).first()
        if bc:
            bc.status = (
                BroadcastStatus.FAILED
                if sent == 0 and failed > 0
                else BroadcastStatus.DELIVERED
            )
            bc.sent_at = datetime.now(timezone.utc)
            bc.recipient_count = sent
            if failed > 0:
                bc.error_message = f"{failed} recipient(s) failed"
            db.commit()
    except Exception as exc:
        logger.warning("[TASK:broadcast] Could not finalise status: %s", exc)
    finally:
        db.close()

    logger.info("[TASK:broadcast] id=%d sent=%d failed=%d", broadcast_id, sent, failed)
    return {"broadcast_id": broadcast_id, "sent": sent, "failed": failed}


# ─────────────────────────────────────────────────────────────────────────────
# Cleanup (Celery Beat)
# ─────────────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="app.workers.tasks.notification_tasks.task_cleanup_notifications",
    queue="standard",
)
def task_cleanup_notifications() -> dict:
    """Delete read in-app notifications older than 90 days."""
    from datetime import datetime, timedelta, timezone

    from app.database.session import SessionLocal
    from app.models.notification import Notification

    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    db = SessionLocal()
    try:
        deleted = (
            db.query(Notification)
            .filter(
                Notification.is_read == True,   # noqa: E712
                Notification.created_at < cutoff,
            )
            .delete(synchronize_session=False)
        )
        db.commit()
        logger.info("[CLEANUP] Deleted %d old notifications", deleted)
        return {"deleted": deleted}
    except Exception as exc:
        logger.error("[CLEANUP] Failed: %s", exc)
        return {"deleted": 0, "error": str(exc)}
    finally:
        db.close()
