"""T11 photo evidence checks. Drawn scenes (scripts/photo_evidence_samples.py), no model."""
from account_helpers import portal_of
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Attachment, Category, Grievance, PhotoEvidence, User
from app.db.session import SessionLocal
from app.main import app
from app.services import photo_evidence as pe
from app.services.image_analyzer import analyze_image, strip_metadata
from scripts import photo_evidence_samples as s

LAT, LON = 19.15, 77.32
_seed = iter(range(40000, 41000))


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def flag_on(monkeypatch):
    monkeypatch.setattr(settings, "PHOTO_EVIDENCE_ENABLED", True)


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal_of(username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(client):
    return _login(client, "admin", "Admin@12345")


def _officer(client, department_id):
    from app.core.security import hash_password
    name = f"pe_{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(User(username=name, full_name="T", password_hash=hash_password("Passw0rd!x"), role="JUNIOR",
                    department_id=department_id, is_active=True))
        db.commit()
    return _login(client, name, "Passw0rd!x")


def _departments():
    with SessionLocal() as db:
        ids = sorted({c.responsible_department_id for c in db.query(Category).all()})
    return ids[0], ids[1]


def _add(db, ref, data, kind):
    a = Attachment(grievance_id=ref, kind=kind, content_type="image/jpeg", data=strip_metadata(data, "image/jpeg"),
                   phash=analyze_image(data)["phash"])
    db.add(a)
    db.commit()
    return a.id


def _case(before=None, department=None, **extra):
    ref = f"GRV-PE-{uuid.uuid4().hex[:8].upper()}"
    values = {"reference_no": ref, "citizen_id": uuid.uuid4().hex, "raw_text": "pothole", "taluka": "Nanded",
              "locality": "X", "department_id": department or _departments()[0], "latitude": LAT, "longitude": LON,
              "status": "IN_PROGRESS"} | extra
    with SessionLocal() as db:
        db.add(Grievance(**values))
        db.commit()
        if before is not None:
            _add(db, ref, before, "CITIZEN")
    return ref


def _pair():
    before, afters = s.genuine_pairs(next(_seed))
    return before, s.jpeg(before), afters


def _send(client, headers, ref, data, lat=LAT, lon=LON, **form):
    if lat is not None:
        form |= {"lat": lat, "lon": lon, "accuracy": 10}
    return client.post(f"/api/grievances/{ref}/resolution-photo", headers=headers, data=form,
                       files={"file": ("a.jpg", data, "image/jpeg")})


def _result(r):
    assert r.status_code == 200, r.text
    item = r.json()["evidence"]["items"][-1]
    return item["verdict"], {f["code"]: f for f in item["findings"]}


def test_genuine_pair_passes(client):
    _, before, afters = _pair()
    ref = _case(before)
    verdict, codes = _result(_send(client, _admin(client), ref, s.jpeg(afters["wider angle"])))
    assert verdict == "MATCHED", codes
    assert {"SAME_SCENE", "NEAR", "TIME_UPLOAD"} <= set(codes)
    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        assert g.status == "IN_PROGRESS" and not g.needs_review           # nothing auto-closes or is flagged


def test_cropped_old_photo_goes_to_review_with_the_reason(client):
    before, raw, _ = _pair()
    _case(raw)                                                              # the old case the photo came from
    ref = _case(_pair()[1])
    verdict, codes = _result(_send(client, _admin(client), ref, s.jpeg(s.crop(before, 0.7), 85)))
    assert verdict == "SUSPICIOUS" and codes["COPY"]["text"] == "Copy or crop of an earlier photo."
    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        assert g.needs_review and "CONFLICT" in g.review_reason and g.status == "IN_PROGRESS"


def test_cropped_copy_of_own_before_photo_is_caught(client):
    before, raw, _ = _pair()
    verdict, codes = _result(_send(client, _admin(client), _case(raw), s.jpeg(s.crop(before, 0.6), 85)))
    assert verdict == "SUSPICIOUS" and codes["COPY"]["match"] == "THIS_CASE"


