import io
import re
import random
import string
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.institution import Institution, InstitutionStatus
from app.schemas.institution import (
    BulkUploadResult,
    InstitutionCreate,
    InstitutionStats,
    InstitutionUpdate,
    SubscriptionUpdate,
)

# ── Helpers ──────────────────────────────────────────────────────────────────

def _generate_code(name: str, db: Session) -> str:
    """Generate a unique 8-character code: first 4 alpha chars of name + 4 random digits."""
    prefix = "".join(c for c in name.upper() if c.isalpha())[:4].ljust(4, "X")
    for _ in range(30):
        code = prefix + "".join(random.choices(string.digits, k=4))
        if not db.query(Institution).filter(Institution.code == code).first():
            return code
    raise RuntimeError("Could not generate a unique institution code — please try again.")


def _generate_slug(name: str, db: Session) -> str:
    """Generate a URL-safe unique slug from the institution name."""
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    slug = base
    counter = 1
    while db.query(Institution).filter(Institution.slug == slug).first():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


_VALID_TYPES        = {"school", "coaching", "college", "academy"}
_VALID_BOARDS       = {"cbse", "icse", "state_board", "ib", "cambridge", "other"}
_VALID_LEGAL_TYPES  = {"trust", "society", "pvt_ltd", "ngo", "government"}


def _normalize_col(s: str) -> str:
    """
    Normalise an Excel column header to a consistent lookup key.

    Steps
    -----
    1. Lowercase + strip asterisks/whitespace
    2. Collapse spaces AND forward-slashes into underscores
       (handles "Trust/Society Name" → "trust_society_name")
    3. Remove every remaining non-alphanumeric character except underscore
       and dot (keeps "govt." intact for partial matching)
    4. Collapse repeated underscores and strip leading/trailing underscores
    """
    s = s.lower().replace("*", "").strip()
    s = re.sub(r"[\s/]+", "_", s)
    s = re.sub(r"[^a-z0-9_.]+", "", s)
    return re.sub(r"_+", "_", s).strip("_")


# ── Header alias map ──────────────────────────────────────────────────────────
# Maps *normalised* alternative column names (from user-provided Excel files
# that don't exactly match our template labels) to their canonical field names.
_HEADER_ALIASES: dict = {
    # ── Board affiliation ─────────────────────────────────────────────────
    "board":                          "board_affiliation",
    "board_affiliation":              "board_affiliation",
    "board_type":                     "board_affiliation",
    # ── Registration number ───────────────────────────────────────────────
    "govt_registration_number":       "registration_number",
    "government_registration_number": "registration_number",
    "registration_number":            "registration_number",
    "reg_number":                     "registration_number",
    "reg_no":                         "registration_number",
    # ── Legal entity type ─────────────────────────────────────────────────
    "legal_entity_type":              "legal_entity_type",
    "legal_type":                     "legal_entity_type",
    "entity_type":                    "legal_entity_type",
    # ── Legal entity name ─────────────────────────────────────────────────
    "trust_society_name":             "legal_entity_name",
    "trust_society_company_name":     "legal_entity_name",
    "legal_entity_name":              "legal_entity_name",
    "trust_name":                     "legal_entity_name",
    "society_name":                   "legal_entity_name",
    "company_name":                   "legal_entity_name",
    "organization_name":              "legal_entity_name",
    "organisation_name":              "legal_entity_name",
    # ── Address ───────────────────────────────────────────────────────────
    "address":                        "address_line1",   # single-column fallback
    "full_address":                   "address_line1",
    "address_line_1":                 "address_line1",
    "address_line_2":                 "address_line2",
    "address1":                       "address_line1",
    "address2":                       "address_line2",
    # ── Pincode ───────────────────────────────────────────────────────────
    "pin":                            "pincode",
    "pin_code":                       "pincode",
    "postal_code":                    "pincode",
    "zip":                            "pincode",
    "zip_code":                       "pincode",
    # ── Student / teacher counts ──────────────────────────────────────────
    "no._of_students":                "total_students",
    "no._of_teachers":                "total_teachers",
    "num_students":                   "total_students",
    "num_teachers":                   "total_teachers",
    "number_of_students":             "total_students",
    "number_of_teachers":             "total_teachers",
    "student_count":                  "total_students",
    "teacher_count":                  "total_teachers",
    # ── Website / email ───────────────────────────────────────────────────
    "website":                        "official_website",
    "web":                            "official_website",
    "school_website":                 "official_website",
    "email":                          "official_email",
    "school_email":                   "official_email",
    # ── GST ───────────────────────────────────────────────────────────────
    "gstin":                          "gst_number",
    "gst":                            "gst_number",
    "gst_no":                         "gst_number",
    # ── PAN ───────────────────────────────────────────────────────────────
    "pan":                            "pan_number",
    "pan_no":                         "pan_number",
    # ── Signatory ─────────────────────────────────────────────────────────
    "authorized_signatory":           "authorized_signatory_name",
    "signatory_name":                 "authorized_signatory_name",
    "signatory_designation":          "authorized_signatory_designation",
    # ── Billing ───────────────────────────────────────────────────────────
    "billing_contact":                "billing_contact_person",
    "billing_name":                   "billing_contact_person",
    "billing_person":                 "billing_contact_person",
    "billing_contact_name":           "billing_contact_person",
    "billing_phone":                  "billing_mobile",
    # ── Purchase order ────────────────────────────────────────────────────
    "po_required":                    "purchase_order_required",
    "purchase_order":                 "purchase_order_required",
    "po":                             "purchase_order_required",
}


