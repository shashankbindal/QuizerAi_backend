from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "quizerai",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.workers.tasks.ai_tasks",
        "app.workers.tasks.notification_tasks",
        "app.workers.tasks.quiz_tasks",
        "app.workers.tasks.rag_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    broker_connection_retry_on_startup=True,

    # ── Two priority queues ────────────────────────────────────────────────────
    # Start workers with:
    #   celery -A app.workers.celery_app worker --queues critical,standard
    task_queues={
        "critical": {
            "exchange":      "critical",
            "exchange_type": "direct",
            "routing_key":   "critical",
        },
        "standard": {
            "exchange":      "standard",
            "exchange_type": "direct",
            "routing_key":   "standard",
        },
    },
    task_default_queue="standard",
    task_default_exchange="standard",
    task_default_routing_key="standard",

    # ── Explicit task → queue routing ─────────────────────────────────────────
    task_routes={
        "app.workers.tasks.notification_tasks.task_send_email":           {"queue": "standard"},
        "app.workers.tasks.notification_tasks.task_send_push":            {"queue": "standard"},
        "app.workers.tasks.notification_tasks.task_process_broadcast":    {"queue": "standard"},
        "app.workers.tasks.notification_tasks.task_cleanup_notifications": {"queue": "standard"},
    },

    # ── Celery Beat schedule ───────────────────────────────────────────────────
    beat_schedule={
        "cleanup-old-read-notifications": {
            "task":     "app.workers.tasks.notification_tasks.task_cleanup_notifications",
            "schedule": 86_400.0,   # once a day
        },
    },
)
