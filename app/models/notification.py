import enum

from sqlalchemy import (
    Boolean, Column, DateTime, Enum as SQLEnum,
    ForeignKey, Integer, JSON, String, Text,
)

from app.database.base import Base, TimestampMixin


class NotificationType(str, enum.Enum):
    SCHOOL_REGISTRATION  = "school_registration"
    SCHOOL_STATUS_CHANGE = "school_status_change"
    BROADCAST            = "broadcast"
    QUIZ_SCHEDULED       = "quiz_scheduled"
    QUIZ_RESULT          = "quiz_result"
    PASSWORD_RESET       = "password_reset"
    SYSTEM               = "system"


class NotificationPriority(str, enum.Enum):
    CRITICAL = "critical"
    HIGH     = "high"
    MEDIUM   = "medium"
    LOW      = "low"


class NotificationChannel(str, enum.Enum):
    IN_APP = "in_app"
    EMAIL  = "email"
    PUSH   = "push"
    SMS    = "sms"


class BroadcastAudience(str, enum.Enum):
    ALL     = "all"
    PAID    = "paid"
    PENDING = "pending"


class BroadcastChannel(str, enum.Enum):
    EMAIL = "email"
    SMS   = "sms"
    BOTH  = "both"


class BroadcastStatus(str, enum.Enum):
    PENDING    = "pending"
    PROCESSING = "processing"
    DELIVERED  = "delivered"
    FAILED     = "failed"
    SCHEDULED  = "scheduled"


class Notification(Base, TimestampMixin):
    """Targeted in-app notification for a specific user."""

    __tablename__ = "notifications"

    user_type         = Column(String(20), nullable=False, index=True)
    user_id           = Column(Integer, nullable=False, index=True)
    title             = Column(String(255), nullable=False)
    body              = Column(Text, nullable=False)
    notification_type = Column(
        SQLEnum(NotificationType, native_enum=False), nullable=False
    )
    priority = Column(
        SQLEnum(NotificationPriority, native_enum=False),
        default=NotificationPriority.MEDIUM,
    )
    is_read        = Column(Boolean, default=False, nullable=False)
    read_at        = Column(DateTime)
    channel        = Column(
        SQLEnum(NotificationChannel, native_enum=False),
        default=NotificationChannel.IN_APP,
    )
    reference_type = Column(String(50))   # e.g. "institution", "quiz"
    reference_id   = Column(Integer)      # FK to the referenced entity
    extra          = Column(JSON)         # arbitrary metadata


class BroadcastNotification(Base, TimestampMixin):
    """Admin-composed bulk notification sent to a group of institutions."""

    __tablename__ = "broadcast_notifications"

    title           = Column(String(255), nullable=False)
    message         = Column(Text, nullable=False)
    audience        = Column(
        SQLEnum(BroadcastAudience, native_enum=False), nullable=False
    )
    channel         = Column(
        SQLEnum(BroadcastChannel, native_enum=False), nullable=False
    )
    recipient_count = Column(Integer, default=0)
    status          = Column(
        SQLEnum(BroadcastStatus, native_enum=False),
        default=BroadcastStatus.PENDING,
        index=True,
    )
    scheduled_at    = Column(DateTime)
    sent_at         = Column(DateTime)
    sent_by_id      = Column(Integer, ForeignKey("global_admins.id"), nullable=True)
    celery_task_id  = Column(String(255))
    error_message   = Column(Text)


class NotificationPreference(Base, TimestampMixin):
    """Per-user notification delivery preferences."""

    __tablename__ = "notification_preferences"

    user_type        = Column(String(20), nullable=False, index=True)
    user_id          = Column(Integer, nullable=False, index=True)
    email_enabled    = Column(Boolean, default=True)
    push_enabled     = Column(Boolean, default=True)
    in_app_enabled   = Column(Boolean, default=True)
    digest_enabled   = Column(Boolean, default=False)
    digest_frequency = Column(String(20), default="daily")   # daily | weekly


class DeviceToken(Base, TimestampMixin):
    """FCM push notification device tokens."""

    __tablename__ = "device_tokens"

    user_type    = Column(String(20), nullable=False, index=True)
    user_id      = Column(Integer, nullable=False, index=True)
    token        = Column(Text, nullable=False)
    platform     = Column(String(20), default="web")   # web | ios | android
    is_active    = Column(Boolean, default=True)
    last_used_at = Column(DateTime)
