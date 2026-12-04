"""SQLAlchemy engine, sessions, and shared model base."""

from pathlib import Path
import re
import os

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


BACKEND_ROOT = Path(__file__).resolve().parents[1]
configured_database_path = Path(os.getenv("FINDLY_DATABASE_PATH") or str(BACKEND_ROOT / "findly.db")).expanduser()
DATABASE_PATH = configured_database_path if configured_database_path.is_absolute() else BACKEND_ROOT / configured_database_path
configured_database_url = os.getenv("DATABASE_URL", "").strip()
if configured_database_url:
    # Vercel's Neon integration provides a PostgreSQL URL. Force psycopg 3 so
    # SQLAlchemy uses the driver declared in backend/requirements.txt.
    if configured_database_url.startswith("postgres://"):
        configured_database_url = "postgresql://" + configured_database_url.removeprefix("postgres://")
    if configured_database_url.startswith("postgresql://"):
        configured_database_url = configured_database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    DATABASE_URL = configured_database_url
else:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

is_sqlite = DATABASE_URL.startswith("sqlite:")
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if is_sqlite else {},
    pool_pre_ping=True,
    **({} if is_sqlite else {"pool_size": 2, "max_overflow": 0, "pool_recycle": 300}),
)

session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """SQLite leaves foreign-key checks off by default; enable them per connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


class Base(DeclarativeBase):
    """Base class inherited by all SQLAlchemy models."""


def get_db():
    """Give an API request a database session and close it afterwards."""
    db = session_local()
    try:
        yield db
    finally:
        db.close()


def migrate_user_accounts(database_engine) -> None:
    """Convert old report-only roles to the current account and affiliation fields."""
    inspector = inspect(database_engine)
    if "ownership_claims" in inspector.get_table_names():
        claim_columns = {column["name"] for column in inspector.get_columns("ownership_claims")}
        with database_engine.begin() as connection:
            if "evidence_request" not in claim_columns:
                connection.execute(text("ALTER TABLE ownership_claims ADD COLUMN evidence_request TEXT"))
            if "evidence_response" not in claim_columns:
                connection.execute(text("ALTER TABLE ownership_claims ADD COLUMN evidence_response TEXT"))

    inspector = inspect(database_engine)
    if "users" not in inspector.get_table_names():
        return

    existing_columns = {column["name"] for column in inspector.get_columns("users")}
    with database_engine.begin() as connection:
        # Older guest records may have only had a name and creation time.
        if "email" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(320)"))
        if "password_hash" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)"))
        if "role" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(24) NOT NULL DEFAULT 'CAMPUS_USER'"))
        if "campus_affiliation" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN campus_affiliation VARCHAR(24)"))
        if "profile_picture_filename" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN profile_picture_filename VARCHAR(80)"))
        if "is_active" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
        if "auth_version" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0"))
        if "email_verified" not in existing_columns:
            # Accounts that existed before verification was introduced stay usable.
            connection.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 1"))
        if "last_login_at" not in existing_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN last_login_at DATETIME"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)"))

    with database_engine.connect() as connection:
        user_table_sql = connection.execute(
            text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'")
        ).scalar_one_or_none()

    # SQLite cannot change an existing CHECK constraint in place, so rebuild
    # tables created with the previous role list and retain their user IDs.
    role_constraint = re.search(r"role\s+IN\s*\(([^)]*)\)", user_table_sql or "", re.IGNORECASE)
    allowed_role_values = role_constraint.group(1) if role_constraint else ""
    needs_role_migration = (
        not role_constraint
        or any(f"'{role}'" not in allowed_role_values for role in ("CAMPUS_USER", "STAFF", "MAIN_ADMIN", "SECONDARY_ADMIN"))
        or "check_fixed_admin_identity" not in (user_table_sql or "").lower()
        or "email is not null" not in (user_table_sql or "").lower()
    )
    if needs_role_migration:
        raw_connection = database_engine.raw_connection()
        cursor = raw_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = OFF")
            cursor.execute("BEGIN")
            cursor.execute(
                "CREATE TABLE users_new ("
                "id INTEGER NOT NULL PRIMARY KEY, "
                "name VARCHAR(120) NOT NULL, "
                "email VARCHAR(320), "
                "password_hash VARCHAR(255), "
                "role VARCHAR(24) NOT NULL DEFAULT 'CAMPUS_USER', "
                "campus_affiliation VARCHAR(24), "
                "is_active BOOLEAN NOT NULL DEFAULT 1, "
                "auth_version INTEGER NOT NULL DEFAULT 0, "
                "email_verified BOOLEAN NOT NULL DEFAULT 1, "
                "created_at DATETIME NOT NULL, "
                "last_login_at DATETIME, "
                "CONSTRAINT check_user_role CHECK (role IN ('CAMPUS_USER', 'STAFF', 'MAIN_ADMIN', 'SECONDARY_ADMIN')), "
                "CONSTRAINT check_fixed_admin_identity CHECK ((role = 'MAIN_ADMIN' AND email IS NOT NULL AND lower(email) = 'yashonmars@gmail.com') OR "
                "(role = 'SECONDARY_ADMIN' AND email IS NOT NULL AND lower(email) = 'omyadav120910@gmail.com') OR role IN ('CAMPUS_USER', 'STAFF')), "
                "CONSTRAINT check_campus_affiliation CHECK (campus_affiliation IS NULL OR "
                "campus_affiliation IN ('STUDENT', 'FACULTY', 'HOUSEKEEPING', 'OTHER'))"
                ")"
            )
            cursor.execute(
                "INSERT INTO users_new (id, name, email, password_hash, role, campus_affiliation, is_active, auth_version, email_verified, created_at, last_login_at) "
                "SELECT id, name, email, password_hash, "
                "CASE WHEN lower(email) = 'yashonmars@gmail.com' AND role IN ('ADMIN', 'MAIN_ADMIN') THEN 'MAIN_ADMIN' "
                "WHEN lower(email) = 'omyadav120910@gmail.com' AND role IN ('ADMIN', 'SECONDARY_ADMIN') THEN 'SECONDARY_ADMIN' "
                "WHEN role = 'STAFF' THEN 'STAFF' ELSE 'CAMPUS_USER' END, "
                "CASE WHEN role = 'STAFF' OR lower(email) IN ('yashonmars@gmail.com', 'omyadav120910@gmail.com') THEN NULL "
                "WHEN campus_affiliation IN ('STUDENT', 'FACULTY', 'HOUSEKEEPING', 'OTHER') "
                "THEN campus_affiliation WHEN role = 'STUDENT' THEN 'STUDENT' ELSE 'OTHER' END, "
                "COALESCE(is_active, 1), COALESCE(auth_version, 0), COALESCE(email_verified, 1), COALESCE(created_at, CURRENT_TIMESTAMP), last_login_at FROM users"
            )
            cursor.execute("DROP TABLE users")
            cursor.execute("ALTER TABLE users_new RENAME TO users")
            cursor.execute("CREATE UNIQUE INDEX ix_users_email ON users (email)")
            cursor.execute("CREATE INDEX ix_users_id ON users (id)")
            cursor.execute("CREATE UNIQUE INDEX uq_users_main_admin ON users (role) WHERE role = 'MAIN_ADMIN'")
            cursor.execute("CREATE UNIQUE INDEX uq_users_secondary_admin ON users (role) WHERE role = 'SECONDARY_ADMIN'")
            raw_connection.commit()
        except Exception:
            raw_connection.rollback()
            raise
        finally:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.close()
            raw_connection.close()
    else:
        # Preserve the information in roles from the first migration, while
        # keeping older Loster/Finder accounts' unknown affiliation unspecified.
        with database_engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE users SET campus_affiliation = CASE "
                    "WHEN role IN ('STAFF', 'MAIN_ADMIN', 'SECONDARY_ADMIN', 'ADMIN') THEN NULL "
                    "WHEN role = 'STUDENT' THEN 'STUDENT' "
                    "WHEN role IN ('LOSTER', 'FINDER') THEN 'OTHER' "
                    "ELSE COALESCE(campus_affiliation, 'OTHER') END"
                )
            )
            connection.execute(
                text("UPDATE users SET role = CASE WHEN role = 'STAFF' THEN 'STAFF' WHEN lower(email) = 'yashonmars@gmail.com' THEN 'MAIN_ADMIN' WHEN lower(email) = 'omyadav120910@gmail.com' THEN 'SECONDARY_ADMIN' ELSE 'CAMPUS_USER' END")
            )


def migrate_report_status(database_engine) -> None:
    """Allow the current claim-pending status without losing existing reports."""
    inspector = inspect(database_engine)
    if "reports" not in inspector.get_table_names():
        return

    with database_engine.connect() as connection:
        table_sql = connection.execute(
            text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'reports'")
        ).scalar_one_or_none()
    if table_sql and "claim_pending" in table_sql.lower():
        return

    raw_connection = database_engine.raw_connection()
    cursor = raw_connection.cursor()
    try:
        # Child tables keep referencing the name `reports`; disabling foreign
        # keys for this transaction lets us replace the table under that name.
        cursor.execute("PRAGMA foreign_keys = OFF")
        cursor.execute("BEGIN")
        cursor.execute(
            "CREATE TABLE reports_new ("
            "id INTEGER NOT NULL PRIMARY KEY, "
            "report_type VARCHAR(10) NOT NULL, "
            "item_name VARCHAR(120) NOT NULL, "
            "category VARCHAR(80), "
            "brand VARCHAR(120), "
            "model VARCHAR(120), "
            "color VARCHAR(80), "
            "description TEXT, "
            "location VARCHAR(180) NOT NULL, "
            "latitude FLOAT, longitude FLOAT, location_accuracy_m FLOAT, "
            "location_source VARCHAR(10), campus_landmark VARCHAR(100), "
            "item_date DATETIME, "
            "image_url VARCHAR(2048), "
            "status VARCHAR(30) NOT NULL, "
            "user_id INTEGER, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "CONSTRAINT check_report_type CHECK (report_type IN ('LOST', 'FOUND')), "
            "CONSTRAINT check_report_status CHECK (status IN ('OPEN', 'UNDER_REVIEW', 'MATCHED', 'CLAIM_PENDING', 'CLAIMED', 'RETURNED', 'CLOSED')), "
            "FOREIGN KEY(user_id) REFERENCES users (id)"
            ")"
        )
        cursor.execute(
            "INSERT INTO reports_new (id, report_type, item_name, category, brand, model, color, description, location, latitude, longitude, location_accuracy_m, location_source, campus_landmark, item_date, image_url, status, user_id, created_at, updated_at) "
            "SELECT id, report_type, item_name, category, brand, model, color, description, location, latitude, longitude, location_accuracy_m, location_source, campus_landmark, item_date, image_url, status, user_id, created_at, updated_at FROM reports"
        )
        cursor.execute("DROP TABLE reports")
        cursor.execute("ALTER TABLE reports_new RENAME TO reports")
        raw_connection.commit()
    except Exception:
        raw_connection.rollback()
        raise
    finally:
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()
        raw_connection.close()

    # Recreate the model's report indexes, which SQLite drops with the old table.
    from .models import Report

    for report_index in Report.__table__.indexes:
        report_index.create(bind=database_engine, checkfirst=True)


def migrate_match_reviews(database_engine) -> None:
    """Add match explanations and staff notes while preserving saved review pairs."""
    inspector = inspect(database_engine)
    if "match_reviews" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("match_reviews")}
    with database_engine.begin() as connection:
        if "match_score" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN match_score INTEGER NOT NULL DEFAULT 0"))
        if "match_level" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN match_level VARCHAR(20) NOT NULL DEFAULT 'WEAK'"))
        if "reasons" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN reasons JSON NOT NULL DEFAULT '[]'"))
        if "matching_method" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN matching_method VARCHAR(60) NOT NULL DEFAULT 'weighted_structured_text_v1'"))
        if "created_at" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN created_at DATETIME"))
        if "review_note" not in columns:
            connection.execute(text("ALTER TABLE match_reviews ADD COLUMN review_note TEXT"))
        connection.execute(text("UPDATE match_reviews SET created_at = COALESCE(created_at, updated_at, CURRENT_TIMESTAMP)"))


def migrate_user_notifications(database_engine) -> None:
    """Add the hidden delivery marker used when a user disables an in-app category."""
    inspector = inspect(database_engine)
    if "user_notifications" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("user_notifications")}
    if "is_hidden" not in columns:
        with database_engine.begin() as connection:
            connection.execute(text("ALTER TABLE user_notifications ADD COLUMN is_hidden BOOLEAN NOT NULL DEFAULT 0"))


def migrate_ownership_verification(database_engine) -> None:
    """Add private claim clues, reviewer checks, and handover identity attestation."""
    inspector = inspect(database_engine)
    table_names = set(inspector.get_table_names())
    if "ownership_claims" in table_names:
        columns = {column["name"] for column in inspector.get_columns("ownership_claims")}
        with database_engine.begin() as connection:
            if "ownership_details" not in columns:
                connection.execute(text("ALTER TABLE ownership_claims ADD COLUMN ownership_details TEXT"))
            if "verification_checks" not in columns:
                connection.execute(text("ALTER TABLE ownership_claims ADD COLUMN verification_checks JSON NOT NULL DEFAULT '[]'"))
    if "item_handovers" in table_names:
        columns = {column["name"] for column in inspector.get_columns("item_handovers")}
        if "identity_checked" not in columns:
            with database_engine.begin() as connection:
                connection.execute(text("ALTER TABLE item_handovers ADD COLUMN identity_checked BOOLEAN NOT NULL DEFAULT 0"))


def migrate_handover_schedule(database_engine) -> None:
    """Add scheduled-collection columns to handover rows that predate them."""
    inspector = inspect(database_engine)
    if "item_handovers" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("item_handovers")}
    additions = {
        "handover_reference": "VARCHAR(40)",
        "claimant_id": "INTEGER REFERENCES users(id)",
        "scheduled_date": "DATE",
        "scheduled_time": "TIME",
        "location": "VARCHAR(180)",
        "status": "VARCHAR(24) NOT NULL DEFAULT 'HANDED_OVER'",
        "completed_at": "DATETIME",
        "updated_at": "DATETIME",
    }
    with database_engine.begin() as connection:
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE item_handovers ADD COLUMN {name} {definition}"))
        connection.execute(text("UPDATE item_handovers SET handover_reference = 'FINDLY-' || id WHERE handover_reference IS NULL"))
        connection.execute(text("UPDATE item_handovers SET claimant_id = (SELECT claimant_id FROM ownership_claims WHERE ownership_claims.id = item_handovers.claim_id) WHERE claimant_id IS NULL AND claim_id IS NOT NULL"))
        connection.execute(text("UPDATE item_handovers SET status = 'HANDED_OVER' WHERE status IS NULL OR status = ''"))
        connection.execute(text("UPDATE item_handovers SET completed_at = COALESCE(completed_at, created_at) WHERE status = 'HANDED_OVER'"))
        connection.execute(text("UPDATE item_handovers SET updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)"))


def initialize_database(database_engine=engine) -> None:
    """Create tables and migrate earlier user/report columns without deleting rows."""
    if database_engine.dialect.name != "sqlite":
        # The connected Neon database is initialized from the current SQLAlchemy
        # models. The legacy migration helpers below use SQLite-only SQL and
        # remain available for existing local databases.
        with database_engine.begin() as connection:
            # Cold Vercel instances can start together. Serialize initial table
            # creation so they do not race on the same new Neon database.
            connection.execute(text("SELECT pg_advisory_xact_lock(738291450217)"))
            Base.metadata.create_all(bind=connection)
        return

    if not event.contains(database_engine, "connect", _enable_sqlite_foreign_keys):
        event.listen(database_engine, "connect", _enable_sqlite_foreign_keys)
    inspector = inspect(database_engine)
    if "users" in inspector.get_table_names():
        migrate_user_accounts(database_engine)

    inspector = inspect(database_engine)
    if "reports" in inspector.get_table_names():
        report_columns = {column["name"] for column in inspector.get_columns("reports")}
        with database_engine.begin() as connection:
            if "brand" not in report_columns:
                connection.execute(text("ALTER TABLE reports ADD COLUMN brand VARCHAR(120)"))
            if "model" not in report_columns:
                connection.execute(text("ALTER TABLE reports ADD COLUMN model VARCHAR(120)"))
            if "image_url" not in report_columns:
                connection.execute(text("ALTER TABLE reports ADD COLUMN image_url VARCHAR(2048)"))
            if "updated_at" not in report_columns:
                connection.execute(text("ALTER TABLE reports ADD COLUMN updated_at DATETIME"))
            for name, definition in {
                "latitude": "FLOAT", "longitude": "FLOAT", "location_accuracy_m": "FLOAT",
                "location_source": "VARCHAR(10)", "campus_landmark": "VARCHAR(100)",
            }.items():
                if name not in report_columns:
                    connection.execute(text(f"ALTER TABLE reports ADD COLUMN {name} {definition}"))

            # Convert the earlier lowercase values to the current API values.
            connection.execute(text("UPDATE reports SET report_type = UPPER(report_type)"))
            connection.execute(
                text(
                    "UPDATE reports SET status = CASE UPPER(status) "
                    "WHEN 'OPEN' THEN 'OPEN' WHEN 'UNDER_REVIEW' THEN 'UNDER_REVIEW' "
                    "WHEN 'MATCHED' THEN 'MATCHED' WHEN 'CLAIM_PENDING' THEN 'CLAIM_PENDING' "
                    "WHEN 'CLAIMED' THEN 'CLAIMED' "
                    "WHEN 'RETURNED' THEN 'RETURNED' WHEN 'CLOSED' THEN 'CLOSED' ELSE 'OPEN' END"
                )
            )
            connection.execute(
                text("UPDATE reports SET updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)")
            )
        migrate_report_status(database_engine)

    migrate_match_reviews(database_engine)
    migrate_ownership_verification(database_engine)
    migrate_handover_schedule(database_engine)
    migrate_user_notifications(database_engine)

    # create_all creates new tables and indexes. It intentionally does not erase data.
    Base.metadata.create_all(bind=database_engine)
