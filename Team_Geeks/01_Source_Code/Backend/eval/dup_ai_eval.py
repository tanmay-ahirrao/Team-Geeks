"""python -m eval.dup_ai_eval  (uses a temporary SQLite file; calls the model only if SARVAM_API_KEY is set)"""
import json, os, tempfile, time
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "eval.db")
from app.core.config import settings
from app.db.models import Grievance, User
from app.db.session import SessionLocal, init_db
from app.services import dup_ai
from app.services.clustering import clustering_engine
from app.services.normalizer import normalize_to_english

pairs = json.loads((Path(__file__).parent / "dup_ai" / "pairs.json").read_text(encoding="utf-8"))
init_db()
db = SessionLocal()
settings.DUP_AI_ENABLED = True
live = dup_ai.model().is_configured
now = {"wrong": [], "missed": []}
sent, final, delays = [], {"wrong": [], "missed": []}, []
for i, (kind, same, ca, la, ta, cb, lb, tb) in enumerate(pairs):
    a, b = [Grievance(reference_no=f"E{i}-{s}", citizen_id=f"e{i}{s}", taluka=f"T{i}", category_id=c, department_id="D002",
                      locality=l, raw_text=t, normalized_text=normalize_to_english(t), status="TRIAGED")
            for s, c, l, t in (("A", ca, la, ta), ("B", cb, lb, tb))]
    db.add_all([a, b]); db.commit()
    name = f"{i} {kind}"
    matched = any(c.id == a.id for c, _ in clustering_engine.ranked_matches(b, db))
    if matched != same:
        now["missed" if same else "wrong"].append(name)
    suggested = matched
    if not matched and dup_ai.borderline(db, User(role="ADMIN", username="eval"), b):
        sent.append(name)
        if live:
            start = time.monotonic()
            r = dup_ai.check(db, User(role="ADMIN", username="eval"), b)
            delays.append(time.monotonic() - start)
            suggested = bool(r["suggestions"])
    if suggested != same:
        final["missed" if same else "wrong"].append(name)
print("current matching:", now)
print(f"sent to AI: {len(sent)} calls: {sent}")
print(f"with AI: {final} delays(s): {[round(d, 1) for d in delays]}" if live else "with AI: NOT MEASURED (no SARVAM_API_KEY)")
