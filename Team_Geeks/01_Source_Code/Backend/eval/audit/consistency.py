"""python -m eval.audit.consistency : seeds a throwaway database, then compares lists, totals, sidebar and CSV through the API."""
import csv, io, itertools, os, random, tempfile
from datetime import datetime, timedelta

os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "audit.db"))
from fastapi.testclient import TestClient
from app.core.config import settings
from app.core.security import create_token
from app.db.models import Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app

if os.environ.get("ALL_FLAGS"):
    for _n in type(settings).model_fields:
        if _n.endswith("_ENABLED"):
            setattr(settings, _n, True)
for _n in type(settings).model_fields:
    if _n.startswith("RATE_LIMIT") and _n.endswith("_PER_MIN"):
        setattr(settings, _n, 10**9)
random.seed(7)
init_db(); db = SessionLocal(); c = TestClient(app)
TEXTS = ["Water pipe leak near the school", "पाण्याची पाईप गळती", "कचरा नहीं उठाया गया", "Street light not working", "Road has potholes"]
tag, rows = f"{random.randrange(10**4)}x", []
for i in range(600):
    rows.append(Grievance(
        reference_no=f"AU-{tag}-{i}", citizen_id=f"au{i}", raw_text=f"{random.choice(TEXTS)} AUDITMARK{i}x",
        department_id=random.choice(["D001", "D002", "D003", None]), secondary_department_id=random.choice([None, None, "D002"]),
        category_id=random.choice(["C002", "C004", None]), priority=random.choice(["L1", "L2", "L3", "L4", "L5", None]),
        status=random.choice(["TRIAGED", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CITIZEN_SATISFIED"]),
        taluka=random.choice(["Kinwat", "Nanded", None]), locality=random.choice(["Vazirabad", "Cidco", None]),
        identity_mask=i % 11 == 0, policy_verdict="SENSITIVE_HOLD" if i % 17 == 0 else None,
        due_date=datetime.utcnow() + timedelta(days=random.choice([-3, 3])),
        created_at=datetime.utcnow() - timedelta(days=random.randrange(40))))
db.add_all(rows); db.commit()
users = {}
for name, role, dept in (("adm", "ADMIN", None), ("o1", "JUNIOR", "D001"), ("o2", "JUNIOR", "D002")):
    u = db.query(User).filter_by(username=f"au_{name}_{tag}").first() or User(
        username=f"au_{name}_{tag}", full_name=name, password_hash="x", role=role, department_id=dept)
    db.add(u); db.commit()
    users[name] = {"Authorization": f"Bearer {create_token(u, demo=False)}"}


def get(who, path, params):
    r = c.get("/api" + path, params=params, headers=users[who])
    assert r.status_code == 200, (path, params, r.status_code, r.text[:200])
    return r


def all_items(who, path, params):
    items, off = [], 0
    while True:
        body = get(who, path, {**params, "limit": 200, "offset": off}).json()
        items += body["items"]; off += 200
        if off >= body["total"]:
            return items, body


def csv_refs(who, path, params):
    text = get(who, path, params).text.lstrip("\ufeff")
    return [r["reference_no"] for r in csv.DictReader(io.StringIO(text))], text


problems, checks = [], 0
def expect(ok, what):
    global checks
    checks += 1
    if not ok:
        problems.append(what)

# By Department view
options = {"department_id": [None, "D001", "D002"], "area": [None, "Kinwat"], "category_id": [None, "C002"],
           "include_closed": [None, "true"], "q": [None, "leak", "कचरा", "गळती"],
           "date_from": [None, (datetime.utcnow() - timedelta(days=10)).date().isoformat()]}
for who in users:
    for combo in itertools.product(*options.values()):
        p = {k: v for k, v in zip(options, combo) if v}
        own = {"o1": "D001", "o2": "D002"}.get(who)
        if own and p.get("department_id") not in (None, own):
            r = c.get("/api/case-view/cases", params=p, headers=users[who])
            expect(r.status_code == 403, ("foreign department filter", who, p, r.status_code))
            continue
        items, body = all_items(who, "/case-view/cases", p)
        refs = [i["reference_no"] for i in items]
        expect(len(refs) == len(set(refs)) == body["total"], ("cases total", who, p, len(refs), body["total"]))
        for k in ("urgency", "status", "department"):
            expect(sum(x["count"] for x in body["summary"][k]) == body["total"], ("breakdown", k, who, p))
        got, text = csv_refs(who, "/case-view/export.csv", p)
        expect(got == refs, ("cases csv", who, p, len(got), len(refs)))
        expect(all(not (i["sensitive"] and f"AUDITMARK{i['reference_no'].split('-')[-1]}x" in text) for i in items), ("csv leaks confidential", who, p))
        if p.get("department_id") and not p.get("include_closed"):
            side = {d["department_id"]: d["open"] for d in get(who, "/case-view/departments", p).json()["departments"]}
            if p["department_id"] in side:
                expect(side[p["department_id"]] == body["total"], ("sidebar", who, p, side[p["department_id"]], body["total"]))
# All-cases queue view
options = {"status": [None, "TRIAGED"], "overdue": [None, "true"], "department_id": [None, "D002"],
           "verdict": [None, "SENSITIVE_HOLD"], "q": [None, "leak", "कचरा"]}
for who in users:
    for combo in itertools.product(*options.values()):
        p = {k: v for k, v in zip(options, combo) if v}
        items, body = all_items(who, "/grievances", p)
        refs = [i["reference_no"] for i in items]
        expect(len(refs) == len(set(refs)) == body["total"], ("queue total", who, p, len(refs), body["total"]))
        got, _ = csv_refs(who, "/export/grievances.csv", p)
        expect(sorted(got) == sorted(refs), ("queue csv", who, p, len(got), len(refs)))

# Access: officer o1 (D001) against what is not theirs
mine = lambda g: g.department_id == "D001" or (g.secondary_department_id == "D001" and not (g.identity_mask or g.policy_verdict))
REF_GETS = sorted(p for p, ops in app.openapi()["paths"].items() if "get" in ops and ("{ref_no}" in p or "{ref}" in p))
print("ref GET routes tried:", REF_GETS)
foreign = [g for g in rows if not mine(g)]
sample = random.sample(foreign, 40) + [g for g in foreign if g.identity_mask][:10]
for g in sample:
    mark = f"AUDITMARK{g.id}x"
    mark = g.raw_text.split()[-1]
    for path in REF_GETS:
        r = c.get(path.replace("{ref_no}", g.reference_no).replace("{ref}", g.reference_no), headers=users["o1"])
        expect(r.status_code in (403, 404) and mark not in r.text, ("read foreign", path, r.status_code))
    for method, path, body in (("patch", "/status", {"status": "IN_PROGRESS"}), ("patch", "/assign", {"department_id": "D001"}),
                               ("post", "/flag-wrong-dept", None), ("post", "/correct-category", {"category_id": "C002", "reason": "audit test"}),
                               ("post", "/request-sla-extension", {"extra_days": 2, "reason": "audit test"})):
        r = c.request(method.upper(), f"/api/grievances/{g.reference_no}{path}", json=body, headers=users["o1"])
        expect(r.status_code in (403, 404), ("write foreign", path, r.status_code))
    r = c.get("/api/case-view/cases", params={"q": g.reference_no, "include_closed": "true"}, headers=users["o1"])
    expect(g.reference_no not in [i["reference_no"] for i in r.json()["items"]], ("search finds foreign", g.reference_no))
marks = {g.raw_text.split()[-1] for g in foreign}
for path in ("/grievances?limit=200", "/case-view/cases?limit=200&include_closed=true", "/incidents", "/export/grievances.csv",
             "/case-view/export.csv?include_closed=true", "/dashboard/stats", "/analytics", "/heatmap", "/hotspots", "/audit-logs"):
    r = c.get("/api" + path, headers=users["o1"])
    if r.status_code == 200:
        expect(not any(m in r.text for m in marks), ("foreign text in", path))

print(f"checks: {checks}  failures: {len(problems)}")
kinds = {}
for pr in problems:
    kinds.setdefault(pr[0], []).append(pr[1:])
for k, v in kinds.items():
    print(k, len(v), v[:3])
