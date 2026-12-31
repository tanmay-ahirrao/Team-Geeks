"""Department routing from the complaint text (the same classifier path the submit form uses).

    python -m eval.routing_eval            # dev + test
    python -m eval.routing_eval --show     # also list every miss

routing_dev.jsonl is for looking at mistakes and tuning. routing_test.jsonl is held out: read the numbers, do not tune on it.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from app.db.session import SessionLocal, init_db
from app.nlp.retrieval import retrieval_engine
from app.services.classifier import classify_category
from app.services.normalizer import normalize_to_english

HERE = Path(__file__).resolve().parent


def route(text, db):
    """Department the portal would pick for this text, with the confidence it reports."""
    norm = normalize_to_english(text)
    ret = retrieval_engine.search(norm, db, top_k=5)
    sim = float(ret["neighbors"][0]["similarity"]) if ret.get("neighbors") else 0.0
    cls = classify_category(text, db, normalized_english=norm, retrieval_vote=ret.get("top_category_vote"), retrieval_sim=sim)
    return cls["department_id"], cls["category_id"], cls["confidence"]


def run(path):
    init_db()
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    by_lang = defaultdict(lambda: [0, 0])
    misses, lows = [], [0, 0]   # lows = [low-confidence cases, of which wrong]
    with SessionLocal() as db:
        for r in rows:
            dept, cat, conf = route(r["text"], db)
            ok = dept in r["accept"]
            by_lang[r["lang"]][0] += 1
            by_lang[r["lang"]][1] += int(ok)
            if not ok:
                misses.append({"id": r["id"], "text": r["text"], "expected": r["dept"], "got": dept, "cat": cat, "conf": conf})
            if conf < 0.62:
                lows[0] += 1
                lows[1] += int(not ok)
    n = len(rows)
    correct = n - len(misses)
    return {"n": n, "correct": correct, "acc": round(correct / n, 3),
            "by_lang": {k: f"{v[1]}/{v[0]}" for k, v in sorted(by_lang.items())},
            "low_conf_cases": lows[0], "low_conf_wrong": lows[1], "misses": misses}


if __name__ == "__main__":
    for name in ("routing_dev", "routing_test", "routing_fresh"):
        res = run(HERE / f"{name}.jsonl")
        print(f"{name}: {res['correct']}/{res['n']} = {res['acc']}   {res['by_lang']}   low-confidence {res['low_conf_cases']} (wrong among them {res['low_conf_wrong']})")
        if "--show" in sys.argv:
            for m in res["misses"]:
                print(f"   {m['id']} want {m['expected']} got {m['got']} ({m['cat']}, {m['conf']}) :: {m['text'][:90]}")