# Column order expected in Excel template
EXCEL_COLUMNS = [
    # Core (required)
    "name", "institution_type", "board_affiliation", "registration_number",
    "official_email", "primary_contact_name", "primary_contact_mobile",
    "primary_contact_email",
    # Academic (optional)
    "affiliation_number", "udise_code", "year_established", "official_website",
    "principal_name", "principal_mobile",
    # Address (optional)
    "address_line1", "address_line2", "city", "district", "state", "pincode",
    "total_students", "total_teachers",
    # Legal entity (optional)
    "legal_entity_type", "legal_entity_name", "pan_number", "gst_number",
    "authorized_signatory_name", "authorized_signatory_designation",
    # Billing (mandatory in form; optional in bulk import)
    "billing_contact_person", "billing_email", "billing_mobile",
    "billing_address", "purchase_order_required",
]

EXCEL_HEADERS = [
    # Core
    ("name",                   "Institution Name *"),
    ("institution_type",       "Type (school/coaching/college/academy) *"),
    ("board_affiliation",      "Board (cbse/icse/state_board/ib/cambridge/other) *"),
    ("registration_number",    "Govt. Registration Number *"),
    ("official_email",         "Official Email *"),
    ("primary_contact_name",   "Primary Contact Name *"),
    ("primary_contact_mobile", "Primary Contact Mobile *"),
    ("primary_contact_email",  "Primary Contact Email *"),
    # Academic / address
    ("affiliation_number",     "Affiliation Number"),
    ("udise_code",             "UDISE Code"),
    ("year_established",       "Year Established"),
    ("official_website",       "Official Website"),
    ("principal_name",         "Principal Name"),
    ("principal_mobile",       "Principal Mobile"),
    ("address_line1",          "Address Line 1"),
    ("address_line2",          "Address Line 2"),
    ("city",                   "City"),
    ("district",               "District"),
    ("state",                  "State"),
    ("pincode",                "Pincode"),
    ("total_students",         "Total Students"),
    ("total_teachers",         "Total Teachers"),
    # Legal entity
    ("legal_entity_type",               "Legal Entity Type (trust/society/pvt_ltd/ngo/government)"),
    ("legal_entity_name",               "Trust / Society / Company Name"),
    ("pan_number",                      "PAN Number"),
    ("gst_number",                      "GST Number"),
    ("authorized_signatory_name",       "Authorized Signatory Name"),
    ("authorized_signatory_designation","Authorized Signatory Designation"),
    # Billing
    ("billing_contact_person",  "Billing Contact Name"),
    ("billing_email",           "Billing Email"),
    ("billing_mobile",          "Billing Mobile"),
    ("billing_address",         "Billing Address"),
    ("purchase_order_required", "Purchase Order Required (yes/no)"),
]


