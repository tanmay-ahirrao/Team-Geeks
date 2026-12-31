"""DATABASE_URL=postgresql://... python -m eval.audit.perf 10000 : EMPTY throwaway database only (run alembic upgrade head first).
Times requests in-process (no network, no proxy) and records each request's slowest SQL statement."""
import os, random, statistics, sys, time
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import event, insert, text
from app.core.config import settings
from app.core.security import create_token
from app.db.models import Grievance, User
from app.db.session import SessionLocal, engine, init_db
from app.main import app

N = int(sys.argv[1])
for name in type(settings).model_fields:
    if name.startswith("RATE_LIMIT") and name.endswith("_PER_MIN"):
        setattr(settings, name, 10**9)
random.seed(1)
init_db(); db = SessionLocal()
assert db.query(Grievance).count() < 1000, "use an empty throwaway database"
W = "water pipe leak road garbage light drain school near temple market पाणी गळती कचरा रस्ता नाली".split()
for start in range(0, N, 2000):
    db.execute(insert(Grievance), [dict(
        reference_no=f"PF-{i}", citizen_id=f"c{i % 3000}", raw_text=" ".join(random.choices(W, k=20)),
        department_id=f"D00{random.randint(1, 6)}", category_id=random.choice(["C002", "C004"]),
        priority=f"L{random.randint(1, 5)}", status=random.choice(["TRIAGED", "ASSIGNED", "IN_PROGRESS", "RESOLVED"]),
        taluka=random.choice(["Kinwat", "Nanded", "Hadgaon", "Loha"]), locality=random.choice(["Vazirabad", "Cidco", "Taroda"]),
        identity_mask=i % 50 == 0, due_date=datetime.utcnow() + timedelta(days=random.randint(-30, 30)),
        created_at=datetime.utcnow() - timedelta(minutes=random.randrange(500000))) for i in range(start, min(N, start + 2000))])
    db.commit()
db.execute(text("ANALYZE")); db.commit()
head = {}
for role, dept in (("ADMIN", None), ("JUNIOR", "D002")):
    u = User(username=f"pf_{role}", full_name=role, password_hash="x", role=role, department_id=dept)
    db.add(u); db.commit()
    head[role] = {"Authorization": f"Bearer {create_token(u, demo=False)}"}

sql = []
event.listen(engine, "before_cursor_execute", lambda c, cur, s, p, ctx, m: setattr(ctx, "t0", time.perf_counter()))
event.listen(engine, "after_cursor_execute", lambda c, cur, s, p, ctx, m: sql.append((time.perf_counter() - ctx.t0, " ".join(s.split()))))
c = TestClient(app, raise_server_exceptions=False)
CASES = [("dept list", "/case-view/cases"), ("dept list, filtered", "/case-view/cases?area=Kinwat&category_id=C002"),
         ("sidebar", "/case-view/departments"), ("search", "/case-view/cases?q=water+leak"), ("search Marathi", "/case-view/cases?q=कचरा"),
         ("search by ref", "/case-view/cases?q=PF-77"), ("sidebar with search", "/case-view/departments?q=water+leak"),
         ("CSV by dept", "/case-view/export.csv"), ("queue", "/grievances"), ("queue search", "/grievances?q=water+leak"),
         ("queue CSV", "/export/grievances.csv"), ("case detail", "/grievances/PF-77"), ("incidents", "/incidents"),
         ("admin stats", "/admin/stats"), ("public stats", "/public/stats"), ("geo analytics", "/analytics/geo"),
         ("hotspots", "/analytics/hotspots"), ("bottlenecks", "/analytics/bottlenecks"), ("audit logs", "/audit-logs")]
slow, started = {}, time.time()
for role in head:
    for label, path in CASES:
        if time.time() - started > 200:
            print("SKIPPED (time budget):", role, label); continue
        if path.endswith("PF-77") and role == "JUNIOR":
            path = "/grievances/PF-" + str(db.query(Grievance.reference_no).filter_by(department_id="D002").first()[0][3:])
        times = []
        for _ in range(3):
            sql.clear(); t = time.perf_counter()
            r = c.get("/api" + path, headers=head[role])
            times.append(time.perf_counter() - t)
            if times[-1] > 8: break
        worst = max(sql, default=(0, ""))
        print(f"{N}\t{role}\t{label}\t{r.status_code}\t{statistics.median(times):.2f}s\tqueries={len(sql)}\tslowestSQL={worst[0]:.3f}s", flush=True)
        slow[worst[1]] = max(worst[0], slow.get(worst[1], 0))
print("-- slowest statements")
for s, t in sorted(slow.items(), key=lambda x: -x[1])[:5]:
    print(f"{t:.3f}s  {s[:60]} ... {s[s.find(' FROM '):][:220]}")