def _other_match(client, **other):
    before, raw, _ = _pair()
    mine, theirs_dept = _departments()
    old_ref = _case(raw, **({"department": theirs_dept} | other))
    ref = _case(_pair()[1], department=mine)
    officer = _officer(client, mine)
    r = _send(client, officer, ref, raw)
    return r, old_ref, ref, officer


@pytest.mark.parametrize("other", [{}, {"department": None, "identity_mask": True}])
def test_match_in_another_department_or_sensitive_case_is_hidden_from_officers(client, other):
    r, old_ref, ref, officer = _other_match(client, **other)
    verdict, codes = _result(r)
    assert verdict == "SUSPICIOUS" and codes["EXACT_REUSE"]["match"] == "HIDDEN"
    detail = client.get(f"/api/grievances/{ref}", headers=officer)
    for body in (r.text, detail.text):
        assert old_ref not in body
    assert "photo_id" not in codes["EXACT_REUSE"] and "reference_no" not in codes["EXACT_REUSE"]
    seen = client.get(f"/api/grievances/{ref}", headers=_admin(client)).json()["photo_evidence"]["items"][0]
    hit = next(f for f in seen["findings"] if f["code"] == "EXACT_REUSE")
    assert hit["reference_no"] == old_ref and hit["photo_id"]


def test_match_in_own_department_shows_the_case(client):
    mine = _departments()[0]
    r, old_ref, _, _ = _other_match(client, department=mine)
    assert _result(r)[1]["EXACT_REUSE"]["reference_no"] == old_ref


@pytest.mark.parametrize("case,send,code", [
    ({"latitude": None, "longitude": None}, {}, "NO_COMPLAINT_LOCATION"),
    ({"location_source": "GPS_COARSE"}, {"lat": 19.9, "lon": 77.9}, "NO_COMPLAINT_LOCATION"),
    ({}, {"lat": None, "location_denied": "true"}, "LOCATION_DENIED"),
    ({}, {"lat": None}, "NO_PHOTO_LOCATION"),
])
def test_missing_location_is_uncertain_not_suspicious(client, case, send, code):
    _, before, afters = _pair()
    verdict, codes = _result(_send(client, _admin(client), _case(before, **case), s.jpeg(afters["wider angle"]), **send))
    assert verdict == "UNCERTAIN" and code in codes, codes


def test_far_upload_is_suspicious_and_no_coordinates_are_stored(client):
    _, before, afters = _pair()
    ref = _case(before)
    verdict, codes = _result(_send(client, _admin(client), ref, s.jpeg(afters["wider angle"]), lat=19.20, lon=77.32))
    assert verdict == "SUSPICIOUS" and "FAR" in codes
    with SessionLocal() as db:
        row = db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == ref, PhotoEvidence.verdict.isnot(None)).one()
        assert 5000 < row.distance_m < 6000 and row.location_source == "DEVICE"
        assert "19.2" not in row.result_json
    assert not {"latitude", "longitude", "lat", "lon"} & set(PhotoEvidence.__table__.columns.keys())


def test_photo_taken_before_the_complaint_is_suspicious(client):
    _, before, afters = _pair()
    old = datetime.now(timezone.utc).astimezone(pe.CAMERA_TZ) - timedelta(days=30)
    verdict, codes = _result(_send(client, _admin(client), _case(before), s.jpeg(afters["wider angle"], taken=old)))
    assert verdict == "SUSPICIOUS" and "BEFORE_COMPLAINT" in codes


def test_capture_time_is_read_with_its_offset():
    img = s.genuine_pairs(1)[0]
    assert pe.capture_time(s.jpeg(img, taken=datetime(2026, 12, 1, 12, 0, 0))) == datetime(2026, 12, 1, 6, 30)
    assert pe.capture_time(s.jpeg(img)) is None


def test_blurred_photo_asks_for_more_and_is_not_called_cheating(client):
    import cv2
    _, before, afters = _pair()
    r = _send(client, _admin(client), _case(before), s.jpeg(cv2.GaussianBlur(afters["wider angle"], (0, 0), 9)))
    verdict, codes = _result(r)
    assert verdict == "UNCERTAIN" and "UNCLEAR" in codes and r.json()["evidence"]["items"][-1]["ask_for"]


