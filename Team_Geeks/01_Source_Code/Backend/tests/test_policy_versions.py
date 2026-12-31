"""Track T5: versioned policy snapshots. Each test uses its own database, so the shared test DB is not changed."""
from account_helpers import portal_of
import csv
import io
import shutil
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS
from app.db.models import AuditLog, Base, Category, Department, PolicyVersion
from app.db.session import get_db, init_db
from app.main import app
from app.services import category_flags, policy_store
from app.services.policy_store import PolicyError, import_snapshot

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "tests" / "data" / "policy"
BAD = {"duplicate_id": (52, "duplicate key C001"), "unknown_department": (9, "unknown department D999"),
       "unknown_field": (8, "unknown field floor_number"), "unsafe_closure": (18, "cannot allow auto-resolution")}


def files(version):
    return {n: (PACK / version / f"{n}.csv").read_bytes() for n in policy_store.FILES}


def bad_v3(name):
    out = files("V3")
    out["grievance_category_master"] = (PACK / "invalid_V3" / f"{name}.csv").read_bytes()
    return out


def seed_v1(db):
    """The starting policy, loaded from the data/ CSVs the same way the app does it."""
    for model, name in ((Department, "department_directory"), (Category, "grievance_category_master")):
        with open(settings.DATA_DIR / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                values = {c: policy_store._value(c, v.strip()) for c, v in row.items() if c in model.__table__.c}
                db.add(model(**values))
        db.commit()


@pytest.fixture()
def Session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/policy.db", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    maker = sessionmaker(bind=engine, autoflush=False)
    with maker() as db:
        seed_v1(db)
    yield maker
    engine.dispose()


@pytest.fixture()
def db(Session):
    with Session() as session:
        yield session


def state(db):
    db.expire_all()
    cats = [(c.category_id, c.responsible_department_id, c.sla_days, c.sensitive, c.identity_hiding,
             c.auto_resolution_allowed) for c in db.query(Category).order_by(Category.category_id)]
    deps = [d.department_id for d in db.query(Department).order_by(Department.department_id)]
    active = policy_store.active_version(db)
    return cats, deps, active and active.label


def test_v2_v3_v4_activate_in_order(db):
    for version, n_cats, n_rules, n_fields in (("V2", 40, 160, 4), ("V3", 50, 200, 6), ("V4", 60, 240, 8)):
        result = import_snapshot(db, files(version), version, "admin")
        assert result["status"] == "activated"
        snap = policy_store.active_snapshot(db)
        assert (db.query(Category).count(), db.query(Department).count()) == (n_cats, 28)
        assert (len(snap["local_rules"]), len(snap["fields"])) == (n_rules, n_fields)
    log = policy_store.version_log(db)
    assert [(v["version"], v["active"]) for v in log] == [("V1", False), ("V2", False), ("V3", False), ("V4", True)]
    assert db.query(AuditLog).filter(AuditLog.tool_action == "activate_policy").count() == 3
    assert "C049" in category_flags.sensitive_category_ids(db)


@pytest.mark.parametrize("name", sorted(BAD))
def test_invalid_v3_is_rejected_and_v2_stays(db, name):
    import_snapshot(db, files("V2"), "V2", "admin")
    before = state(db)
    with pytest.raises(PolicyError) as exc:
        import_snapshot(db, bad_v3(name), "V3", "admin")
    row, cause = BAD[name]
    assert [(e["file"], e["row"]) for e in exc.value.errors] == [("grievance_category_master.csv", row)]
    assert cause in exc.value.errors[0]["cause"]
    assert state(db) == before and before[2] == "V2"
    assert db.query(AuditLog).filter(AuditLog.tool_action == "reject_policy").count() == 1
    assert import_snapshot(db, files("V3"), "V3", "admin")["status"] == "activated"


def test_same_content_again_does_nothing(db):
    import_snapshot(db, files("V2"), "V2", "admin")
    before = state(db), db.query(PolicyVersion).count(), db.query(AuditLog).count()
    again = files("V2")
    # same rows without the BOM, with LF endings and in reverse order
    lines = again["local_rules"].decode("utf-8-sig").splitlines()
    again["local_rules"] = "\n".join([lines[0]] + lines[:0:-1]).encode()
    for label in ("V2", "V2-copy"):
        assert import_snapshot(db, again, label, "admin") == {"status": "unchanged", "version": "V2"}
    assert (state(db), db.query(PolicyVersion).count(), db.query(AuditLog).count()) == before


def test_same_label_with_other_content_is_rejected(db):
    import_snapshot(db, files("V2"), "V2", "admin")
    with pytest.raises(PolicyError, match="1 policy error"):
        import_snapshot(db, files("V3"), "V2", "admin")
    assert state(db)[2] == "V2"


def test_older_snapshot_that_drops_categories_is_rejected(db):
    import_snapshot(db, files("V3"), "V3", "admin")
    before = state(db)
    with pytest.raises(PolicyError) as exc:
        import_snapshot(db, files("V2"), "V2", "admin")
    assert len(exc.value.errors) == 10 and "missing here" in exc.value.errors[0]["cause"]
    assert state(db) == before


def test_dry_run_changes_nothing(db):
    before = state(db)
    assert import_snapshot(db, files("V2"), "V2", "admin", dry_run=True)["status"] == "valid"
    assert state(db) == before
    assert db.query(PolicyVersion).count() == db.query(AuditLog).count() == 0


def test_failure_while_writing_applies_nothing(db, monkeypatch):
    before = state(db)

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(policy_store, "_audit", boom)        # fails after departments and categories are flushed
    with pytest.raises(RuntimeError):
        import_snapshot(db, files("V2"), "V2", "admin")
    assert state(db) == before and db.query(PolicyVersion).count() == 0


def edit(data: bytes, row: int, column: str, value: str) -> bytes:
    table = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    table[row - 1][table[0].index(column)] = value
    out = io.StringIO(newline="")
    csv.writer(out).writerows(table)
    return out.getvalue().encode("utf-8-sig")


@pytest.mark.parametrize("name,column,value", [
    ("grievance_category_master", "sla_days", "0"),
    ("grievance_category_master", "sla_days", "-3"),
    ("grievance_category_master", "sensitive", "yes"),
    ("grievance_category_master", "default_priority", "soon"),
    ("local_rules", "sla_days", "2.5"),
    ("local_rules", "category_id", "C999"),
    ("local_rules", "department_id", "D999"),
    ("fields", "type", "date"),
    ("fields", "constraint", "not allowed on text"),
    ("department_directory", "department_id", ""),
])
def test_invalid_values_name_the_file_and_row(db, name, column, value):
    broken = files("V2")
    broken[name] = edit(broken[name], 2, column, value)
    before = state(db)
    with pytest.raises(PolicyError) as exc:
        import_snapshot(db, broken, "V2", "admin")
    assert any(e["file"] == f"{name}.csv" and e["row"] == 2 for e in exc.value.errors), exc.value.errors
    assert state(db) == before


def test_missing_file_and_cell_text_is_not_echoed(db):
    partial = files("V2")
    del partial["fields"]
    with pytest.raises(PolicyError) as exc:
        import_snapshot(db, partial, "V2", "admin")
    assert exc.value.errors == [{"file": "fields.csv", "row": None, "cause": "file is missing"}]
    private = files("V2")
    private["local_rules"] = edit(private["local_rules"], 2, "category_id", "Ramesh 9876543210 lives here")
    with pytest.raises(PolicyError) as exc:
        import_snapshot(db, private, "V2", "admin")
    seen = str(exc.value.errors) + " ".join(a.summary or "" for a in db.query(AuditLog))
    assert "Ramesh" not in seen and "9876543210" not in seen


@pytest.fixture()
def client(Session, monkeypatch):
    from app.db.session import seed_users
    with Session() as db:
        seed_users(db)

    def override():
        with Session() as db:
            yield db
    init_db()
    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def login(client, user, password):
    res = client.post("/api/auth/login", json={"username": user, "password": password, "portal": portal_of(user)})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def upload(payload):
    return {name: (f"{name}.csv", data, "text/csv") for name, data in payload.items()}


def test_api_is_admin_only_and_off_by_default(client, monkeypatch):
    admin = login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD or DEMO_PASSWORDS[0])
    officer = login(client, "officer", DEMO_PASSWORDS[1])
    post = lambda h, f, **d: client.post("/api/admin/policy/import", headers=h, data={"version": "V2", **d}, files=upload(f))
    assert post({}, files("V2")).status_code == 401
    assert post(officer, files("V2")).status_code == 403
    assert post(admin, files("V2"), dry_run="true").json()["status"] == "valid"
    assert post(admin, files("V2")).json()["status"] == "activated"
    rejected = client.post("/api/admin/policy/import", headers=admin, data={"version": "V3"},
                           files=upload(bad_v3("unsafe_closure")))
    assert rejected.status_code == 422 and rejected.json()["errors"][0]["row"] == 18
    versions = client.get("/api/admin/policy/versions", headers=admin).json()["versions"]
    assert [v["version"] for v in versions] == ["V1", "V2"]
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", False)
    assert post(admin, files("V3")).status_code == 404
    assert client.get("/api/admin/policy/versions", headers=admin).status_code == 404
    assert type(settings).model_fields["POLICY_VERSIONS_ENABLED"].default is False


def test_script_reads_only_the_four_files(Session, monkeypatch, tmp_path, capsys):
    import scripts.import_policy as cli
    folder = tmp_path / "V2"
    shutil.copytree(PACK / "V2", folder)
    (folder / "policy_cases.csv").write_bytes(b"\xff not a policy file")
    monkeypatch.setattr(cli, "SessionLocal", Session)
    assert cli.main([str(folder)]) == 2                       # flag off
    monkeypatch.setattr(settings, "POLICY_VERSIONS_ENABLED", True)
    assert cli.main([str(folder)]) == 0
    assert '"activated"' in capsys.readouterr().out


def test_migration_upgrades_and_downgrades(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/mig.db"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    has_table = lambda: inspect(create_engine(url)).has_table("policy_versions")
    command.upgrade(cfg, "head")
    assert has_table()
    command.downgrade(cfg, "d91b4e7c2a35")
    assert not has_table()
    command.upgrade(cfg, "head")
    assert has_table()
