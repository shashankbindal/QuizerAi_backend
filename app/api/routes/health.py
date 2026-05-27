"""Health-check and readiness endpoints.

Routes
------
GET /health        — full status (DB + Redis + version info)
GET /health/live   — liveness probe  (always 200 if process is up)
GET /health/ready  — readiness probe (200 only when DB + Redis are reachable)
"""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.core.config import settings
from app.core.metrics import DB_POOL_CHECKED_OUT, DB_POOL_OVERFLOW, DB_POOL_SIZE
from app.database.session import SessionLocal, engine

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Internal helpers ──────────────────────────────────────────────────────────

def _check_db() -> dict:
    """Run a lightweight DB ping and update pool-size gauges."""
    start = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency = round((time.perf_counter() - start) * 1000, 2)  # ms

        pool = engine.pool
        DB_POOL_SIZE.set(pool.size())
        DB_POOL_CHECKED_OUT.set(pool.checkedout())
        DB_POOL_OVERFLOW.set(pool.overflow())

        return {"status": "ok", "latency_ms": latency}
    except Exception as exc:
        logger.error("[HEALTH] DB check failed: %s", exc)
        return {"status": "error", "error": str(exc)}


async def _check_redis() -> dict:
    """Ping Redis and return latency."""
    start = time.perf_counter()
    try:
        from app.cache.redis_client import get_redis
        redis = await get_redis()
        await redis.ping()
        latency = round((time.perf_counter() - start) * 1000, 2)
        return {"status": "ok", "latency_ms": latency}
    except Exception as exc:
        logger.error("[HEALTH] Redis check failed: %s", exc)
        return {"status": "error", "error": str(exc)}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/live", tags=["Health"])
def liveness():
    """
    Kubernetes liveness probe.
    Returns 200 as long as the process is running.
    """
    return {"status": "alive"}


@router.get("/ready", tags=["Health"])
async def readiness(response: Response):
    """
    Kubernetes readiness probe.
    Returns 200 only when DB and Redis are both reachable.
    Fails with 503 if either dependency is down.
    """
    db_status    = _check_db()
    redis_status = await _check_redis()

    healthy = (
        db_status["status"]    == "ok" and
        redis_status["status"] == "ok"
    )

    if not healthy:
        response.status_code = 503

    return {
        "status":    "ready" if healthy else "not_ready",
        "db":        db_status,
        "redis":     redis_status,
    }


@router.get("", tags=["Health"])
@router.get("/", tags=["Health"])
async def full_health(response: Response):
    """
    Full health check — returns version, DB, and Redis status.
    Used by Grafana dashboards and uptime monitors.
    """
    db_status    = _check_db()
    redis_status = await _check_redis()

    healthy = (
        db_status["status"]    == "ok" and
        redis_status["status"] == "ok"
    )

    if not healthy:
        response.status_code = 503

    return {
        "status":  "healthy" if healthy else "degraded",
        "app":     settings.APP_NAME,
        "version": settings.APP_VERSION,
        "db":      db_status,
        "redis":   redis_status,
    }