def test_citizen_upload_keeps_the_capture_time_that_stripping_removes(client):
    r = client.post("/api/auth/register", json={"username": f"pe_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x",
                                                "full_name": "T"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    photo = s.jpeg(s.genuine_pairs(next(_seed))[0], 60, taken=datetime(2026, 12, 1, 12, 0, 0))
    r = client.post("/api/grievances/submit", headers=h, files={"photo": ("p.jpg", photo, "image/jpeg")},
                    data={"description": "Pothole near the school gate", "taluka": "Nanded", "locality": "X"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        row = db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == r.json()["reference_no"]).one()
        assert row.captured_at == datetime(2026, 12, 1, 6, 30) and row.verdict is None


def test_worker_upload_is_checked_and_the_worker_learns_nothing(client):
    from app.core.security import hash_password
    from app.db.models import FieldTask
    before, raw, _ = _pair()
    dept = _departments()[0]
    old_ref = _case(raw, department=_departments()[1])
    ref = _case(_pair()[1], department=dept, policy_verdict="AUTO_HANDLE")
    name = f"pw_{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        w = User(username=name, full_name="W", password_hash=hash_password("Passw0rd!x"), role="WORKER",
                 department_id=dept, is_active=True)
        db.add(w)
        db.commit()
        task = FieldTask(reference_no=ref, worker_id=w.id, status="STARTED",
                         due_at=datetime(2027, 1, 30))
        db.add(task)
        db.commit()
        task_id = task.id
    h = _login(client, name, "Passw0rd!x")
    r = client.post(f"/api/field/tasks/{task_id}/done", headers=h, data={"note": "filled it", "lat": LAT, "lon": LON},
                    files={"file": ("a.jpg", s.jpeg(s.crop(before, 0.7), 85), "image/jpeg")})
    assert r.status_code == 200 and r.json() == {"status": "DONE"} and old_ref not in r.text
    with SessionLocal() as db:
        row = db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == ref, PhotoEvidence.verdict.isnot(None)).one()
        assert row.verdict == "SUSPICIOUS"


def test_a_failing_check_keeps_the_upload_and_reports_uncertain(client, monkeypatch):
    _, before, afters = _pair()
    monkeypatch.setattr(pe, "compare", lambda *a: 1 / 0)
    verdict, codes = _result(_send(client, _admin(client), _case(before), s.jpeg(afters["wider angle"])))
    assert verdict == "UNCERTAIN" and set(codes) == {"CHECK_UNAVAILABLE"}


def test_crop_comparison_is_limited(monkeypatch):
    rows = [(i, f"R{i}", "0" * 16 if i == 1 else "f" * 16, "CITIZEN") for i in range(200, 0, -1)]
    picked = pe._candidates(rows, "R7", "0" * 16, {f"R{i}" for i in range(1, 50)}, 40)
    ids = [r[0] for r in picked]
    assert len(ids) == 40 and ids[:2] == [7, 1] and 200 in ids and 49 in ids


def test_flag_off_changes_nothing(client, monkeypatch):
    monkeypatch.setattr(settings, "PHOTO_EVIDENCE_ENABLED", False)
    _, before, afters = _pair()
    ref = _case(before)
    admin = _admin(client)
    r = _send(client, admin, ref, s.jpeg(afters["wider angle"]))
    assert r.status_code == 200 and set(r.json()) == {"id", "kind", "analysis"}
    assert "photo_evidence" not in client.get(f"/api/grievances/{ref}", headers=admin).json()
    with SessionLocal() as db:
        assert db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == ref).count() == 0


def test_erasing_a_case_removes_its_photo_facts(client):
    from app.services.erasure import erase_cases
    _, before, afters = _pair()
    ref = _case(before)
    _result(_send(client, _admin(client), ref, s.jpeg(afters["wider angle"])))
    with SessionLocal() as db:
        erase_cases(db, [ref])
        db.commit()
        assert db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == ref).count() == 0
