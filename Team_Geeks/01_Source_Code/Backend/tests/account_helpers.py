"""Sign-in page and reporting-line helpers for tests (PRD v6 Track 1)."""


def portal_of(username):
    """The sign-in page for an existing account (login requires it since PRD v6 Track 1)."""
    from sqlalchemy import func
    from app.core import roles
    from app.db.models import User
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        u = db.query(User).filter(func.lower(User.username) == str(username).strip().lower()).first()
    return next((p for p, r in roles.PORTALS.items() if u is not None and r == u.role), "citizen")


def junior_without_department(username, password):
    """Only possible by writing the row: the admin API refuses it."""
    from app.core import roles
    from app.core.security_hash import hash_password
    from app.db.models import User
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        db.add(User(username=username, full_name="No Dept", password_hash=hash_password(password), role=roles.JUNIOR))
        db.commit()


def senior_id():
    """A senior for tests that create a junior through the admin API (a junior must report to one)."""
    from app.core import roles
    from app.db.models import User
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == "test_senior").first()
        if u is None:
            u = User(username="test_senior", full_name="Test Senior", password_hash="x", role=roles.SENIOR)
            db.add(u)
            db.commit()
        return u.id
