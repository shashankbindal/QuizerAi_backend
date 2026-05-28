from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.database.session import engine, SessionLocal
from app.database.base import Base
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.logging import RequestLoggingMiddleware

# Register all models with SQLAlchemy before create_all
import app.models.users          # noqa: F401
import app.models.institution    # noqa: F401
import app.models.classroom      # noqa: F401
import app.models.quiz           # noqa: F401
import app.models.assignment     # noqa: F401
import app.models.ai_session     # noqa: F401
import app.models.notification           # noqa: F401
import app.models.ai_question_bank      # noqa: F401
import app.models.ai_quiz               # noqa: F401
import app.models.ai_student_response   # noqa: F401
import app.models.ai_tutor_interaction  # noqa: F401
import app.models.ai_learning_profile   # noqa: F401

from app.models.users import GlobalAdmin

# Routes
from app.api.routes import auth as auth_router
from app.api.routes.admin import admins as admin_router
from app.api.routes.school import school as school_router
from app.api.routes.teacher import teacher as teacher_router
from app.api.routes.student import student as student_router
from app.api.routes import quiz as quiz_router
from app.api.routes import assignment as assignment_router
from app.api.routes.ai import ai as ai_router
from app.api.routes import notifications as notifications_router
from app.api.routes import health as health_router

configure_logging(debug=settings.DEBUG)

# ── Enable pgvector extension before creating tables ─────────────────────────
# This must run before Base.metadata.create_all() because the ai_questions
# and ai_tutor_interactions tables use Vector(1536) columns that require
# the 'vector' extension to exist in PostgreSQL.
from sqlalchemy import text as _sa_text

with engine.connect() as _conn:
    _conn.execute(_sa_text("CREATE EXTENSION IF NOT EXISTS vector"))
    _conn.commit()

Base.metadata.create_all(bind=engine)


def seed_global_admin() -> None:
    db = SessionLocal()
    try:
        exists = db.query(GlobalAdmin).filter(GlobalAdmin.email == "quizerai2707@gmail.com").first()
        if not exists:
            admin = GlobalAdmin(
                email="quizerai2707@gmail.com",
                full_name="QuizerAI Admin",
                hashed_password=hash_password("quizerai12"),
                is_active=True,
                is_superuser=True,
            )
            db.add(admin)
            db.commit()
            print("[seed] Global admin created: quizerai2707@gmail.com")
        else:
            print("[seed] Global admin already exists — skipping.")
    finally:
        db.close()


seed_global_admin()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

register_exception_handlers(app)

# ── Prometheus instrumentation ────────────────────────────────────────────────
# Exposes GET /metrics in Prometheus text format.
# Auto-instruments every route with http_requests_total and
# http_request_duration_seconds histograms.
Instrumentator(
    should_group_status_codes=False,
    should_ignore_untemplated=True,
    excluded_handlers=["/metrics", "/health"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(health_router.router,        prefix="/health",               tags=["Health"])
app.include_router(auth_router.router,          prefix="/api/v1/auth",          tags=["Auth"])
app.include_router(admin_router.router,         prefix="/api/v1/admin",         tags=["Admin"])
app.include_router(school_router.router,        prefix="/api/v1/school",        tags=["School"])
app.include_router(teacher_router.router,       prefix="/api/v1/teacher",       tags=["Teacher"])
app.include_router(student_router.router,       prefix="/api/v1/student",       tags=["Student"])
app.include_router(quiz_router.router,          prefix="/api/v1/quiz",          tags=["Quiz"])
app.include_router(assignment_router.router,    prefix="/api/v1/assignment",    tags=["Assignment"])
app.include_router(ai_router.router,            prefix="/api/v1/ai",            tags=["AI"])
app.include_router(notifications_router.router, prefix="/api/v1/notifications", tags=["Notifications"])


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}
