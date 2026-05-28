from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, computed_field

from app.models.institution import (
    BoardAffiliation,
    InstitutionStatus,
    InstitutionType,
    LegalEntityType,
)


# ── Create ──────────────────────────────────────────────────────────────────
class InstitutionCreate(BaseModel):
    # Required
    name:                   str
    institution_type:       InstitutionType
    board_affiliation:      BoardAffiliation
    registration_number:    str
    official_email:         EmailStr
    primary_contact_name:   str
    primary_contact_mobile: str
    primary_contact_email:  EmailStr
    total_students:         int = 0

    # Optional
    affiliation_number:               Optional[str]      = None
    udise_code:                       Optional[str]      = None
    year_established:                 Optional[int]      = None
    medium_of_instruction:            Optional[str]      = None
    classes_offered:                  Optional[str]      = None
    official_website:                 Optional[str]      = None
    legal_entity_type:                Optional[LegalEntityType] = None
    legal_entity_name:                Optional[str]      = None
    pan_number:                       Optional[str]      = None
    gst_number:                       Optional[str]      = None
    registered_address:               Optional[str]      = None
    authorized_signatory_name:        Optional[str]      = None
    authorized_signatory_designation: Optional[str]      = None
    primary_contact_designation:      Optional[str]      = None
    primary_contact_whatsapp:         Optional[str]      = None
    principal_name:                   Optional[str]      = None
    principal_mobile:                 Optional[str]      = None
    principal_email:                  Optional[EmailStr] = None
    address_line1:                    Optional[str]      = None
    address_line2:                    Optional[str]      = None
    landmark:                         Optional[str]      = None
    city:                             Optional[str]      = None
    district:                         Optional[str]      = None
    state:                            Optional[str]      = None
    pincode:                          Optional[str]      = None
    country:                          str                = "India"
    billing_contact_person:           Optional[str]      = None
    billing_email:                    Optional[EmailStr] = None
    billing_mobile:                   Optional[str]      = None
    billing_address:                  Optional[str]      = None
    gst_billing_name:                 Optional[str]      = None
    purchase_order_required:          bool               = False
    total_teachers:                   int                = 0
    current_lms:                      Optional[str]      = None
    need_custom_branding:             bool               = False
    preferred_language:               Optional[str]      = None
    require_training:                 bool               = False


# ── Update ──────────────────────────────────────────────────────────────────
class InstitutionUpdate(BaseModel):
    name:            Optional[str]  = None
    is_active:       Optional[bool] = None
    admin_notes:     Optional[str]  = None
    total_students:  Optional[int]  = None
    total_teachers:  Optional[int]  = None
    principal_name:  Optional[str]  = None
    principal_mobile: Optional[str] = None
    address_line1:   Optional[str]  = None
    city:            Optional[str]  = None
    district:        Optional[str]  = None
    state:           Optional[str]  = None
    pincode:         Optional[str]  = None


# ── Status action ────────────────────────────────────────────────────────────
class StatusUpdate(BaseModel):
    reason: Optional[str] = None


# ── Response ─────────────────────────────────────────────────────────────────
class InstitutionResponse(BaseModel):
    id:                     int
    name:                   str
    slug:                   Optional[str]           = None
    code:                   str
    logo_s3_key:            Optional[str]           = None
    institution_type:       InstitutionType
    board_affiliation:      BoardAffiliation
    affiliation_number:     Optional[str]           = None
    registration_number:    str
    udise_code:             Optional[str]           = None
    official_email:         str
    official_website:       Optional[str]           = None
    year_established:       Optional[int]           = None
    classes_offered:        Optional[str]           = None
    # Legal entity
    legal_entity_type:      Optional[LegalEntityType] = None
    legal_entity_name:      Optional[str]           = None
    pan_number:             Optional[str]           = None
    gst_number:             Optional[str]           = None
    authorized_signatory_name:  Optional[str]       = None
    authorized_signatory_designation: Optional[str] = None
    # Primary contact
    primary_contact_name:   str
    primary_contact_designation: Optional[str]      = None
    primary_contact_mobile: str
    primary_contact_whatsapp: Optional[str]         = None
    primary_contact_email:  str
    principal_name:         Optional[str]           = None
    principal_mobile:       Optional[str]           = None
    principal_email:        Optional[str]           = None
    # Address
    address_line1:          Optional[str]           = None
    city:                   Optional[str]           = None
    district:               Optional[str]           = None
    state:                  Optional[str]           = None
    pincode:                Optional[str]           = None
    country:                Optional[str]           = None
    total_students:             Optional[int]           = None
    total_teachers:             Optional[int]           = None
    # Billing
    billing_contact_person:     Optional[str]           = None
    billing_email:              Optional[str]           = None
    billing_mobile:             Optional[str]           = None
    billing_address:            Optional[str]           = None
    purchase_order_required:    bool                    = False
    status:                     InstitutionStatus
    is_active:                  bool
    admin_notes:                Optional[str]           = None
    created_at:                 datetime

    # ── Frontend-compatibility computed aliases ────────────────────────────
    @computed_field
    @property
    def email(self) -> str:
        return self.official_email

    @computed_field
    @property
    def phone(self) -> str:
        return self.primary_contact_mobile or ""

    @computed_field
    @property
    def address(self) -> str:
        parts = [p for p in [self.city, self.state] if p]
        return ", ".join(parts) if parts else ""

    model_config = {"from_attributes": True}


# ── Subscription update ───────────────────────────────────────────────────────
class SubscriptionUpdate(BaseModel):
    plan: str
    expiry_date: Optional[datetime] = None


# ── Feature flags response ────────────────────────────────────────────────────
class FeatureFlagsResponse(BaseModel):
    institution_id: int
    feature_flags: Dict[str, Any]

    model_config = {"from_attributes": True}


# ── Stats ─────────────────────────────────────────────────────────────────────
class InstitutionStats(BaseModel):
    total:                int
    active:               int
    pending_verification: int
    under_review:         int
    approved:             int
    rejected:             int
    suspended:            int


# ── Bulk upload ───────────────────────────────────────────────────────────────
class BulkUploadResult(BaseModel):
    created: int
    skipped: int
    errors:  List[str]
