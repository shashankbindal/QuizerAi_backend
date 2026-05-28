"""GA-only institution management endpoints."""
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_global_admin
from app.schemas.institution import (
    InstitutionResponse,
    InstitutionUpdate,
    StatusUpdate,
    SubscriptionUpdate,
)
from app.services.school.school_service import SchoolService

router = APIRouter()


async def _bg_notify_status_change(institution_id: int, institution_name: str, new_status: str) -> None:
    from app.database.session import SessionLocal
    from app.services.notification.notification_service import NotificationService
    db = SessionLocal()
    try:
        await NotificationService.notify_school_status_change(db, institution_id, institution_name, new_status)
    finally:
        db.close()


@router.get("/", response_model=List[InstitutionResponse])
def list_institutions(
    skip:          int           = Query(0, ge=0),
    limit:         int           = Query(100, ge=1, le=500),
    status_filter: Optional[str] = Query(None, alias="status"),
    search:        Optional[str] = Query(None),
    db:            Session       = Depends(get_db),
    _:             dict          = Depends(require_global_admin),
):
    return SchoolService.list(db, skip=skip, limit=limit, status_filter=status_filter, search=search)


@router.get("/{inst_id}", response_model=InstitutionResponse)
def get_institution(
    inst_id: int,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    return SchoolService.get(db, inst_id)


@router.patch("/{inst_id}", response_model=InstitutionResponse)
def update_institution(
    inst_id: int,
    payload: InstitutionUpdate,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    return SchoolService.update(db, inst_id, payload)


@router.put("/{inst_id}/verify", response_model=InstitutionResponse)
async def verify_institution(
    inst_id:          int,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    _:                dict    = Depends(require_global_admin),
):
    """Mark institution as verified and set status=active."""
    institution = SchoolService.verify(db, inst_id)
    background_tasks.add_task(_bg_notify_status_change, institution.id, institution.name, "active")
    return institution


@router.put("/{inst_id}/suspend", response_model=InstitutionResponse)
async def suspend_institution(
    inst_id:          int,
    background_tasks: BackgroundTasks,
    payload:          StatusUpdate = StatusUpdate(),
    db:               Session      = Depends(get_db),
    _:                dict         = Depends(require_global_admin),
):
    """Suspend an institution."""
    institution = SchoolService.suspend(db, inst_id)
    background_tasks.add_task(_bg_notify_status_change, institution.id, institution.name, "suspended")
    return institution


@router.put("/{inst_id}/subscription", response_model=InstitutionResponse)
def update_subscription(
    inst_id: int,
    payload: SubscriptionUpdate,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    """GA sets the subscription plan and expiry for an institution."""
    return SchoolService.update_subscription(db, inst_id, payload)
