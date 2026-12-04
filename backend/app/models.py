"""SQLite models for accounts, reports, ownership claims, and audit data."""

from datetime import date, datetime, time, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def current_time() -> datetime:
    """Return the current UTC timestamp for database records."""
    return datetime.now(timezone.utc)


class User(Base):
    """A registered campus user. Nullable auth fields keep old guest rows readable."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="CAMPUS_USER")
    campus_affiliation: Mapped[str | None] = mapped_column(String(24), nullable=True)
    profile_picture_filename: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auth_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("role IN ('CAMPUS_USER', 'STAFF', 'MAIN_ADMIN', 'SECONDARY_ADMIN')", name="check_user_role"),
        CheckConstraint(
            "(role = 'MAIN_ADMIN' AND email IS NOT NULL AND lower(email) = 'yashonmars@gmail.com') OR "
            "(role = 'SECONDARY_ADMIN' AND email IS NOT NULL AND lower(email) = 'omyadav120910@gmail.com') OR "
            "role IN ('CAMPUS_USER', 'STAFF')",
            name="check_fixed_admin_identity",
        ),
        CheckConstraint(
            "campus_affiliation IS NULL OR campus_affiliation IN ('STUDENT', 'FACULTY', 'HOUSEKEEPING', 'OTHER')",
            name="check_campus_affiliation",
        ),
    )

    reports: Mapped[list["Report"]] = relationship(back_populates="reporter")

    @property
    def profile_picture_url(self) -> str | None:
        """Expose only the protected API path, never the stored file name."""
        return "/api/profile/picture" if self.profile_picture_filename else None


class NotificationPreference(Base):
    """Per-account notification choices; email is off until the user enables it."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    in_app_matches: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    in_app_claims: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    in_app_handovers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    in_app_recovery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_matches: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_claims: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_handovers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_recovery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)


Index("uq_users_main_admin", User.role, unique=True, sqlite_where=User.role == "MAIN_ADMIN", postgresql_where=User.role == "MAIN_ADMIN")
Index("uq_users_secondary_admin", User.role, unique=True, sqlite_where=User.role == "SECONDARY_ADMIN", postgresql_where=User.role == "SECONDARY_ADMIN")


class PasswordResetCode(Base):
    """Short-lived, single-use reset-code digest for one user account."""

    __tablename__ = "password_reset_codes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        CheckConstraint("failed_attempts >= 0 AND failed_attempts <= 5", name="check_password_reset_attempts"),
    )


class EmailVerificationCode(Base):
    """Short-lived, single-use email-verification digest for a new campus account."""

    __tablename__ = "email_verification_codes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        CheckConstraint("failed_attempts >= 0 AND failed_attempts <= 5", name="check_email_verification_attempts"),
    )


class Report(Base):
    """A lost or found item shared by a campus member."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    type: Mapped[str] = mapped_column("report_type", String(10), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    color: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str] = mapped_column(String(180), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_source: Mapped[str | None] = mapped_column(String(10), nullable=True)
    campus_landmark: Mapped[str | None] = mapped_column(String(100), nullable=True)
    date_time: Mapped[datetime | None] = mapped_column("item_date", DateTime(timezone=True), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)

    __table_args__ = (
        CheckConstraint("report_type IN ('LOST', 'FOUND')", name="check_report_type"),
        CheckConstraint(
            "status IN ('OPEN', 'UNDER_REVIEW', 'MATCHED', 'CLAIM_PENDING', 'CLAIMED', 'RETURNED', 'CLOSED')",
            name="check_report_status",
        ),
    )

    reporter: Mapped[User | None] = relationship(back_populates="reports")
    ai_analysis: Mapped["ReportAIAnalysis | None"] = relationship(
        back_populates="report", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )


class ReportAIAnalysis(Base):
    """Latest visual-only AI suggestions for one Found report."""

    __tablename__ = "report_ai_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    item_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    color: Mapped[str | None] = mapped_column(String(80), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    visible_text: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    visual_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    distinctive_features: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    field_confidence: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    overall_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, default="ollama")
    analysis_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)

    __table_args__ = (
        CheckConstraint(
            "analysis_status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')",
            name="check_report_ai_analysis_status",
        ),
    )

    report: Mapped[Report] = relationship(back_populates="ai_analysis")


class OwnershipClaim(Base):
    """A campus member's request to claim a found item."""

    __tablename__ = "ownership_claims"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), nullable=False, index=True)
    claimant_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Private ownership clues are shown only to the claimant and authorized reviewers.
    ownership_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_checks: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)

    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'UNDER_REVIEW', 'APPROVED', 'REJECTED')", name="check_claim_status"),
    )


class MatchReview(Base):
    """An owner's review decision on one suggested Lost/Found report pair."""

    __tablename__ = "match_reviews"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    lost_report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), nullable=False)
    found_report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="POTENTIAL")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_level: Mapped[str] = mapped_column(String(20), nullable=False, default="WEAK")
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    matching_method: Mapped[str] = mapped_column(String(60), nullable=False, default="weighted_structured_text_v1")
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)

    __table_args__ = (
        UniqueConstraint("lost_report_id", "found_report_id", name="uq_match_review_pair"),
        CheckConstraint("status IN ('POTENTIAL', 'CONFIRMED', 'DISMISSED')", name="check_match_review_status"),
    )


class ActivityLog(Base):
    """A small audit trail of account, report, and owner actions."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[int | None] = mapped_column(nullable=True)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, index=True)


class ItemHandover(Base):
    """A scheduled or completed collection of an approved Found item."""

    __tablename__ = "item_handovers"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    handover_reference: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True, index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), nullable=False, index=True)
    claim_id: Mapped[int | None] = mapped_column(ForeignKey("ownership_claims.id"), nullable=True)
    claimant_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    staff_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    identity_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    scheduled_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    location: Mapped[str | None] = mapped_column(String(180), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="HANDED_OVER", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)


class PlatformSetting(Base):
    """Small set of non-secret settings managed by Main Admin."""

    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(240), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, onupdate=current_time)


class PlatformNotification(Base):
    """A notice controlled by Main Admin for display to campus users."""

    __tablename__ = "platform_notifications"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)


class UserNotification(Base):
    """Private in-app notification sent to one account."""

    __tablename__ = "user_notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    related_report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    related_claim_id: Mapped[int | None] = mapped_column(ForeignKey("ownership_claims.id"), nullable=True)
    related_handover_id: Mapped[int | None] = mapped_column(ForeignKey("item_handovers.id"), nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserRecognition(Base):
    """A non-financial badge earned from a verified, completed return."""

    __tablename__ = "user_recognitions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    badge_key: Mapped[str] = mapped_column(String(40), nullable=False)
    source_handover_id: Mapped[int | None] = mapped_column(ForeignKey("item_handovers.id"), nullable=True)
    awarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)

    __table_args__ = (UniqueConstraint("user_id", "badge_key", name="uq_user_recognition_badge"),)