# ── Service ───────────────────────────────────────────────────────────────────

class SchoolService:

    # ── Single create ────────────────────────────────────────────────────────
    @staticmethod
    def create(db: Session, payload: InstitutionCreate, logo_s3_key: Optional[str] = None) -> Institution:
        if db.query(Institution).filter(
            Institution.official_email == payload.official_email
        ).first():
            raise HTTPException(
                status_code=400,
                detail="An institution with this email is already registered.",
            )
        if payload.udise_code and db.query(Institution).filter(
            Institution.udise_code == payload.udise_code
        ).first():
            raise HTTPException(
                status_code=400,
                detail="An institution with this UDISE code already exists.",
            )

        code = _generate_code(payload.name, db)
        slug = _generate_slug(payload.name, db)
        inst = Institution(**payload.model_dump(), code=code, slug=slug, logo_s3_key=logo_s3_key)
        db.add(inst)
        db.commit()
        db.refresh(inst)
        return inst

    # ── List ─────────────────────────────────────────────────────────────────
    @staticmethod
    def list(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        status_filter: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Institution]:
        q = db.query(Institution)
        if status_filter and status_filter != "all":
            try:
                q = q.filter(Institution.status == InstitutionStatus(status_filter))
            except ValueError:
                pass
        if search:
            term = f"%{search.strip()}%"
            q = q.filter(
                Institution.name.ilike(term)
                | Institution.official_email.ilike(term)
                | Institution.code.ilike(term)
                | Institution.city.ilike(term)
            )
        return q.order_by(Institution.created_at.desc()).offset(skip).limit(limit).all()

    # ── Get single ───────────────────────────────────────────────────────────
    @staticmethod
    def get(db: Session, inst_id: int) -> Institution:
        inst = db.query(Institution).filter(Institution.id == inst_id).first()
        if not inst:
            raise HTTPException(status_code=404, detail="Institution not found.")
        return inst

    # ── Update ───────────────────────────────────────────────────────────────
    @staticmethod
    def update(db: Session, inst_id: int, payload: InstitutionUpdate) -> Institution:
        inst = SchoolService.get(db, inst_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(inst, field, value)
        db.commit()
        db.refresh(inst)
        return inst

    # ── Delete ───────────────────────────────────────────────────────────────
    @staticmethod
    def delete(db: Session, inst_id: int) -> None:
        inst = SchoolService.get(db, inst_id)
        db.delete(inst)
        db.commit()

    # ── Status transitions ────────────────────────────────────────────────────
    @staticmethod
    def approve(db: Session, inst_id: int) -> Institution:
        inst = SchoolService.get(db, inst_id)
        inst.status    = InstitutionStatus.APPROVED
        inst.is_active = True
        db.commit()
        db.refresh(inst)
        return inst

    @staticmethod
    def reject(db: Session, inst_id: int, reason: Optional[str] = None) -> Institution:
        inst = SchoolService.get(db, inst_id)
        inst.status    = InstitutionStatus.REJECTED
        inst.is_active = False
        if reason:
            inst.admin_notes = reason
        db.commit()
        db.refresh(inst)
        return inst

    @staticmethod
    def suspend(db: Session, inst_id: int) -> Institution:
        inst = SchoolService.get(db, inst_id)
        inst.status    = InstitutionStatus.SUSPENDED
        inst.is_active = False
        db.commit()
        db.refresh(inst)
        return inst

    @staticmethod
    def verify(db: Session, inst_id: int) -> Institution:
        inst = SchoolService.get(db, inst_id)
        inst.status    = InstitutionStatus.ACTIVE
        inst.is_active = True
        db.commit()
        db.refresh(inst)
        return inst

    @staticmethod
    def update_subscription(db: Session, inst_id: int, payload: SubscriptionUpdate) -> Institution:
        inst = SchoolService.get(db, inst_id)
        inst.subscription_plan   = payload.plan
        inst.subscription_expiry = payload.expiry_date
        db.commit()
        db.refresh(inst)
        return inst

    # ── Stats ─────────────────────────────────────────────────────────────────
    @staticmethod
    def get_stats(db: Session) -> InstitutionStats:
        rows = db.query(Institution).all()
        return InstitutionStats(
            total                = len(rows),
            active               = sum(1 for r in rows if r.is_active),
            pending_verification = sum(1 for r in rows if r.status == InstitutionStatus.PENDING_VERIFICATION),
            under_review         = sum(1 for r in rows if r.status == InstitutionStatus.UNDER_REVIEW),
            approved             = sum(1 for r in rows if r.status == InstitutionStatus.APPROVED),
            rejected             = sum(1 for r in rows if r.status == InstitutionStatus.REJECTED),
            suspended            = sum(1 for r in rows if r.status == InstitutionStatus.SUSPENDED),
        )

    # ── Bulk Excel create ─────────────────────────────────────────────────────
    @staticmethod
    def bulk_create_from_excel(db: Session, file_bytes: bytes) -> BulkUploadResult:
        import openpyxl

        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        except Exception:
            raise HTTPException(status_code=400, detail="Could not read the uploaded file. Please use the provided .xlsx template.")

        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)

        # ── Parse header row ───────────────────────────────────────────────
        header_row = next(rows_iter, None)
        if header_row is None:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        # Build normalised template-label → field map
        label_to_field = {_normalize_col(label): field for field, label in EXCEL_HEADERS}

        col_map: List[str] = []
        for raw_h in header_row:
            if not raw_h:
                col_map.append("")
                continue
            norm = _normalize_col(str(raw_h).strip())
            # Priority 1 — exact template label match (normalised)
            if norm in label_to_field:
                col_map.append(label_to_field[norm])
            # Priority 2 — known alias (covers user-format column names)
            elif norm in _HEADER_ALIASES:
                col_map.append(_HEADER_ALIASES[norm])
            # Priority 3 — already the field name (e.g. "legal_entity_type")
            else:
                col_map.append(norm)  # unknown cols land here; ignored at insert time

        created = 0
        skipped = 0
        errors: List[str] = []

        for row_idx, row in enumerate(rows_iter, start=2):
            if not any(v for v in row if v is not None):
                continue  # skip blank rows

            row_data = {col_map[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row) if i < len(col_map)}

            name  = row_data.get("name", "").strip()
            email = row_data.get("official_email", "").strip()

            if not name:
                errors.append(f"Row {row_idx}: 'name' is required — row skipped.")
                skipped += 1
                continue
            if not email:
                errors.append(f"Row {row_idx} ({name}): 'official_email' is required — row skipped.")
                skipped += 1
                continue
            if db.query(Institution).filter(Institution.official_email == email).first():
                errors.append(f"Row {row_idx} ({name}): email '{email}' already registered — row skipped.")
                skipped += 1
                continue

            udise = row_data.get("udise_code") or None
            if udise and db.query(Institution).filter(Institution.udise_code == udise).first():
                errors.append(f"Row {row_idx} ({name}): UDISE code '{udise}' already exists — row skipped.")
                skipped += 1
                continue

            try:
                raw_type  = row_data.get("institution_type", "school").lower().replace(" ", "_")
                raw_board = row_data.get("board_affiliation", "other").lower().replace(" ", "_")
                raw_legal = row_data.get("legal_entity_type", "").lower().replace(" ", "_")
                # purchase_order_required: accept "yes", "true", "1"
                po_raw    = str(row_data.get("purchase_order_required") or "").strip().lower()
                po_bool   = po_raw in ("yes", "true", "1")

                inst = Institution(
                    name                 = name,
                    code                 = _generate_code(name, db),
                    institution_type     = raw_type  if raw_type  in _VALID_TYPES       else "school",
                    board_affiliation    = raw_board if raw_board in _VALID_BOARDS       else "other",
                    registration_number  = row_data.get("registration_number") or "BULK-IMPORT",
                    udise_code           = udise,
                    official_email       = email,
                    official_website     = row_data.get("official_website") or None,
                    affiliation_number   = row_data.get("affiliation_number") or None,
                    year_established     = int(row_data.get("year_established") or 0) or None,
                    primary_contact_name  = row_data.get("primary_contact_name")  or name,
                    primary_contact_mobile= row_data.get("primary_contact_mobile") or "",
                    primary_contact_email = row_data.get("primary_contact_email")  or email,
                    principal_name        = row_data.get("principal_name") or None,
                    principal_mobile      = row_data.get("principal_mobile") or None,
                    address_line1         = row_data.get("address_line1") or None,
                    address_line2         = row_data.get("address_line2") or None,
                    city                  = row_data.get("city") or None,
                    district              = row_data.get("district") or None,
                    state                 = row_data.get("state") or None,
                    pincode               = row_data.get("pincode") or None,
                    country               = row_data.get("country") or "India",
                    total_students        = int(row_data.get("total_students") or 0),
                    total_teachers        = int(row_data.get("total_teachers") or 0),
                    # Legal entity (optional in bulk import)
                    legal_entity_type               = raw_legal if raw_legal in _VALID_LEGAL_TYPES else None,
                    legal_entity_name               = row_data.get("legal_entity_name") or None,
                    pan_number                      = row_data.get("pan_number") or None,
                    gst_number                      = row_data.get("gst_number") or None,
                    authorized_signatory_name       = row_data.get("authorized_signatory_name") or None,
                    authorized_signatory_designation= row_data.get("authorized_signatory_designation") or None,
                    # Billing (optional in bulk import)
                    billing_contact_person  = row_data.get("billing_contact_person") or None,
                    billing_email           = row_data.get("billing_email") or None,
                    billing_mobile          = row_data.get("billing_mobile") or None,
                    billing_address         = row_data.get("billing_address") or None,
                    purchase_order_required = po_bool,
                    status                = InstitutionStatus.PENDING_VERIFICATION,
                    is_active             = False,
                )
                db.add(inst)
                db.flush()   # validate constraints before next row
                created += 1
            except Exception as exc:
                db.rollback()
                errors.append(f"Row {row_idx} ({name}): {exc} — row skipped.")
                skipped += 1

        db.commit()
        return BulkUploadResult(created=created, skipped=skipped, errors=errors[:25])

    # ── Excel template ────────────────────────────────────────────────────────
    @staticmethod
    def generate_excel_template() -> bytes:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Institutions"

        header_fill = PatternFill("solid", fgColor="252064")
        header_font = Font(bold=True, color="FFFFFF", size=10)

        for col_idx, (_, label) in enumerate(EXCEL_HEADERS, start=1):
            cell = ws.cell(row=1, column=col_idx, value=label)
            cell.fill      = header_fill
            cell.font      = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[cell.column_letter].width = max(len(label) + 4, 22)

        ws.row_dimensions[1].height = 20

        # Sample row
        ws.append([
            # Core
            "Example School", "school", "cbse", "GOVT-REG-001",
            "admin@example.edu", "Rajesh Kumar", "9876543210", "rajesh@example.edu",
            # Academic / address
            "AFF-12345", "12345678901", "1998", "https://example.edu",
            "Dr. Priya Sharma", "9876500001",
            "123 Main Street", "Near City Park", "Bangalore", "Bangalore Urban",
            "Karnataka", "560001", "500", "30",
            # Legal entity
            "trust", "Example Education Trust", "AABCE1234F", "29AABCE1234F1Z5",
            "Ramesh Gupta", "Chairman",
            # Billing
            "Suresh Mehta", "billing@example.edu", "9876501234",
            "123 Finance Street, Bangalore - 560001", "no",
        ])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
