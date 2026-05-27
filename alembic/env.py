"""
Alembic migration environment.

Key behaviours:
  * Pulls the live DATABASE_URL from app.core.config.settings (reads .env).
  * Imports every model module so SQLAlchemy's metadata is fully populated
    before autogenerate compares it to the database schema.
  * Supports both --offline (SQL-only) and online (direct DB connection) modes.
"""
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# ── Load app config (reads .env via pydantic-settings) ───────────────────────
from app.core.config import settings

# ── Import Base + ALL model modules ──────────────────────────────────────────
# Each import registers the model's Table with Base.metadata so autogenerate
# can detect new / changed / removed columns automatically.
from app.database.base import Base  # noqa: F401

import app.models.users          # noqa: F401
import app.models.institution    # noqa: F401
import app.models.classroom      # noqa: F401
import app.models.quiz           # noqa: F401
import app.models.assignment     # noqa: F401
import app.models.ai_session     # noqa: F401
import app.models.notification   # noqa: F401

# ── Alembic Config object ─────────────────────────────────────────────────────
config = context.config

# Override sqlalchemy.url with the real URL built from settings / .env so we
# never hard-code credentials in alembic.ini.
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Set up Python logging from the ini file (if present).
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Point autogenerate at our metadata.
target_metadata = Base.metadata


# ── Offline mode (emit SQL to stdout, no live connection) ─────────────────────
def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online mode (connect to DB and apply migrations) ──────────────────────────
def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,           # detect column-type changes
            compare_server_default=True, # detect default-value changes
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
