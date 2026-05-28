"""
AI Module Router — Aggregates all AI feature sub-routers.

Mounts:
  /quiz       — Quiz generation, submission, completion  (quiz_gen.py)
  /tutor      — WebSocket streaming tutor + session mgmt (tutor.py)
  /analytics  — Dashboard, topic drill-down, leaderboard (analytics.py)

All routes are prefixed with /api/v1/ai/ (set in main.py).

Example full paths:
  POST /api/v1/ai/quiz/generate
  WS   /api/v1/ai/tutor/ws?token=<jwt>
  GET  /api/v1/ai/analytics/dashboard
"""

from fastapi import APIRouter

from app.api.routes.ai.quiz_gen import router as quiz_router
from app.api.routes.ai.tutor import router as tutor_router
from app.api.routes.ai.analytics import router as analytics_router

router = APIRouter()

# ── Mount sub-routers with path prefixes ─────────────────────────────────────
router.include_router(quiz_router, prefix="/quiz", tags=["AI Quiz"])
router.include_router(tutor_router, prefix="/tutor", tags=["AI Tutor"])
router.include_router(analytics_router, prefix="/analytics", tags=["AI Analytics"])
