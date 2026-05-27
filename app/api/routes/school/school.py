from typing import List, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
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
def create_institution(
    payload: InstitutionCreate,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    """Register a new institution via the multi-section form."""
    return SchoolService.create(db, payload)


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
def approve_institution(
    inst_id: int,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    """Move institution to APPROVED status and set is_active=True."""
    return SchoolService.approve(db, inst_id)


# ── Reject ────────────────────────────────────────────────────────────────────
@router.post("/{inst_id}/reject", response_model=InstitutionResponse)
def reject_institution(
    inst_id: int,
    payload: StatusUpdate = StatusUpdate(),
    db:      Session      = Depends(get_db),
    _:       dict         = Depends(require_global_admin),
):
    """Move institution to REJECTED status. Optionally supply a reason."""
    return SchoolService.reject(db, inst_id, reason=payload.reason)


# ── Suspend ───────────────────────────────────────────────────────────────────
@router.post("/{inst_id}/suspend", response_model=InstitutionResponse)
def suspend_institution(
    inst_id: int,
    db:      Session = Depends(get_db),
    _:       dict    = Depends(require_global_admin),
):
    """Move institution to SUSPENDED status and set is_active=False."""
    return SchoolService.suspend(db, inst_id)
