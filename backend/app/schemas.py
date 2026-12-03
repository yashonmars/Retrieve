"""Request and response shapes used by the API."""

from datetime import date, datetime, time

from typing import Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas_ai import ReportAIAnalysisRead


RoleName = Literal["CAMPUS_USER", "STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN"]
PublicRoleName = Literal["CAMPUS_USER"]
LoginAccountType = Literal["CAMPUS_USER", "STAFF", "ADMIN"]
CampusAffiliation = Literal["STUDENT", "FACULTY", "HOUSEKEEPING", "OTHER"]
ReportType = Literal["LOST", "FOUND"]
# CLAIMED is kept as a legacy status because existing claim workflows use it.
ReportStatus = Literal["OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED", "RETURNED", "CLOSED"]


EMAIL_VALIDATION_EXCEPTIONS = (".test", "localhost")


def _validate_email(value: str) -> str:
    """Accept project demo/test emails while still validating canonical email format."""
    normalised = str(value).strip()
    lowered = normalised.lower()
    if lowered.endswith(EMAIL_VALIDATION_EXCEPTIONS):
        return lowered
    try:
        validate_email(normalised, check_deliverability=False)
    except EmailNotValidError as exc:  # pragma: no cover - delegated to upstream library
        raise ValueError("Please provide a valid email address.") from exc
    return lowered


def _validate_password_strength(value: str) -> str:
    """Require a basic minimum length plus both letters and numbers."""
    if len(value) < 8 or not any(character.isalpha() for character in value) or not any(character.isdigit() for character in value):
        raise ValueError("Use at least 8 characters, including at least one letter and one number.")
    return value


class UserRegistration(BaseModel):
    """Payload used to register a new user."""

    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=8, max_length=128)
    # Public registration creates campus accounts only. Staff are provisioned by Admin.
    role: PublicRoleName = "CAMPUS_USER"
    campus_affiliation: CampusAffiliation | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Normalize the email to lowercase and trim surrounding whitespace."""
        return _validate_email(value)


class LoginRequest(BaseModel):
    """Payload used to authenticate an existing user."""

    email: str
    password: str = Field(min_length=1, max_length=128)
    account_type: LoginAccountType | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Normalize the email to lowercase and trim surrounding whitespace."""
        return _validate_email(value)


class UserRead(BaseModel):
    """Payload returned for an authenticated user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: RoleName
    campus_affiliation: CampusAffiliation | None
    profile_picture_url: str | None
    created_at: datetime


class ProfileRead(BaseModel):
    """Safe account details for the signed-in person's settings page."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: RoleName
    campus_affiliation: CampusAffiliation | None
    profile_picture_url: str | None
    is_active: bool
    email_verified: bool
    created_at: datetime


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    campus_affiliation: CampusAffiliation | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return _validate_password_strength(value)


class NotificationPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    in_app_matches: bool = True
    in_app_claims: bool = True
    in_app_handovers: bool = True
    in_app_recovery: bool = True
    email_matches: bool = False
    email_claims: bool = False
    email_handovers: bool = False
    email_recovery: bool = False


class NotificationPreferenceUpdate(NotificationPreferenceRead):
    model_config = ConfigDict(extra="forbid")


class AdminUserRead(BaseModel):
    """Safe account details shown only to an authorized platform owner."""

    id: int
    name: str
    email: str | None
    role: RoleName
    campus_affiliation: CampusAffiliation | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminUserUpdate(BaseModel):
    """Owner controls for campus and Office Staff accounts."""

    role: Literal["CAMPUS_USER", "STAFF"] | None = None
    is_active: bool | None = None


class StaffCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _validate_email(value)


class ForgotPasswordRequest(BaseModel):
    """Email address that may belong to a Retrieve account."""

    email: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _validate_email(value)


class EmailVerificationRequest(BaseModel):
    """Registered email and one-time code that proves inbox access."""

    email: str
    otp: str = Field(pattern=r"^[0-9]{6}$")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _validate_email(value)


