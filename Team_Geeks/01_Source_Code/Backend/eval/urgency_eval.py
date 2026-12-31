"""Run the draft urgency test set through real submission and report what happens.

    python -m eval.urgency_eval --mode rules    # keyword and category rules only, no model
    python -m eval.urgency_eval --mode live     # safety model + assessor agent; needs SARVAM_API_KEY

Uses a temporary database. It reads the labels and never writes them. The level measured is what the
complaint itself supports: duplicate, dispute and deadline escalations are left out.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
import uuid
from collections import defaultdict
from pathlib import Path

TEST_SET = Path(__file__).with_name("urgency_test.jsonl")
LANGUAGE = {"en": "English", "hi": "Hindi", "mr": "Marathi"}
NOT_FROM_COMPLAINT = {"duplicate", "sla", "dispute"}
TARGET_SECONDS = 10.0


def configure(mode: str) -> None:
    """Must run before the app is imported."""
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/eval.db"
    os.environ["ENV"] = "dev"
    os.environ["SCHEDULER_ENABLED"] = "false"
    for name in ("MIN", "AI_PER_MIN", "LOGIN_PER_MIN", "REGISTER_PER_MIN"):
        os.environ[f"RATE_LIMIT_{'PER_MIN' if name == 'MIN' else name}"] = "100000"
    live = mode == "live"
    os.environ["AGENTS_ENABLED"] = os.environ["AGENT_ASSESSOR_ENABLED"] = "true" if live else "false"
    os.environ["AGENTS_MODE"] = "live" if live else "fixed"
    if live:
        os.environ["AGENTS_MODEL_RATE_PER_MIN"] = "1000"
    else:
        os.environ["SARVAM_API_KEY"] = ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("rules", "live"), default="rules")
    ap.add_argument("--out", help="write the per-complaint results as JSON")
    args = ap.parse_args()
    configure(args.mode)

    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.db.models import Grievance
    from app.db.session import SessionLocal
    from app.main import app
    from app.services import urgency

    if args.mode == "live" and not settings.SARVAM_API_KEY:
        print("SARVAM_API_KEY is not set: live mode cannot run.")
        return 2
    raw = TEST_SET.read_bytes()
    cases = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    results = []
    with TestClient(app) as client:
        for case in cases:
            user = client.post("/api/auth/register", json={
                "username": f"eval_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "Eval"}).json()
            started = time.perf_counter()
            r = client.post("/api/grievances/submit", headers={"Authorization": f"Bearer {user['access_token']}"},
                            data={"description": case["text"], "taluka": "Nanded", "locality": "Vazirabad",
                                  "language": LANGUAGE[case["language"]], "consent": "true"})
            if r.status_code != 200:
                results.append({**case, "got": None, "error": f"HTTP {r.status_code}", "seconds": None})
                continue
            ref = r.json()["reference_no"]
            if args.mode == "live":
                from app.agents.runtime import worker
                worker.run_once()
            seconds = time.perf_counter() - started
            db = SessionLocal()
            g = db.query(Grievance).filter_by(reference_no=ref).one()
            out = urgency.assessment(g)
            got = urgency.highest(*[e["level"] for e in out["evidence"] if e["source"] not in NOT_FROM_COMPLAINT])
            scored = sum(v != urgency.UNKNOWN for v in out["factor_scores"].values())
            db.close()
            results.append({**case, "got": got, "category": g.category_id, "factors_scored": scored,
                            "seconds": round(seconds, 3)})
    report(results, args.mode, hashlib.sha256(raw).hexdigest(), urgency.rank)
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def report(results, mode, digest, rank) -> None:
    drafts = sum(r["label_status"] == "draft" for r in results)
    print(f"Mode: {mode}. Cases: {len(results)} ({drafts} with DRAFT labels). Label file sha256 {digest[:16]}")
    if mode == "live":
        scored = sum(bool(r.get("factors_scored")) for r in results)
        print(f"Assessor returned factor scores for {scored}/{len(results)} cases; the rest used rules only.")
    groups = defaultdict(list)
    for r in results:
        groups["all"].append(r)
        groups[r["language"]].append(r)
    print(f"\n{'group':6}{'n':>4}{'exact':>12}{'within 1':>12}{'too low':>9}{'too high':>10}{'missed emergencies':>21}")
    for key in ("all", "en", "hi", "mr"):
        rows = groups[key]
        if not rows:
            continue
        done = [r for r in rows if r["got"]]
        diff = [rank(r["got"]) - rank(r["level"]) for r in done]
        exact, near = sum(d == 0 for d in diff), sum(abs(d) <= 1 for d in diff)
        emergencies = [r for r in rows if r["level"] == "L6"]
        missed = sum(r["got"] != "L6" for r in emergencies)
        print(f"{key:6}{len(rows):>4}{f'{exact} ({exact / len(rows):.0%})':>12}{f'{near} ({near / len(rows):.0%})':>12}"
              f"{sum(d < -1 for d in diff):>9}{sum(d > 1 for d in diff):>10}{f'{missed} of {len(emergencies)}':>21}")
    print("('too low' and 'too high' count misses of two levels or more)\n\nMissed emergencies:")
    for r in results:
        if r["level"] == "L6" and r["got"] != "L6":
            print(f"  {r['id']}: got {r['got'] or r.get('error')} (category {r.get('category')}) | {r['text']}")
    times = sorted(r["seconds"] for r in results if r["seconds"] is not None)
    if times:
        under = sum(t < TARGET_SECONDS for t in times)
        print(f"\nTime per complaint: median {times[len(times) // 2]:.2f}s, "
              f"95th percentile {times[int(0.95 * (len(times) - 1))]:.2f}s, max {times[-1]:.2f}s; "
              f"{under}/{len(times)} under {TARGET_SECONDS:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
