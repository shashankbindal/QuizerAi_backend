"""
Prometheus custom metrics for QuizerAI.

HTTP request metrics are handled automatically by
``prometheus_fastapi_instrumentator`` (registered in main.py).

All metrics here are application-level counters and gauges:
  - WebSocket active connections
  - Notifications created / emails sent / FCM pushes sent
  - DB connection-pool stats
  - Celery task counters
"""
from prometheus_client import Counter, Gauge, Histogram

# ── WebSocket ─────────────────────────────────────────────────────────────────

WS_CONNECTIONS = Gauge(
    "quizerai_ws_connections_active",
    "Number of currently active WebSocket connections",
    ["user_type"],
)

# ── Notifications ─────────────────────────────────────────────────────────────

NOTIFICATIONS_CREATED = Counter(
    "quizerai_notifications_created_total",
    "Total in-app notifications created",
    ["notification_type", "priority"],
)

BROADCASTS_TOTAL = Counter(
    "quizerai_broadcasts_total",
    "Total broadcast notifications dispatched",
    ["audience", "channel"],
)

# ── Email delivery ────────────────────────────────────────────────────────────

EMAILS_SENT = Counter(
    "quizerai_emails_sent_total",
    "Total email delivery attempts",
    ["provider", "status"],   # provider: ses | smtp,  status: success | failure
)

# ── FCM push ──────────────────────────────────────────────────────────────────

PUSH_SENT = Counter(
    "quizerai_push_sent_total",
    "Total FCM push notification attempts",
    ["status"],               # status: success | failure
)

# ── Celery tasks ──────────────────────────────────────────────────────────────

CELERY_TASKS = Counter(
    "quizerai_celery_tasks_total",
    "Total Celery tasks processed",
    ["task_name", "status"],  # status: success | failure | retry
)

# ── Database pool ─────────────────────────────────────────────────────────────

DB_POOL_SIZE = Gauge(
    "quizerai_db_pool_size",
    "SQLAlchemy connection pool configured size",
)

DB_POOL_CHECKED_OUT = Gauge(
    "quizerai_db_pool_checked_out",
    "SQLAlchemy connections currently checked out",
)

DB_POOL_OVERFLOW = Gauge(
    "quizerai_db_pool_overflow",
    "SQLAlchemy connections currently overflowed",
)

# ── Slow-query histogram ──────────────────────────────────────────────────────

DB_QUERY_DURATION = Histogram(
    "quizerai_db_query_duration_seconds",
    "SQLAlchemy query duration in seconds",
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)