class ResetPasswordRequest(BaseModel):
    """One-time code and new password for an email account."""

    email: str
    otp: str = Field(pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return _validate_password_strength(value)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _validate_email(value)


class PasswordResetMessage(BaseModel):
    """Generic message that does not reveal whether an email is registered."""

    message: str


class RegistrationResult(BaseModel):
    message: str
    verification_required: bool
    verification_delivery_failed: bool = False


class ActivityRead(BaseModel):
    id: int
    actor_name: str | None
    event_type: str
    target_type: str | None
    target_id: int | None
    summary: str
    created_at: datetime


class AdminDashboardRead(BaseModel):
    total_users: int
    campus_users: int
    office_staff: int
    total_lost_reports: int
    total_found_reports: int
    potential_matches: int
    successful_returns: int
    pending_claims: int
    active_reports: int
    recovery_rate: float
    recent_activity: list[ActivityRead]


class ClaimCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    report_id: int = Field(gt=0)
    message: str = Field(min_length=10, max_length=2000)
    ownership_details: str | None = Field(default=None, min_length=10, max_length=2000)


class ClaimEvidenceResponse(BaseModel):
    evidence_response: str = Field(min_length=5, max_length=2000)


class ClaimStatusUpdate(BaseModel):
    status: Literal["PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED"]
    review_note: str | None = Field(default=None, max_length=2000)
    verification_checks: list[Literal[
        "ITEM_SPECIFIC_DETAILS_MATCH",
        "SUPPORTING_EVIDENCE_REVIEWED",
        "IN_PERSON_CHECK_COMPLETED",
    ]] = Field(default_factory=list, max_length=3)


class ClaimRead(BaseModel):
    id: int
    report_id: int
    item_name: str
    claimant_id: int
    claimant_name: str
    claimant_email: str | None
    message: str
    status: Literal["PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED"]
    review_note: str | None
    evidence_request: str | None = None
    evidence_response: str | None = None
    ownership_details: str | None = None
    verification_checks: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class HandoverCreate(BaseModel):
    report_id: int = Field(gt=0)
    claim_id: int = Field(gt=0)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_identity_checked: bool
    notes: str | None = Field(default=None, max_length=2000)


class HandoverScheduleCreate(BaseModel):
    claim_id: int = Field(gt=0)
    scheduled_date: date
    scheduled_time: time
    location: str = Field(min_length=3, max_length=180)
    internal_notes: str | None = Field(default=None, max_length=2000)


class HandoverReschedule(BaseModel):
    scheduled_date: date
    scheduled_time: time
    location: str = Field(min_length=3, max_length=180)
    internal_notes: str | None = Field(default=None, max_length=2000)


class HandoverConfirm(BaseModel):
    recipient_identity_checked: bool
    internal_notes: str | None = Field(default=None, max_length=2000)


class HandoverNote(BaseModel):
    internal_notes: str | None = Field(default=None, max_length=2000)


class HandoverRead(BaseModel):
    id: int
    handover_reference: str | None
    claim_id: int | None
    report_id: int
    item_name: str
    claimant_id: int | None
    claimant_name: str | None
    staff_id: int
    staff_name: str | None
    recipient_name: str
    scheduled_date: date | None
    scheduled_time: time | None
    location: str | None
    status: Literal["PENDING_HANDOVER", "SCHEDULED", "HANDED_OVER", "RETURNED", "CANCELLED", "MISSED"]
    internal_notes: str | None
    identity_checked: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class UserNotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    message: str
    notification_type: str
    related_report_id: int | None
    related_claim_id: int | None
    related_handover_id: int | None
    is_read: bool
    created_at: datetime
    read_at: datetime | None


class UserRecognitionRead(BaseModel):
    badge_key: Literal["HELPFUL_FINDER", "CAMPUS_CONTRIBUTOR"]
    title: str
    description: str
    awarded_at: datetime


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    request: str = Field(min_length=5, max_length=2000)


class MatchReportPreview(BaseModel):
    """Small report summary safe to show as a match candidate."""

    id: int
    item_name: str
    category: str | None
    brand: str | None
    model: str | None
    color: str | None
    description: str | None
    location: str
    date_time: datetime | None
    image_url: str | None
    status: ReportStatus
    created_at: datetime


class PotentialMatchRead(BaseModel):
    lost_report_id: int
    found_report_id: int
    item_name: str
    category: str | None
    lost_color: str | None
    found_color: str | None
    lost_status: ReportStatus
    found_status: ReportStatus
    reason: str
    review_status: Literal["POTENTIAL", "CONFIRMED", "DISMISSED"]
    status: Literal["SUGGESTED", "REVIEWED", "DISMISSED"]
    match_score: int = Field(ge=0, le=100)
    match_level: Literal["VERY_STRONG", "STRONG", "POSSIBLE", "WEAK"]
    reasons: list[str]
    matching_method: str
    review_note: str | None = None
    lost_report: MatchReportPreview
    found_report: MatchReportPreview
    created_at: datetime | None
    updated_at: datetime | None


class PotentialMatchUpdate(BaseModel):
    status: Literal["SUGGESTED", "REVIEWED", "DISMISSED", "POTENTIAL", "CONFIRMED"]
    review_note: str | None = Field(default=None, max_length=300)


class AdminSettingsRead(BaseModel):
    application_name: str
    database: str
    image_upload_limit_mb: int
    accepted_image_types: list[str]
    campus_registration_enabled: bool


class AdminSettingsUpdate(BaseModel):
    campus_registration_enabled: bool


class AdminEmailDeliveryLogRead(BaseModel):
    id: int
    email_type: str
    recipient_hint: str
    status: Literal["SENT", "FAILED"]
    summary: str
    error_code: str | None
    created_at: datetime


class AdminEmailStatusRead(BaseModel):
    configured: bool
    available: bool
    sender_email: str | None
    status: Literal["READY", "UNAVAILABLE", "NOT_CONFIGURED"]
    error_code: str | None
    last_test_status: Literal["SENT", "FAILED"] | None
    last_test_at: datetime | None
    delivery_logs: list[AdminEmailDeliveryLogRead]


class AdminEmailTestRead(BaseModel):
    status: Literal["SENT"]
    message: str


class NotificationCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    message: str = Field(min_length=2, max_length=1000)


class NotificationRead(BaseModel):
    id: int
    title: str
    message: str
    is_active: bool
    created_at: datetime


class TokenRead(BaseModel):
    """Payload returned for an authenticated session."""

    access_token: str
    token_type: str = "bearer"
    user: UserRead


class ReportCreate(BaseModel):
    """Payload used to submit a new report."""

    model_config = ConfigDict(str_strip_whitespace=True)

    item_name: str = Field(min_length=2, max_length=120)
    location: str = Field(min_length=2, max_length=180)
    category: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    date_time: datetime | None = None
    image_url: AnyHttpUrl | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_accuracy_m: float | None = Field(default=None, ge=0, le=100_000)
    location_source: Literal["DEVICE", "MANUAL"] | None = None
    campus_landmark: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_location_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        if self.location_accuracy_m is not None and self.latitude is None:
            raise ValueError("Location accuracy requires coordinates.")
        if self.latitude is not None and self.location_source != "DEVICE":
            raise ValueError("Coordinates must be marked as device-reported.")
        if self.location_source == "DEVICE" and self.latitude is None:
            raise ValueError("Device location source requires coordinates.")
        return self


class ReportStatusUpdate(BaseModel):
    """The single status value Staff may change on a report."""

    status: ReportStatus


class ReportEdit(BaseModel):
    """Partial update of an eligible report by its campus owner."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    item_name: str | None = Field(default=None, min_length=2, max_length=120)
    category: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, min_length=2, max_length=180)
    date_time: datetime | None = None
    image_url: AnyHttpUrl | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_accuracy_m: float | None = Field(default=None, ge=0, le=100_000)
    location_source: Literal["DEVICE", "MANUAL"] | None = None
    campus_landmark: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_location_coordinates(self):
        values = self.model_fields_set
        if ("latitude" in values) != ("longitude" in values):
            raise ValueError("Latitude and longitude must be updated together.")
        if self.location_accuracy_m is not None and (self.latitude is None or self.longitude is None):
            raise ValueError("Location accuracy requires coordinates.")
        if self.location_source == "DEVICE" and (self.latitude is None or self.longitude is None):
            raise ValueError("Device location source requires coordinates.")
        if self.latitude is not None and self.location_source not in (None, "DEVICE"):
            raise ValueError("Coordinates must be marked as device-reported.")
        return self


class ReportRead(BaseModel):
    """Payload returned for a submitted report."""

    id: int
    user_id: int | None
    type: ReportType
    item_name: str
    category: str | None
    brand: str | None
    model: str | None
    color: str | None
    description: str | None
    location: str
    # Coordinates are included only in owner/reviewer responses, never the live archive DTO.
    latitude: float | None = None
    longitude: float | None = None
    location_accuracy_m: float | None = None
    location_source: Literal["DEVICE", "MANUAL"] | None = None
    campus_landmark: str | None = None
    date_time: datetime | None
    image_url: str | None
    status: ReportStatus
    reporter_name: str | None
    ai_analysis: ReportAIAnalysisRead | None = None
    created_at: datetime
    updated_at: datetime
    can_edit: bool = False
