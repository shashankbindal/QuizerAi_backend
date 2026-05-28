"""Public institution registration endpoint (no auth required)."""
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_global_admin
from app.models.institution import InstitutionType, BoardAffiliation
from app.schemas.institution import InstitutionCreate, InstitutionResponse, SubscriptionUpdate
from app.services.school.school_service import SchoolService

logger = logging.getLogger(__name__)
router = APIRouter()


async def _bg_notify_registration(institution_id: int, institution_name: str) -> None:
    from app.database.session import SessionLocal
    from app.services.notification.notification_service import NotificationService
    db = SessionLocal()
    try:
        await NotificationService.notify_new_school_registration(db, institution_id, institution_name)
    finally:
        db.close()


@router.post("/", response_model=InstitutionResponse, status_code=201, summary="Register a new institution (public)")
async def register_institution(
    background_tasks: BackgroundTasks,
    # Required fields as form data to support optional logo upload
    name:                   str          = Form(...),
    institution_type:       str          = Form(...),
    board_affiliation:      str          = Form(...),
    registration_number:    str          = Form(...),
    official_email:         str          = Form(...),
    primary_contact_name:   str          = Form(...),
    primary_contact_mobile: str          = Form(...),
    primary_contact_email:  str          = Form(...),
    total_students:         int          = Form(0),
    affiliation_number:     Optional[str] = Form(None),
    udise_code:             Optional[str] = Form(None),
    year_established:       Optional[int] = Form(None),
    medium_of_instruction:  Optional[str] = Form(None),
    classes_offered:        Optional[str] = Form(None),
    official_website:       Optional[str] = Form(None),
    address_line1:          Optional[str] = Form(None),
    address_line2:          Optional[str] = Form(None),
    city:                   Optional[str] = Form(None),
    district:               Optional[str] = Form(None),
    state:                  Optional[str] = Form(None),
    pincode:                Optional[str] = Form(None),
    country:                str           = Form("India"),
    principal_name:         Optional[str] = Form(None),
    principal_mobile:       Optional[str] = Form(None),
    principal_email:        Optional[str] = Form(None),
    logo:                   Optional[UploadFile] = File(None),
    db:                     Session       = Depends(get_db),
):
    logo_s3_key: Optional[str] = None
    if logo and logo.filename:
        try:
            from app.utils.s3 import upload_file_to_s3
            file_bytes = await logo.read()
            logo_s3_key = upload_file_to_s3(file_bytes, logo.filename, logo.content_type or "image/png")
        except Exception as exc:
            logger.warning("Logo upload failed, continuing without logo: %s", exc)

    payload = InstitutionCreate(
        name=name,
        institution_type=institution_type,
        board_affiliation=board_affiliation,
        registration_number=registration_number,
        official_email=official_email,
        primary_contact_name=primary_contact_name,
        primary_contact_mobile=primary_contact_mobile,
        primary_contact_email=primary_contact_email,
        total_students=total_students,
        affiliation_number=affiliation_number,
        udise_code=udise_code,
        year_established=year_established,
        medium_of_instruction=medium_of_instruction,
        classes_offered=classes_offered,
        official_website=official_website,
        address_line1=address_line1,
        address_line2=address_line2,
        city=city,
        district=district,
        state=state,
        pincode=pincode,
        country=country,
        principal_name=principal_name,
        principal_mobile=principal_mobile,
        principal_email=principal_email,
    )

    institution = SchoolService.create(db, payload, logo_s3_key=logo_s3_key)
    background_tasks.add_task(_bg_notify_registration, institution.id, institution.name)
    return institution


@router.post("/json", response_model=InstitutionResponse, status_code=201, summary="Register institution via JSON (no logo)")
async def register_institution_json(
    payload: InstitutionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    institution = SchoolService.create(db, payload)
    background_tasks.add_task(_bg_notify_registration, institution.id, institution.name)
    return institution
