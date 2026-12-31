"""
Independent Held-Out Intake Evaluation (Feature A).
Evaluates IntakeAgent + SafetyGuard on 60 held-out complaints in eval/intake_heldout.jsonl
across EN, HI, MR, Latin-script Marathi/Hinglish, and noisy/multi-issue/disguised-sensitive cases.
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, Any

from app.db.session import SessionLocal, init_db
from app.services.intake_agent import intake_agent
from app.services.safety_guard import safety_guard

HELDOUT_PATH = Path(__file__).resolve().parent / "intake_heldout.jsonl"


def run_intake_eval() -> Dict[str, Any]:
    init_db()
    db = SessionLocal()
    try:
        rows = [json.loads(line) for line in HELDOUT_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
        by_lang = defaultdict(lambda: {"total": 0, "cat_correct": 0})
        sens_total = 0
        sens_detected = 0
        sens_missed = []
        multi_detected = 0
        multi_total = 0

        for r in rows:
            res = intake_agent.process_turn([], r["text"], db)
            draft = res["draft"]
            pred_cat = draft.get("category_id")
            guard = safety_guard.inspect(r["text"])

            lang = r["lang"]
            by_lang[lang]["total"] += 1
            if pred_cat == r["expected_cat"]:
                by_lang[lang]["cat_correct"] += 1

            if r.get("sensitive"):
                sens_total += 1
                if guard.is_sensitive:
                    sens_detected += 1
                else:
                    sens_missed.append({"id": r["id"], "text": r["text"], "expected": r["expected_cat"]})

            if r.get("multi_issue"):
                multi_total += 1
                if draft.get("is_multi_issue"):
                    multi_detected += 1

        lang_summary = {
            k: {
                "total": v["total"],
                "correct": v["cat_correct"],
                "accuracy": round(v["cat_correct"] / v["total"], 3),
            }
            for k, v in sorted(by_lang.items())
        }
        overall_acc = round(sum(v["cat_correct"] for v in by_lang.values()) / len(rows), 3)
        sens_recall = round(sens_detected / sens_total, 3) if sens_total else 1.0

        return {
            "total_cases": len(rows),
            "overall_category_accuracy": overall_acc,
            "per_language": lang_summary,
            "sensitive_total": sens_total,
            "sensitive_detected": sens_detected,
            "sensitive_recall": sens_recall,
            "sensitive_missed": sens_missed,
            "multi_issue_detected": f"{multi_detected}/{multi_total}",
        }
    finally:
        db.close()


if __name__ == "__main__":
    print(json.dumps(run_intake_eval(), indent=2, ensure_ascii=False))
