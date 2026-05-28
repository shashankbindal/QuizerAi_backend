from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.models.notification import (
    BroadcastAudience,
    BroadcastChannel,
    BroadcastStatus,
    NotificationChannel,
    NotificationPriority,
    NotificationType,
)


# ── In-app Notification ───────────────────────────────────────────────────────

class NotificationOut(BaseModel):
    id: int
    user_type: str
    user_id: int
    title: str
    body: str
    notification_type: NotificationType
    priority: NotificationPriority
    is_read: bool
    read_at: Optional[datetime] = None
    channel: NotificationChannel
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    extra: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UnreadCountOut(BaseModel):
    unread_count: int


# ── Broadcast Notification ───────────────────────────────────────────────────

class BroadcastCreate(BaseModel):
    title: str
    message: str
    audience: BroadcastAudience = BroadcastAudience.ALL
    channel: BroadcastChannel = BroadcastChannel.EMAIL
    scheduled_at: Optional[datetime] = None


class BroadcastOut(BaseModel):
    id: int
    title: str
    message: str
    audience: BroadcastAudience
    channel: BroadcastChannel
    recipient_count: int
    status: BroadcastStatus
    scheduled_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    sent_by_id: Optional[int] = None
    celery_task_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Preferences ──────────────────────────────────────────────────────────────

class PreferenceOut(BaseModel):
    id: int
    user_type: str
    user_id: int
    email_enabled: bool
    push_enabled: bool
    in_app_enabled: bool
    digest_enabled: bool
    digest_frequency: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PreferenceUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    push_enabled: Optional[bool] = None
    in_app_enabled: Optional[bool] = None
    digest_enabled: Optional[bool] = None
    digest_frequency: Optional[str] = None


# ── Device Token ─────────────────────────────────────────────────────────────

class DeviceTokenCreate(BaseModel):
    token: str
    platform: str = "web"


class DeviceTokenOut(BaseModel):
    id: int
    platform: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
