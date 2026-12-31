import importlib
import csv
from contextlib import contextmanager
from pathlib import Path
import logging
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker, Session
from app.core import roles
from app.core.config import settings
from app.services import urgency
from app.services import tasks  # noqa: F401  (registers the complaint -> task hook)
from app.db.models import AuditLog, Base, Category, Department, HistoryGrievance, User
from app.core.demo import DEMO_PASSWORDS, demo_mode, has_demo_password
from app.core.security_hash import hash_password

logger = logging.getLogger(__name__)

def _normalize_url(url: str) -> str:
    # Render/Heroku style URLs use postgres://
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url

_url = _normalize_url(settings.DATABASE_URL)
_is_sqlite = _url.startswith("sqlite")

if _is_sqlite:
    engine = create_engine(_url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")      # readers don't block the writer
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()
else:
    engine = create_engine(
        _url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_pre_ping=True,   # drop dead connections instead of crashing
        pool_recycle=1800,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def register_agent_models() -> None:
    """Agent tables live in their own modules; importing them puts them on Base.metadata."""
    for name in ("runtime", "case_manager", "duplicate", "reviewer", "assessor", "verifier"):
        importlib.import_module(f"app.agents.{name}.models")


_INIT_LOCK_KEY = 727_411_001   # any fixed number; every process must use the same one


@contextmanager
def _startup_lock():
    """Several api/scheduler processes start together. On Postgres let one at a time create tables and seed."""
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _INIT_LOCK_KEY})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _INIT_LOCK_KEY})


def init_db(db: Session = None):
    """Initializes schema on fresh/test DBs (schema changes are managed exclusively by Alembic)."""
    from app.agents.loader import import_models   # so every agent table is known, also in prestart
    register_agent_models()
    import_models()
    with _startup_lock():
        _init_db(db)


def _init_db(db: Session = None):
    Base.metadata.create_all(bind=engine)
    urgency.migrate_legacy_levels(engine)

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        # 1. Load Departments (D001 - D020)
        if db.query(Department).count() == 0:
            dept_csv = settings.DATA_DIR / "department_directory.csv"
            if dept_csv.exists():
                with open(dept_csv, mode="r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        dept = Department(
                            department_id=row["department_id"].strip(),
                            department_name=row["department_name"].strip(),
                            service_scope=row["service_scope"].strip(),
                            jurisdiction_type=row["jurisdiction_type"].strip(),
                            jurisdiction_mapping=row["jurisdiction_mapping"].strip(),
                            contact_email_demo=row["contact_email_demo"].strip(),
                            contact_channel=row["contact_channel"].strip(),
                            mock_webhook_id=row["mock_webhook_id"].strip(),
                            is_real_contact=row.get("is_real_contact", "False").lower() in ("true", "1", "yes"),
                            notes=row.get("notes", "").strip(),
                        )
                        db.add(dept)
                db.commit()

        # 2. Load Categories (C001 - C030)
        if db.query(Category).count() == 0:
            cat_csv = settings.DATA_DIR / "grievance_category_master.csv"
            if cat_csv.exists():
                with open(cat_csv, mode="r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        cat = Category(
                            category_id=row["category_id"].strip(),
                            category=row["category"].strip(),
                            subcategory=row["subcategory"].strip(),
                            responsible_department_id=row["responsible_department_id"].strip(),
                            responsible_department=row.get("responsible_department", "").strip(),
                            default_assignee=row["default_assignee"].strip(),
                            sla_days=int(row["sla_days"]),
                            sensitive=row["sensitive"].lower() in ("true", "1", "yes"),
                            identity_hiding=row["identity_hiding"].lower() in ("true", "1", "yes"),
                            default_priority=urgency.normalize(row["default_priority"]) or urgency.DEFAULT_LEVEL,
                            auto_resolution_allowed=row["auto_resolution_allowed"].lower() in ("true", "1", "yes"),
                            policy_note=row.get("policy_note", "").strip(),
                        )
                        db.add(cat)
                db.commit()

        # 3. Load 800 History Grievances
        if db.query(HistoryGrievance).count() == 0:
            hist_csv = settings.DATA_DIR / "mock_grievance_history.csv"
            if hist_csv.exists():
                with open(hist_csv, mode="r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        hist = HistoryGrievance(
                            grievance_id=row["grievance_id"].strip(),
                            complaint_text=row["complaint_text"].strip(),
                            category_id=row["category_id"].strip(),
                            category=row["category"].strip(),
                            subcategory=row["subcategory"].strip(),
                            department_id=row["department_id"].strip(),
                            broad_location_taluka=row["broad_location_taluka"].strip(),
                            broad_location_locality=row["broad_location_locality"].strip(),
                            submission_date=row["submission_date"].strip(),
                            resolution_date=row["resolution_date"].strip() or None,
                            status=row["status"].strip(),
                            resolution_text=row["resolution_text"].strip() or None,
                            citizen_feedback=row["citizen_feedback"].strip() or None,
                            priority=urgency.normalize(row["priority"]) or urgency.DEFAULT_LEVEL,
                            sla_days=int(row["sla_days"]),
                            sensitive=row["sensitive"].lower() in ("true", "1", "yes"),
                            identity_hiding=row["identity_hiding"].lower() in ("true", "1", "yes"),
                            resolution_actor=row["resolution_actor"].strip() or None,
                            ai_auto_closed=row["ai_auto_closed"].lower() in ("true", "1", "yes"),
                            data_origin=row.get("data_origin", "SYNTHETIC_DEMO").strip(),
                        )
                        db.add(hist)
                db.commit()
        seed_users(db)
    except IntegrityError:
        # another worker seeded at the same moment - safe to ignore
        db.rollback()
        logger.info("Seed race with another worker; continuing.")
    finally:
        if close_db:
            db.close()


