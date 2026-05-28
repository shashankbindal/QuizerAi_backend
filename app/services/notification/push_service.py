"""Firebase Cloud Messaging (FCM) push notification service.

Uses the Firebase Admin SDK (HTTP v1 API) — the only supported approach
since Google shut down the legacy server-key endpoint on June 20 2024.

Configuration (set ONE of the following in .env):
  FIREBASE_SERVICE_ACCOUNT_PATH  — path to the downloaded service-account JSON
  FIREBASE_SERVICE_ACCOUNT_JSON  — full JSON content as a single-line string
                                   (preferred for ECS / container deployments)

The Admin SDK is initialised lazily on first use so the app starts even
if Firebase credentials are not configured.
"""
from __future__ import annotations

import json
import logging
import os
from typing import List, Optional

logger = logging.getLogger(__name__)

# ── Lazy initialisation ───────────────────────────────────────────────────────

_app_initialised = False


def _init_firebase() -> bool:
    """Initialise the Firebase Admin app once.  Returns True if ready."""
    global _app_initialised
    if _app_initialised:
        return True

    from app.core.config import settings
from app.core.metrics import PUSH_SENT

    try:
        import firebase_admin
        from firebase_admin import credentials

        # Already initialised (e.g. during hot-reload in dev)
        if firebase_admin._apps:
            _app_initialised = True
            return True

        cred = None

        # ── Option 1: full JSON string in env var (ECS / secrets manager) ────
        if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
            try:
                svc = json.loads(settings.FIREBASE_SERVICE_ACCOUNT_JSON)
                cred = credentials.Certificate(svc)
                logger.info("[FCM] Initialised via FIREBASE_SERVICE_ACCOUNT_JSON")
            except json.JSONDecodeError as exc:
                logger.error("[FCM] FIREBASE_SERVICE_ACCOUNT_JSON is not valid JSON: %s", exc)
                return False

        # ── Option 2: path to the JSON file ──────────────────────────────────
        elif settings.FIREBASE_SERVICE_ACCOUNT_PATH:
            path = os.path.abspath(settings.FIREBASE_SERVICE_ACCOUNT_PATH)
            if not os.path.exists(path):
                logger.error("[FCM] Service-account file not found: %s", path)
                return False
            cred = credentials.Certificate(path)
            logger.info("[FCM] Initialised via FIREBASE_SERVICE_ACCOUNT_PATH: %s", path)

        else:
            logger.debug("[FCM] No Firebase credentials configured — push disabled")
            return False

        firebase_admin.initialize_app(cred)
        _app_initialised = True
        return True

    except Exception as exc:
        logger.error("[FCM] Firebase init failed: %s", exc)
        return False


# ── Service ───────────────────────────────────────────────────────────────────

class FCMService:
    """Send push notifications via Firebase Admin SDK (FCM HTTP v1 API)."""

    @staticmethod
    def send(
        device_token: str,
        title: str,
        body: str,
        data: Optional[dict] = None,
    ) -> bool:
        """Send a push notification to a single FCM device token."""
        if not _init_firebase():
            return False
        try:
            from firebase_admin import messaging

            msg = messaging.Message(
                notification=messaging.Notification(title=title, body=body),
                data={str(k): str(v) for k, v in (data or {}).items()},
                token=device_token,
            )
            response = messaging.send(msg)
            logger.info("[FCM] Sent to %s… — message_id: %s", device_token[:20], response)
            PUSH_SENT.labels(status="success").inc()
            return True
        except Exception as exc:
            logger.error("[FCM] Send error (token=%s…): %s", device_token[:20], exc)
            PUSH_SENT.labels(status="failure").inc()
            return False

    @staticmethod
    def send_multicast(
        tokens: List[str],
        title: str,
        body: str,
        data: Optional[dict] = None,
    ) -> dict:
        """Send the same push notification to up to 500 device tokens at once."""
        if not tokens:
            return {"success": 0, "failure": 0}
        if not _init_firebase():
            return {"success": 0, "failure": len(tokens)}
        try:
            from firebase_admin import messaging

            msg = messaging.MulticastMessage(
                notification=messaging.Notification(title=title, body=body),
                data={str(k): str(v) for k, v in (data or {}).items()},
                tokens=tokens,
            )
            batch_response = messaging.send_each_for_multicast(msg)
            success = batch_response.success_count
            failure = batch_response.failure_count
            logger.info("[FCM] Multicast: success=%d failure=%d", success, failure)

            # Log individual failures for debugging
            for idx, resp in enumerate(batch_response.responses):
                if not resp.success:
                    logger.warning(
                        "[FCM] Token[%d] failed: %s",
                        idx,
                        resp.exception,
                    )

            return {"success": success, "failure": failure}
        except Exception as exc:
            logger.error("[FCM] Multicast error: %s", exc)
            return {"success": 0, "failure": len(tokens)}
