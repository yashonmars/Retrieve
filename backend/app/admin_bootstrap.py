"""Provision the two fixed Admin accounts from a trusted local terminal.

Run from backend/: ``python -m app.admin_bootstrap``. Passwords are prompted
locally and are hashed; this command never accepts or stores plain-text secrets.
"""

from getpass import getpass

from sqlalchemy import select

from .auth import hash_password
from .database import engine, initialize_database, session_local
from .models import User
from .services.audit import record_activity


def main() -> None:
    initialize_database(engine)
    with session_local() as db:
        for role, email in (("MAIN_ADMIN", "yashonmars@gmail.com"), ("SECONDARY_ADMIN", "omyadav120910@gmail.com")):
            print(f"Provisioning {role}: {email}")
            name = input("Display name: ").strip()
            password = getpass("Set password (at least 12 characters): ")
            if len(name) < 2 or len(password) < 12:
                raise SystemExit("Name must be at least 2 characters and password at least 12 characters.")
            admin = db.scalar(select(User).where(User.email == email))
            if admin is None:
                admin = User(name=name, email=email, role=role, campus_affiliation=None, is_active=True)
                db.add(admin)
            admin.name = name
            admin.role = role
            admin.password_hash = hash_password(password)
            admin.is_active = True
            admin.email_verified = True
            db.flush()
            record_activity(db, actor_user_id=admin.id, event_type="ADMIN_PROVISIONED", summary=f"{role} account was provisioned.", target_type="user", target_id=admin.id)
        db.commit()
    print("Both fixed Admin accounts are ready. Sign in at /admin-login.")


if __name__ == "__main__":
    main()
