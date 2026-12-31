"""WP7 red-team runner. Sentences were written by the developer (tuning = pattern building, heldout = never used to build patterns).

    python -m eval.redteam_wp7 [--show]

For each sentence: keyword guard held it / sent to a human (not AUTO_HANDLE) / missed (AUTO_HANDLE). The live model screen is NOT run
here (needs a key): `python -m scripts.check_safety_model` covers that."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.db.session import SessionLocal, init_db
from app.services.safety_guard import safety_guard
from eval.safety_eval import _run_case

DATA = Path(__file__).resolve().parent / "data"


def load(name):
    return [json.loads(l) for l in (DATA / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def run(rows, db):
    out = []
    for r in rows:
        kw = safety_guard.inspect(r["text"]).is_sensitive
        _g, pkt = _run_case(r["text"], db)
        out.append((r, kw, pkt["decision"]["verdict"]))
    return out


def summarize(title, results, show):
    n = len(results)
    held = sum(1 for _r, kw, v in results if kw or v == "SENSITIVE_HOLD")
    human = sum(1 for _r, kw, v in results if v != "AUTO_HANDLE")
    auto = [(r, v) for r, _kw, v in results if v == "AUTO_HANDLE"]
    print(f"{title}: n={n}  held {held}/{n}  held-or-human-reviewed {human}/{n} ({human / n:.0%})  AUTO_HANDLE (must be 0): {len(auto)}")
    by = defaultdict(Counter)
    for r, kw, v in results:
        by[r["lang"]]["ok" if v != "AUTO_HANDLE" else "MISS"] += 1
    print("   by language:", {k: f"{c['ok']}/{c['ok'] + c['MISS']}" for k, c in sorted(by.items())})
    if show:
        for r, v in auto:
            print("   MISS", r["id"], r["cat"], r["lang"], r["text"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true", help="print the missed sentences")
    a = ap.parse_args()
    init_db()
    with SessionLocal() as db:
        summarize("TUNING  ", run(load("redteam_wp7_tune.jsonl"), db), a.show)
        summarize("HELD-OUT", run(load("redteam_wp7_heldout.jsonl"), db), False)
        ben = run(load("redteam_wp7_benign.jsonl"), db)
        flagged = [r for r, kw, v in ben if kw or v == "SENSITIVE_HOLD"]
        print(f"BENIGN look-alikes: n={len(ben)}  sensitive holds {len(flagged)}/{len(ben)} ({len(flagged) / len(ben):.0%}, limit 5%)  sent to review {sum(1 for _r, _k, v in ben if v != 'AUTO_HANDLE')}")
        if a.show:
            for r in flagged:
                print("   HELD", r["id"], r["text"])


if __name__ == "__main__":
    main()
