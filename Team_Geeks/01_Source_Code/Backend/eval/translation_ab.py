"""WP5: does the model's English translation help routing? Needs a live Sarvam key.

    python -m eval.translation_ab --set routing_dev              # live key required
    python -m eval.translation_ab --set routing_dev --dry-run    # offline mock: checks the plumbing only, numbers mean nothing

For every record it routes twice: with the keyword path only (normalize_to_english) and with the model's normalized_english, and
prints accuracy per language side by side, model calls per complaint, and an ESTIMATED token count (characters / 4; the API
wrapper does not return real usage). It also writes docs/language/translation_check_<LANG>.csv with up to 30 sentences per language
for a native speaker to mark meaning errors by hand (dropped negation, added facts, invented details).

Rules: tuning sets only, never a hidden file; the original text is never replaced; the translation is used for retrieval only.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from app.db.session import SessionLocal, init_db
from app.nlp.retrieval import retrieval_engine
from app.services.classifier import classify_category
from app.services.intake_agent import intake_agent
from app.services.normalizer import normalize_to_english
from app.services.sarvam import sarvam_client

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "language"


def route(text, norm, db):
    ret = retrieval_engine.search(norm, db, top_k=5)
    sim = float(ret["neighbors"][0]["similarity"]) if ret.get("neighbors") else 0.0
    return classify_category(text, db, normalized_english=norm, retrieval_vote=ret.get("top_category_vote"), retrieval_sim=sim)["department_id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="routing_dev")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", type=int, default=30, help="sentences per language written to the hand-check CSV")
    a = ap.parse_args()
    if "hidden" in a.set.lower():
        sys.exit("Refusing: hidden sets must never be sent to the model.")
    if not sarvam_client.is_configured and not a.dry_run:
        sys.exit("No SARVAM_API_KEY configured. Set it in .env and rerun, or use --dry-run to test the plumbing offline.")
    path = Path(a.set) if a.set.endswith(".jsonl") else HERE / f"{a.set}.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]

    calls = {"n": 0, "chars": 0}
    real = sarvam_client.chat_completion

    def counting(messages, *args, **kw):
        calls["n"] += 1
        calls["chars"] += sum(len(m.get("content", "")) for m in messages)
        return real(messages, *args, **kw)
    sarvam_client.chat_completion = counting

    init_db()
    acc = defaultdict(lambda: [0, 0, 0])          # lang -> [n, correct keyword-only, correct with translation]
    samples = defaultdict(list)
    try:
        with SessionLocal() as db:
            for r in rows:
                text, lang = r["text"], r["lang"]
                kw_norm = normalize_to_english(text)
                turn = intake_agent.process_turn([], text, db)
                draft = turn.get("draft")
                if isinstance(draft, dict):
                    tr = (draft.get("normalized_english") or "").strip()
                else:
                    tr = (getattr(draft, "normalized_english", None) or "").strip() if draft is not None else ""
                with_norm = tr or kw_norm
                acc[lang][0] += 1
                acc[lang][1] += route(text, kw_norm, db) in r["accept"]
                acc[lang][2] += route(text, with_norm, db) in r["accept"]
                if len(samples[lang]) < a.sample:
                    samples[lang].append({"id": r["id"], "lang": lang, "original": text, "model_translation": tr,
                                          "meaning_ok (y/n)": "", "error_pattern": ""})
    finally:
        sarvam_client.chat_completion = real

    mode = "DRY RUN (offline mock, not a measurement)" if a.dry_run and not sarvam_client.is_configured else "LIVE"
    print(f"{path.name}  [{mode}]")
    print(f"{'lang':8} {'n':>4} {'keyword only':>13} {'with translation':>17}")
    for lang, (n, k, t) in sorted(acc.items()):
        print(f"{lang:8} {n:>4} {k:>6}/{n:<6} {t:>9}/{n:<7}")
    n_all = max(1, sum(v[0] for v in acc.values()))
    print(f"model calls per complaint: {calls['n'] / n_all:.2f}   estimated tokens in per complaint: {calls['chars'] / 4 / n_all:.0f} (chars/4, estimate)")
    OUT.mkdir(parents=True, exist_ok=True)
    for lang, items in samples.items():
        with open(OUT / f"translation_check_{lang}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(items[0].keys()))
            w.writeheader()
            w.writerows(items)
    print(f"hand-check sheets written to {OUT} (fill meaning_ok and error_pattern by hand)")


if __name__ == "__main__":
    main()
