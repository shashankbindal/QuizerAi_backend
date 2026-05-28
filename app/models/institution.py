import enum

from sqlalchemy import Boolean, Column, DateTime, Enum as SQLEnum, Integer, JSON, String, Text

from app.database.base import Base, TimestampMixin


class InstitutionStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_VERIFICATION = "pending_verification"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"
    SUBSCRIPTION_EXPIRED = "subscription_expired"
    ACTIVE = "active"


class InstitutionType(str, enum.Enum):
    SCHOOL = "school"
    COACHING = "coaching"
    COLLEGE = "college"
    ACADEMY = "academy"


class BoardAffiliation(str, enum.Enum):
    CBSE = "cbse"
    ICSE = "icse"
    STATE_BOARD = "state_board"
    IB = "ib"
    CAMBRIDGE = "cambridge"
    OTHER = "other"


class LegalEntityType(str, enum.Enum):
    TRUST = "trust"
    SOCIETY = "society"
    PVT_LTD = "pvt_ltd"
    NGO = "ngo"
    GOVERNMENT = "government"


class Institution(Base, TimestampMixin):
    __tablename__ = "institutions"

    # ── Identity ────────────────────────────────────────────────────────────
    name                    = Column(String(255), nullable=False, index=True)
    slug                    = Column(String(300),  unique=True, nullable=True, index=True)
    code                    = Column(String(30),  unique=True, nullable=False, index=True)
    logo_s3_key             = Column(String(500), nullable=True)
    institution_type        = Column(SQLEnum(InstitutionType,    name="institutiontype"),    nullable=False)
    board_affiliation       = Column(SQLEnum(BoardAffiliation,   name="boardaffiliation"),   nullable=False)
    affiliation_number      = Column(String(100))
    registration_number     = Column(String(100), nullable=False)
    udise_code              = Column(String(50))
    year_established        = Column(Integer)
    medium_of_instruction   = Column(String(50))
    classes_offered         = Column(String(255))   # comma-separated: "Nursery,1,2,...,12"
    official_website        = Column(String(255))
    official_email          = Column(String(255), unique=True, nullable=False, index=True)

    # ── Legal Entity ─────────────────────────────────────────────────────────
    legal_entity_type               = Column(SQLEnum(LegalEntityType, name="legalentitytype"))
    legal_entity_name               = Column(String(255))
    pan_number                      = Column(String(20))
    gst_number                      = Column(String(20))
    registered_address              = Column(Text)
    authorized_signatory_name       = Column(String(255))
    authorized_signatory_designation = Column(String(100))

    # ── Primary Contact ───────────────────────────────────────────────────────
    primary_contact_name        = Column(String(255), nullable=False)
    primary_contact_designation = Column(String(100))
    primary_contact_mobile      = Column(String(15),  nullable=False)
    primary_contact_whatsapp    = Column(String(15))
    primary_contact_email       = Column(String(255), nullable=False)

    # ── Principal ─────────────────────────────────────────────────────────────
    principal_name   = Column(String(255))
    principal_mobile = Column(String(15))
    principal_email  = Column(String(255))

    # ── Address ───────────────────────────────────────────────────────────────
    address_line1 = Column(String(255))
    address_line2 = Column(String(255))
    landmark      = Column(String(255))
    city          = Column(String(100))
    district      = Column(String(100))
    state         = Column(String(100))
    pincode       = Column(String(10))
    country       = Column(String(100), default="India")

    # ── Billing ───────────────────────────────────────────────────────────────
    billing_contact_person   = Column(String(255))
    billing_email            = Column(String(255))
    billing_mobile           = Column(String(15))
    billing_address          = Column(Text)
    gst_billing_name         = Column(String(255))
    purchase_order_required  = Column(Boolean, default=False)

    # ── Technical / Scale ─────────────────────────────────────────────────────
    total_students      = Column(Integer, default=0)
    total_teachers      = Column(Integer, default=0)
    current_lms         = Column(String(255))
    need_custom_branding = Column(Boolean, default=False)
    preferred_language  = Column(String(50))
    require_training    = Column(Boolean, default=False)

    # ── Status & Admin ────────────────────────────────────────────────────────
    status = Column(
        SQLEnum(InstitutionStatus, name="institutionstatus"),
        default=InstitutionStatus.PENDING_VERIFICATION,
        nullable=False,
        index=True,
    )
    is_active       = Column(Boolean, default=False, nullable=False)
    admin_notes     = Column(Text)

    # ── Subscription ─────────────────────────────────────────────────────────
    subscription_plan   = Column(String(50), nullable=True)
    subscription_expiry = Column(DateTime, nullable=True)

    # ── Feature flags (JSON: {flag_name: bool}) ───────────────────────────────
    feature_flags = Column(JSON, nullable=True, default=dict)