# demo senior -> the departments whose juniors report to them
DEMO_SENIORS = (
    ("senior1", "Senior Officer 1 (Infrastructure)", ("D001", "D002", "D003", "D005", "D008", "D012")),
    ("senior2", "Senior Officer 2 (Health and welfare)", ("D004", "D009", "D010", "D011", "D017", "D018")),
    ("senior3", "Senior Officer 3 (Rural and revenue)", ("D006", "D007", "D013", "D014", "D015")),
    ("senior4", "Senior Officer 4 (Safety and coordination)", ("D016", "D019", "D020")),
)
# departments that already have a demo login; every other one gets "junior-dNNN"
DEMO_OLD_JUNIORS = {"D001": ("officer", "GOV-PWD-001"), "D002": ("GOV-WSD-002",)}


def seed_demo_hierarchy(db: Session) -> None:
    """Local demo only (called by seed_users). Creates what is missing and never a second copy."""
    def account(username, **fields):
        u = db.query(User).filter(User.username == username).first()
        if u is None:
            u = User(username=username, password_hash=hash_password(DEMO_PASSWORDS[1]), **fields)
            db.add(u)
            db.flush()
        return u

    for senior_name, title, departments in DEMO_SENIORS:
        senior = account(senior_name, full_name=title, role=roles.SENIOR)
        if senior.role != roles.SENIOR or not senior.is_active:
            continue                                        # an admin changed it: leave the hierarchy alone
        for dept in departments:
            if db.get(Department, dept) is None:
                continue
            names = DEMO_OLD_JUNIORS.get(dept) or (f"junior-{dept.lower()}",)
            for name in names:
                if name in DEMO_OLD_JUNIORS.get(dept, ()):
                    junior = db.query(User).filter(User.username == name).first()
                else:
                    junior = account(name, full_name=f"Junior Officer ({dept})", role=roles.JUNIOR,
                                     department_id=dept, reports_to=senior.id)
                if junior is not None and junior.role == roles.JUNIOR and junior.reports_to is None:
                    junior.reports_to = senior.id
    db.commit()


def seed_users(db: Session):
    """Create the admin account (and demo accounts in local demo mode). Idempotent."""
    demo = demo_mode()
    own_password = settings.ADMIN_PASSWORD if settings.ADMIN_PASSWORD not in DEMO_PASSWORDS else ""
    admin = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if not admin:
        pw = own_password or ((settings.ADMIN_PASSWORD or DEMO_PASSWORDS[0]) if demo else "")
        if pw:
            db.add(User(username=settings.ADMIN_USERNAME, full_name="System Administrator",
                        password_hash=hash_password(pw), role=roles.ADMIN))
            db.commit()
        else:
            logger.warning("No admin account created: set ADMIN_PASSWORD (not a demo password) and restart.")
    elif not demo and has_demo_password(admin):
        if own_password:        # otherwise an existing deployment would have no way back in
            admin.password_hash = hash_password(own_password)
            admin.is_active = True
            db.add(AuditLog(actor="SYSTEM", tool_action="replace_demo_password", affected_record=admin.username,
                            summary="Admin account had a demo password; replaced with ADMIN_PASSWORD."))
            db.commit()
        else:
            logger.warning("The admin account has a demo password and cannot sign in: set ADMIN_PASSWORD and restart.")
    if settings.SEED_DEMO_USERS and demo:
        demos = [
            ("officer", "Nodal Officer (PWD)", roles.JUNIOR, DEMO_PASSWORDS[1], "D001"),
            ("GOV-PWD-001", "Nodal Officer PWD (D001)", roles.JUNIOR, DEMO_PASSWORDS[1], "D001"),
            ("GOV-WSD-002", "Nodal Officer Water Supply (D002)", roles.JUNIOR, DEMO_PASSWORDS[1], "D002"),
            ("citizen", "Demo Citizen", roles.CITIZEN, DEMO_PASSWORDS[2], None),
        ]
        for uname, name, role, pw, dept in demos:
            if not db.query(User).filter(User.username == uname).first():
                db.add(User(username=uname, full_name=name, role=role,
                            password_hash=hash_password(pw), department_id=dept))
        db.commit()
        seed_demo_hierarchy(db)
    if not demo:
        from app.services.demo_repair import disable_demo_accounts, STARTUP_MAX_USERS
        disable_demo_accounts(db, limit=STARTUP_MAX_USERS)
    from app.services.email_otp import bootstrap_admin_email   # trusted admin email from ADMIN_EMAIL, if set
    bootstrap_admin_email(db)
