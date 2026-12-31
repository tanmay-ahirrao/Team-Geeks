# Shikayat Sarathi — Evaluation Report

Generated: `2026-12-27 16:41 UTC`

> **Honesty Note:** The 800-case historical corpus (`data/mock_grievance_history.csv`) is synthetic and template-generated. Notification channels default to `ConsoleProvider` (`EMAIL_SIMULATED` / `WHATSAPP_SIMULATED`) unless SMTP credentials are configured. Held-out intake metrics below were measured in deterministic offline fallback mode (without a live `SARVAM_API_KEY`).

## 1. Delay Prediction Backtest (Feature D / B1)

Chronological 70/30 split on resolved history (`train=347`, `test=149`, test breach rate=`0.638`).

| Model | Brier Score (lower=better) | ROC AUC | Precision @0.60 | Recall @0.60 | F1 @0.60 |
|---|---|---|---|---|---|
| Old Heuristic (B1, dead filter) | 0.4363 | 0.5722 | 0.864 | 0.2 | 0.325 |
| Empirical Conditional Survival | 0.2333 | 0.5886 | 0.652 | 0.611 | 0.63 |
| **Logistic Regression (active)** | **0.2128** | **0.6484** | **0.725** | **0.526** | **0.61** |
| HistGradientBoosting | 0.2148 | 0.6403 | 0.682 | 0.632 | 0.656 |

Alert threshold `SLA_ALERT_THRESHOLD` calibrated to `0.60` (replaces uncalibrated `0.65` guess).

## 2. Case Memory Retrieval Leave-One-Out (Feature B / B4)

Evaluated on all `800` rows in `data/mock_grievance_history.csv` (query = `complaint_text`, self excluded).

| Retriever | Top-1 Category Accuracy | Top-5 Category Accuracy |
|---|---|---|
| BM25 Only | 1.0 | 1.0 |
| **Hybrid RRF (BM25 + TF-IDF)** | **1.0** | **1.0** |

*Note: 1.000 LOO accuracy reflects the template-based nature of the synthetic 800-case CSV; hybrid RRF + char n-grams provides resilience on paraphrased/noisy queries and locality-boosted ranking.*

## 3. Duplicate Detection Threshold Calibration (Feature C / B5)

Evaluated on `32` positive pairs (including cross-lingual Marathi/Hindi/English & locality variants) and `32` hard negative pairs (same locality, different problem).

- Positive score range (min / median / max): `[0.51, 0.661, 0.787]`
- Hard negative score range (min / median / max): `[0.174, 0.35, 0.488]`
- Calibrated `CLUSTER_SIMILARITY_THRESHOLD`: `0.52` (Precision = `1.0`, Recall = `1.0` at 0.50; `1.0` / `0.969` at 0.55)

## 4. Independent Held-Out Intake Evaluation (Feature A)

Evaluated on `60` new held-out complaints in `eval/intake_heldout.jsonl` (never used to tune `normalizer.py`).

- **Overall Category Accuracy (offline fallback):** `0.867`
- **Sensitive Recall:** `1.0` (`17/17`)
- **Multi-issue detection:** `1/1`

| Split / Language | Cases | Correct | Accuracy |
|---|---|---|---|
| EDGE_NOISY | 12 | 11 | 0.917 |
| EN | 12 | 10 | 0.833 |
| HI | 12 | 9 | 0.75 |
| LATIN_MR_HI | 12 | 12 | 1.0 |
| MR | 12 | 10 | 0.833 |
