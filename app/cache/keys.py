"""Centralised Redis key definitions."""


class CacheKey:
    # ── User sessions ─────────────────────────────────────────────────────────
    USER_SESSION = "session:{user_id}"

    # ── Quiz results ──────────────────────────────────────────────────────────
    QUIZ_RESULT = "quiz_result:{attempt_id}"

    # ── Notification deduplication (SET NX, 24 h TTL) ─────────────────────────
    NOTIF_DEDUP = "notif_dedup:{dedup_key}"

    # ── Per-user notification rate-limit window ───────────────────────────────
    NOTIF_RATE_USER = "notif_rate:{user_type}:{user_id}:{window}"

    # ── Broadcast rate-limit per admin ────────────────────────────────────────
    BROADCAST_RATE = "broadcast_rate:{admin_id}:{window}"

    # ── Redis Pub/Sub channel for WebSocket fan-out ───────────────────────────
    NOTIF_CHANNEL = "notif:{user_type}:{user_id}"

    # ── Cached unread count (invalidated on new notif / mark-read) ────────────
    UNREAD_COUNT = "unread:{user_type}:{user_id}"

    # ── Helpers ───────────────────────────────────────────────────────────────
    @staticmethod
    def notif_dedup(dedup_key: str) -> str:
        return f"notif_dedup:{dedup_key}"

    @staticmethod
    def notif_channel(user_type: str, user_id: int) -> str:
        return f"notif:{user_type}:{user_id}"

    @staticmethod
    def unread_count(user_type: str, user_id: int) -> str:
        return f"unread:{user_type}:{user_id}"
