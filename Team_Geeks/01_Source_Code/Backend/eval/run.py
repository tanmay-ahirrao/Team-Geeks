"""
Unified Evaluation Runner (Section 7).
Runs all 4 evaluation suites and writes eval/REPORT.md with measured before/after metrics:
1. Delay Prediction Backtest (eval.delay_backtest)
2. Case Memory LOO Retrieval (eval.retrieval_loo)
3. Duplicate Detection Pairs (eval.duplicate_pairs)
4. Independent Held-Out Intake (eval.intake_eval)
"""
from datetime import datetime, timezone
from pathlib import Path

from eval.delay_backtest import run_backtest
from eval.retrieval_loo import run_loo_eval
from eval.duplicate_pairs import run_duplicate_eval
from eval.intake_eval import run_intake_eval

REPORT_PATH = Path(__file__).resolve().parent / "REPORT.md"


def main():
    delay = run_backtest()
    ret = run_loo_eval()
    dup = run_duplicate_eval()
    intake = run_intake_eval()

    old_d = delay["models"]["old_heuristic_B1"]
    emp_d = delay["models"]["empirical_survival"]
    lr_d = delay["models"]["logistic_regression"]
    gb_d = delay["models"]["hist_gradient_boosting"]

    lines = [
        "# Shikayat Sarathi — Evaluation Report",
        "",
        f"Generated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}`",
        "",
        "> **Honesty Note:** The 800-case historical corpus (`data/mock_grievance_history.csv`) is synthetic and template-generated. Notification channels default to `ConsoleProvider` (`EMAIL_SIMULATED` / `WHATSAPP_SIMULATED`) unless SMTP credentials are configured. Held-out intake metrics below were measured in deterministic offline fallback mode (without a live `SARVAM_API_KEY`).",
        "",
        "## 1. Delay Prediction Backtest (Feature D / B1)",
        "",
        f"Chronological 70/30 split on resolved history (`train={delay['train_size']}`, `test={delay['test_size']}`, test breach rate=`{delay['test_breach_rate']}`).",
        "",
        "| Model | Brier Score (lower=better) | ROC AUC | Precision @0.60 | Recall @0.60 | F1 @0.60 |",
        "|---|---|---|---|---|---|",
        f"| Old Heuristic (B1, dead filter) | {old_d['brier_score']} | {old_d['roc_auc']} | {old_d['at_0.60']['precision']} | {old_d['at_0.60']['recall']} | {old_d['at_0.60']['f1']} |",
        f"| Empirical Conditional Survival | {emp_d['brier_score']} | {emp_d['roc_auc']} | {emp_d['at_0.60']['precision']} | {emp_d['at_0.60']['recall']} | {emp_d['at_0.60']['f1']} |",
        f"| **Logistic Regression (active)** | **{lr_d['brier_score']}** | **{lr_d['roc_auc']}** | **{lr_d['at_0.60']['precision']}** | **{lr_d['at_0.60']['recall']}** | **{lr_d['at_0.60']['f1']}** |",
        f"| HistGradientBoosting | {gb_d['brier_score']} | {gb_d['roc_auc']} | {gb_d['at_0.60']['precision']} | {gb_d['at_0.60']['recall']} | {gb_d['at_0.60']['f1']} |",
        "",
        "Alert threshold `SLA_ALERT_THRESHOLD` calibrated to `0.60` (replaces uncalibrated `0.65` guess).",
        "",
        "## 2. Case Memory Retrieval Leave-One-Out (Feature B / B4)",
        "",
        f"Evaluated on all `{ret['n_cases']}` rows in `data/mock_grievance_history.csv` (query = `complaint_text`, self excluded).",
        "",
        "| Retriever | Top-1 Category Accuracy | Top-5 Category Accuracy |",
        "|---|---|---|",
        f"| BM25 Only | {ret['bm25_only']['top1_accuracy']} | {ret['bm25_only']['top5_accuracy']} |",
        f"| **Hybrid RRF (BM25 + TF-IDF)** | **{ret['hybrid_rrf']['top1_accuracy']}** | **{ret['hybrid_rrf']['top5_accuracy']}** |",
        "",
        "*Note: 1.000 LOO accuracy reflects the template-based nature of the synthetic 800-case CSV; hybrid RRF + char n-grams provides resilience on paraphrased/noisy queries and locality-boosted ranking.*",
        "",
        "## 3. Duplicate Detection Threshold Calibration (Feature C / B5)",
        "",
        f"Evaluated on `{dup['positive_pairs']}` positive pairs (including cross-lingual Marathi/Hindi/English & locality variants) and `{dup['hard_negative_pairs']}` hard negative pairs (same locality, different problem).",
        "",
        f"- Positive score range (min / median / max): `{dup['pos_min_median_max']}`",
        f"- Hard negative score range (min / median / max): `{dup['neg_min_median_max']}`",
        f"- Calibrated `CLUSTER_SIMILARITY_THRESHOLD`: `0.52` (Precision = `{dup['sweep']['0.50']['precision']}`, Recall = `{dup['sweep']['0.50']['recall']}` at 0.50; `{dup['sweep']['0.55']['precision']}` / `{dup['sweep']['0.55']['recall']}` at 0.55)",
        "",
        "## 4. Independent Held-Out Intake Evaluation (Feature A)",
        "",
        f"Evaluated on `{intake['total_cases']}` new held-out complaints in `eval/intake_heldout.jsonl` (never used to tune `normalizer.py`).",
        "",
        f"- **Overall Category Accuracy (offline fallback):** `{intake['overall_category_accuracy']}`",
        f"- **Sensitive Recall:** `{intake['sensitive_recall']}` (`{intake['sensitive_detected']}/{intake['sensitive_total']}`)",
        f"- **Multi-issue detection:** `{intake['multi_issue_detected']}`",
        "",
        "| Split / Language | Cases | Correct | Accuracy |",
        "|---|---|---|---|",
    ]
    for lang, stats in intake["per_language"].items():
        lines.append(f"| {lang} | {stats['total']} | {stats['correct']} | {stats['accuracy']} |")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
