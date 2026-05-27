"""add_notification_tables

Revision ID: f4e5d6c7b8a9
Revises: 37a1d34a3273
Create Date: 2026-05-27 18:00:00.000000

Adds four notification-related tables:
  - notifications             in-app notifications per user
  - broadcast_notifications   admin-composed bulk notifications
  - notification_preferences  per-user delivery preferences
  - device_tokens             FCM push notification tokens

Also creates the required PostgreSQL ENUM types.
"""
import sqlalchemy as sa
from alembic import op

# ---------------------------------------------------------------------------
revision     = "f4e5d6c7b8a9"
down_revision = "37a1d34a3273"
branch_labels = None
depends_on    = None


def _create_enum_if_not_exists(name: str, values: str) -> None:
    """CREATE TYPE <name> AS ENUM (<values>) — idempotent, works on all PG versions."""
    op.execute(
        f"DO $$ BEGIN "
        f"CREATE TYPE {name} AS ENUM ({values}); "
        f"EXCEPTION WHEN duplicate_object THEN null; "
        f"END $$;"
    )


def upgrade() -> None:
    # ── Skip if tables already exist (create_all in main.py may have run) ─────
    bind = op.get_bind()
    existing = sa.inspect(bind).get_table_names()
    if "notifications" in existing:
        return

    # ── Enum types (idempotent — safe even when create_all already ran) ────────
    _create_enum_if_not_exists(
        "notificationtype",
        "'school_registration','school_status_change','broadcast',"
        "'quiz_scheduled','quiz_result','password_reset','system'",
    )
    _create_enum_if_not_exists(
        "notificationpriority",
        "'critical','high','medium','low'",
    )
    _create_enum_if_not_exists(
        "notificationchannel",
        "'in_app','email','push','sms'",
    )
    _create_enum_if_not_exists(
        "broadcastaudience",
        "'all','paid','pending'",
    )
    _create_enum_if_not_exists(
        "broadcastchannel",
        "'email','sms','both'",
    )
    _create_enum_if_not_exists(
        "broadcaststatus",
        "'pending','processing','delivered','failed','scheduled'",
    )

    # ── notifications ─────────────────────────────────────────────────────────
    op.create_table(
        "notifications",
        sa.Column("id",         sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("user_type",  sa.String(20), nullable=False),
        sa.Column("user_id",    sa.Integer(),  nullable=False),
        sa.Column("title",      sa.String(255), nullable=False),
        sa.Column("body",       sa.Text(), nullable=False),
        sa.Column(
            "notification_type",
            sa.Enum(
                "school_registration", "school_status_change", "broadcast",
                "quiz_scheduled", "quiz_result", "password_reset", "system",
                name="notificationtype",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Enum("critical", "high", "medium", "low",
                    name="notificationpriority", create_type=False),
            nullable=True,
        ),
        sa.Column("is_read",        sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at",        sa.DateTime(), nullable=True),
        sa.Column(
            "channel",
            sa.Enum("in_app", "email", "push", "sms",
                    name="notificationchannel", create_type=False),
            nullable=True,
        ),
        sa.Column("reference_type", sa.String(50), nullable=True),
        sa.Column("reference_id",   sa.Integer(), nullable=True),
        sa.Column("extra",          sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_id",        "notifications", ["id"])
    op.create_index("ix_notifications_user_type", "notifications", ["user_type"])
    op.create_index("ix_notifications_user_id",   "notifications", ["user_id"])

    # ── broadcast_notifications ───────────────────────────────────────────────
    op.create_table(
        "broadcast_notifications",
        sa.Column("id",         sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("title",   sa.String(255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "audience",
            sa.Enum("all", "paid", "pending",
                    name="broadcastaudience", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "channel",
            sa.Enum("email", "sms", "both",
                    name="broadcastchannel", create_type=False),
            nullable=False,
        ),
        sa.Column("recipient_count", sa.Integer(), nullable=True, server_default=sa.text("0")),
        sa.Column(
            "status",
            sa.Enum("pending", "processing", "delivered", "failed", "scheduled",
                    name="broadcaststatus", create_type=False),
            nullable=True,
        ),
        sa.Column("scheduled_at",   sa.DateTime(), nullable=True),
        sa.Column("sent_at",        sa.DateTime(), nullable=True),
        sa.Column("sent_by_id",     sa.Integer(), sa.ForeignKey("global_admins.id"), nullable=True),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("error_message",  sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_broadcast_notifications_id",     "broadcast_notifications", ["id"])
    op.create_index("ix_broadcast_notifications_status", "broadcast_notifications", ["status"])

    # ── notification_preferences ──────────────────────────────────────────────
    op.create_table(
        "notification_preferences",
        sa.Column("id",         sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("user_type",       sa.String(20), nullable=False),
        sa.Column("user_id",         sa.Integer(), nullable=False),
        sa.Column("email_enabled",   sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("push_enabled",    sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("in_app_enabled",  sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("digest_enabled",  sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("digest_frequency", sa.String(20), nullable=True, server_default=sa.text("'daily'")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_type", "user_id", name="uq_notification_preferences_user"),
    )
    op.create_index("ix_notification_preferences_id",        "notification_preferences", ["id"])
    op.create_index("ix_notification_preferences_user_type", "notification_preferences", ["user_type"])
    op.create_index("ix_notification_preferences_user_id",   "notification_preferences", ["user_id"])

    # ── device_tokens ─────────────────────────────────────────────────────────
    op.create_table(
        "device_tokens",
        sa.Column("id",           sa.Integer(), nullable=False),
        sa.Column("created_at",   sa.DateTime(), nullable=True),
        sa.Column("updated_at",   sa.DateTime(), nullable=True),
        sa.Column("user_type",    sa.String(20), nullable=False),
        sa.Column("user_id",      sa.Integer(), nullable=False),
        sa.Column("token",        sa.Text(), nullable=False),
        sa.Column("platform",     sa.String(20), nullable=True, server_default=sa.text("'web'")),
        sa.Column("is_active",    sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_device_tokens_id",        "device_tokens", ["id"])
    op.create_index("ix_device_tokens_user_type", "device_tokens", ["user_type"])
    op.create_index("ix_device_tokens_user_id",   "device_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_table("device_tokens")
    op.drop_table("notification_preferences")
    op.drop_table("broadcast_notifications")
    op.drop_table("notifications")
    op.execute("DROP TYPE IF EXISTS broadcaststatus")
    op.execute("DROP TYPE IF EXISTS broadcastchannel")
    op.execute("DROP TYPE IF EXISTS broadcastaudience")
    op.execute("DROP TYPE IF EXISTS notificationchannel")
    op.execute("DROP TYPE IF EXISTS notificationpriority")
    op.execute("DROP TYPE IF EXISTS notificationtype")
