from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_global_admin
from app.schemas.institution import (
    BulkUploadResult,
    InstitutionCreate,
    InstitutionResponse,
    InstitutionStats,
    InstitutionUpdate,
    StatusUpdate,
)
from app.services.school.school_service import SchoolService

router = APIRouter()


# ── Notification background helpers ───────────────────────────────────────────

async def _bg_notify_registration(institution_id: int, institution_name: str) -> None:
    """Run as a FastAPI background task after school registration."""
    from app.database.session import SessionLocal
    from app.services.notification.notification_service import NotificationService
    db = SessionLocal()
    try:
        await NotificationService.notify_new_school_registration(
            db, institution_id, institution_name
        )
    finally:
        db.close()


async def _bg_notify_status_change(
    institution_id: int, institution_name: str, new_status: str
) -> None:
    """Run as a FastAPI background task after a status transition."""
    from app.database.session import SessionLocal
    from app.services.notification.notification_service import NotificationService
    db = SessionLocal()
    try:
        await NotificationService.notify_school_status_change(
            db, institution_id, institution_name, new_status
        )
    finally:
        db.close()


# ── Stats (static path — MUST be above /{inst_id}) ────────────────────────────
@router.get("/stats", response_model=InstitutionStats)
def get_stats(
    db: Session = Depends(get_db),
    _: dict = Depends(require_global_admin),
):
    """Return aggregate counts for the dashboard analytics card."""
    return SchoolService.get_stats(db)


# ── Excel template download ────────────────────────────────────────────────────
@router.get("/template")
def download_template(
    _: dict = Depends(require_global_admin),
):
    """Generate and stream the bulk-upload .xlsx template."""
    content = SchoolService.generate_excel_template()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="institution_template.xlsx"'},
    )


# ── List all ──────────────────────────────────────────────────────────────────
@router.get("/", response_model=List[InstitutionResponse])
def list_institutions(
    skip:          int            = Query(0,    ge=0),
    limit:         int            = Query(100,  ge=1, le=500),
    status_filter: Optional[str]  = Query(None, alias="status"),
    search:        Optional[str]  = Query(None),
    db:            Session        = Depends(get_db),
    _:             dict           = Depends(require_global_admin),
):
    """List institutions with optional status filter and full-text search."""
    return SchoolService.list(db, skip=skip, limit=limit,
                              status_filter=status_filter, search=search)


# ── Create single (JSON form) ─────────────────────────────────────────────────
@router.post("/", response_model=InstitutionResponse, status_code=201)
async def create_institution(
    payload:          InstitutionCreate,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    _:                dict    = Depends(require_global_admin),
):
    """Register a new institution via the multi-section form."""
    institution = SchoolService.create(db, payload)
    background_tasks.add_task(
        _bg_notify_registration, institution.id, institution.name
    )
    return institution


# ── Bulk Excel upload ─────────────────────────────────────────────────────────
@router.post("/upload-excel", response_model=BulkUploadResult)
def upload_excel(
    file: UploadFile = File(...),
    db:   Session    = Depends(get_db),
    _:    dict       = Depends(require_global_admin),
):
    """
    Accept an .xlsx file (matching the /template format) and batch-insert
    institutions.  Returns counts of created / skipped rows plus error details.
    """
    raw = file.file.read()
    return SchoolService.bulk_create_from_excel(db, raw)


# ── Get single ────────────────────────────────────────────────────────────────
@router.get("/{inst_id}", response_model=InstitutionResponse)
def get_institution(
    inst_id: int,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    return SchoolService.get(db, inst_id)


# ── Update ────────────────────────────────────────────────────────────────────
@router.patch("/{inst_id}", response_model=InstitutionResponse)
def update_institution(
    inst_id: int,
    payload: InstitutionUpdate,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    return SchoolService.update(db, inst_id, payload)


# ── Delete ────────────────────────────────────────────────────────────────────
@router.delete("/{inst_id}", status_code=204)
def delete_institution(
    inst_id: int,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    SchoolService.delete(db, inst_id)


# ── Approve ───────────────────────────────────────────────────────────────────
@router.post("/{inst_id}/approve", response_model=InstitutionResponse)
async def approve_institution(
    inst_id:          int,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    _:                dict    = Depends(require_global_admin),
):
    """Move institution to APPROVED status and set is_active=True."""
    institution = SchoolService.approve(db, inst_id)
    background_tasks.add_task(
        _bg_notify_status_change, institution.id, institution.name, "approved"
    )
    return institution


# ── Reject ────────────────────────────────────────────────────────────────────
@router.post("/{inst_id}/reject", response_model=InstitutionResponse)
async def reject_institution(
    inst_id:          int,
    background_tasks: BackgroundTasks,
    payload:          StatusUpdate = StatusUpdate(),
    db:               Session      = Depends(get_db),
    _:                dict         = Depends(require_global_admin),
):
    """Move institution to REJECTED status. Optionally supply a reason."""
    institution = SchoolService.reject(db, inst_id, reason=payload.reason)
    background_tasks.add_task(
        _bg_notify_status_change, institution.id, institution.name, "rejected"
    )
    return institution


# ── Suspend ───────────────────────────────────────────────────────────────────
@router.post("/{inst_id}/suspend", response_model=InstitutionResponse)
async def suspend_institution(
    inst_id:          int,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    _:                dict    = Depends(require_global_admin),
):
    """Move institution to SUSPENDED status and set is_active=False."""
    institution = SchoolService.suspend(db, inst_id)
    background_tasks.add_task(
        _bg_notify_status_change, institution.id, institution.name, "suspended"
    )
    return institution
