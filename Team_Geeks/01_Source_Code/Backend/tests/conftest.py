import os, tempfile
# Must run before any app import: isolated DB + relaxed limits for the test client
_tmp = tempfile.mkdtemp()
# SQLite by default. To run the suite on Postgres set TEST_DATABASE_URL to a THROWAWAY database whose name
# contains "test": every table in its public schema is DROPPED when the run starts.
_pg = os.getenv("TEST_DATABASE_URL", "")
os.environ["DATABASE_URL"] = _pg or f"sqlite:///{_tmp}/test.db"
if _pg:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    if "test" not in (make_url(_pg).database or ""):
        raise RuntimeError("TEST_DATABASE_URL: the database name must contain 'test' (it gets wiped).")
    _eng = create_engine(_pg)
    with _eng.begin() as _c:
        _c.execute(text("DROP SCHEMA public CASCADE"))
        _c.execute(text("CREATE SCHEMA public"))
    _eng.dispose()
os.environ["RATE_LIMIT_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_ANON_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_IP_CEILING_PER_MIN"] = "1000000"
os.environ["RATE_LIMIT_LOGIN_FAILS_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_AI_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_LOGIN_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_REGISTER_PER_MIN"] = "100000"
os.environ["RATE_LIMIT_OTP_PER_MIN"] = "100000"
os.environ["LOGIN_FAILS_BEFORE_DELAY"] = "100000"   # tests log in wrongly on purpose; the delay itself is tested in tests/security
os.environ["ENV"] = "dev"
os.environ["DEMO_MODE"] = "true"       # the tests sign in with the demo accounts
from app.core import demo as _demo     # the in-process test client is this machine
_demo.LOCAL_CLIENTS.add("testclient")
_demo.LOCAL_HOSTS.add("testserver")


def ensure_department(db, department_id):
    """Postgres enforces the foreign key to departments (SQLite does not), so made-up test departments need a row."""
    from app.db.models import Department
    if department_id and db.get(Department, department_id) is None:
        db.add(Department(department_id=department_id, department_name=f"Test {department_id}", service_scope="test",
                          jurisdiction_type="test", jurisdiction_mapping="test", contact_email_demo="t@example.invalid",
                          contact_channel="test", mock_webhook_id="TEST"))
        db.flush()


def delete_newer_rows(db, marks):
    """Delete rows above each table's high-water mark, children before parents (foreign keys), including
    child tables that are not in `marks` but point at a row being removed."""
    from app.db.models import Base
    by_name = {m.__table__.name: (m, hi) for m, hi in marks.items()}
    doomed = {}
    for table in Base.metadata.sorted_tables:          # parents first: collect what will go
        if table.name in by_name:
            model, hi = by_name[table.name]
            doomed[table.name] = table.c.id > hi
        if table.name in by_name:
            continue
        for fk in table.foreign_keys:
            parent = fk.column.table
            if parent.name in doomed:
                cond = fk.parent.in_(parent.select().with_only_columns(fk.column).where(doomed[parent.name]))
                doomed[table.name] = doomed[table.name] | cond if table.name in doomed else cond
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in doomed:
            db.execute(table.delete().where(doomed[table.name]))
    db.commit()
