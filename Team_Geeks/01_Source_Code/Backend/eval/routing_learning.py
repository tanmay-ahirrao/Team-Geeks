"""Does the router stop repeating a mistake once officers have corrected it?

    python -m eval.routing_learning

Each type is 8 paraphrases of one complaint the keyword router gets wrong. They arrive one at a time. Whenever the router
is wrong an officer corrects it (officers alternate between two people). We count how many tickets were routed wrongly,
how many were held for review as a known trouble spot, and how many were routed right by a learned lesson.
The paraphrases are written by hand, so this shows the mechanism, not accuracy on real complaints.
"""
import json
from collections import defaultdict
from pathlib import Path

from app.db.models import Category, OfficerCorrection
from app.db.session import SessionLocal, init_db
from app.services import learned_routes
from app.services.classifier import classify_category

HERE = Path(__file__).resolve().parent


def run():
    init_db()
    rows = [json.loads(l) for l in (HERE / "routing_learning.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    types = defaultdict(list)
    for r in rows:
        types[r["type"]].append(r)
    report = {}
    with SessionLocal() as db:
        for t, items in types.items():
            db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.like("SIM-%")).delete(synchronize_session=False)
            db.commit()
            learned_routes.reset_cache()
            wrong_silent = held = learned_right = taught = 0
            for i, it in enumerate(items):
                c = classify_category(it["text"], db, use_learning=True)
                ok = c["category_id"] == it["cat"]
                lrn = c.get("learning") or {}
                if ok and c["routed_by"] == "learned":
                    learned_right += 1
                elif not ok and lrn.get("trouble_spot"):
                    held += 1
                elif not ok:
                    wrong_silent += 1
                if not ok:           # an officer notices and corrects it
                    db.add(OfficerCorrection(reference_no=f"SIM-{t}-{i}", kind="CATEGORY", original_value=c["category_id"],
                                             corrected_value=it["cat"], officer=f"OFFICER:{'ab'[taught % 2]}",
                                             reason="simulation", status="CONFIRMED", text_snapshot=it["text"]))
                    db.commit()
                    learned_routes.reset_cache()
                    taught += 1
            report[t] = {"complaints": len(items), "officer_corrections_needed": taught,
                         "wrong_and_unflagged": wrong_silent, "wrong_but_held_for_review": held, "routed_right_by_learning": learned_right}
        db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.like("SIM-%")).delete(synchronize_session=False)
        db.commit()
        learned_routes.reset_cache()
    return report


if __name__ == "__main__":
    for t, r in run().items():
        print(t, r)
