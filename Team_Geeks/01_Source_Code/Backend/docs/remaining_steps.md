# Shikayat Sarathi: remaining steps

Project: `C:\Users\tanma\Downloads\shikayat_work`, branch `feat/e5-phases`.
Machine: Windows, Intel i3, 8 GB RAM. One web worker. No Docker unless asked.

Do ONE step at a time, report, commit, and wait for approval.
Before each step, inspect what already exists and continue from it. Do not build it twice.

## Status Tracker

| Step | Name | Status | Commit | Notes |
|---|---|---|---|---|
| Step A | Live test of the current app | PENDING | — | Waiting for API keys in `.env` and approval |
| Step 2 | Similar past cases | PENDING | — | — |
| Step 3 | Category and allotment | PENDING | — | — |
| Step 4 | Urgency | PENDING | — | — |
| Step 5 | Area problem analysis | PENDING | — | — |
| Step 6 | Final check | PENDING | — | — |

> **Note on `E5_DUP_ENABLED` (previous 7-feature duplicate scorer):** Keep **`E5_DUP_ENABLED=false`** (**not recommended**). When enabled alongside `E5_DUP_ORDER_ENABLED=true`, `E5_DUP_ENABLED=true` caused **14 failures** in the full test suite (`tests/agents/duplicate/test_duplicate.py::test_other_language_is_suggested_and_raised_only_on_confirm`, 4 in `tests/test_dup_ai.py`, `tests/test_duplicate_areas.py::test_wrong_category_still_groups`, 6 in `tests/test_similar_translate_tts.py`, `tests/test_track4_landmarks_duplicates.py::test_complaint_phrased_as_a_question_is_still_grouped`, `tests/test_track6_audit_actor.py::test_duplicate_engine_row_records_the_model`). Use `E5_DUP_ORDER_ENABLED` (pattern classifier ordering only) instead.

## Rules for every step
1. `e5` (int8 ONNX, local) is not retrained. Small classifiers on its 384-number vectors are allowed. Use all 384 numbers.
2. Each new feature has its own setting, off by default. If `e5` or a classifier fails, the current method takes over.
3. Sensitive complaints are never auto-closed, auto-resolved, auto-merged or sent to outside AI once flagged. A model can add a hold, never remove one.
4. Code creates tokens. A duplicate shares a token only after officer approval. Every complaint keeps its GRV number and original words.
5. Synthetic data only. Say so in every report.
6. Keep each situation, with all its language versions, in only one of training, tuning or test. Tune on tuning data only. Change nothing after seeing test results.
7. Show a sample of 30 new labelled rows (English, Hindi, Marathi, romanised) and wait, before making the full set. Mark unclear labels `needs_review`.
8. Before testing, write down the rule for keeping the feature.
9. Never print or commit keys, `.env`, databases or model files. Do not push, deploy, create a public link or weaken tests.
10. Run the full suite with the feature off and on (excluding `tests/security/test_rate_limits.py` on Windows). Report only what was run.

## Step A: Live test of the current app
Keys are in `.env`. May call Sarvam and Langfuse, with synthetic data only. Use a temporary database.
- Typed complaints in all four languages.
- Voice, with test audio. If none, mark untested. Note that audio reaches Sarvam before it can be checked.
- Sensitive case: held, shown to the officer, no outside AI call after flagging. Include: `एक आदमी रोज़ स्कूल के बाहर बच्चियों की फोटो खींचता है`
- Auto-resolved information question, officer queue, sentiment badge, SLA alert, dispute reopening, webhook.
- Langfuse trace: no sensitive or personal details.
Report each as passed, failed or untested. Fix only real failures.

## Step 2: Similar past cases
- Compare BM25 alone with BM25 plus `e5` in `app/rag`. Use `"query: "` for the new complaint and `"passage: "` for history.
- Never mix vectors from different models. Calibrate a new threshold instead of reusing `RAG_MIN_DENSE=0.50`.
- At least 60 unseen queries across the four languages. Give the top-5 results to mark as useful or not. Do not show which method found them.
- Report useful results in top 5, queries with none, speed and memory, by language.
- Sensitive cases must not appear as evidence outside authorised officer views.
- Keep only if it finds more useful cases without more irrelevant ones.

## Step 3: Category and allotment
- Logistic regression on `e5` vectors, using categories from Category Master (no hardcoded IDs).
- Report which categories have too few examples.
- If rules and classifier disagree, or confidence is low, an officer chooses.
- Log officer corrections for later review. Do not learn from them automatically.
- Report correct category and department for current, classifier and combined, by category and language, plus how many go to an officer.
- Keep only if routing improves and no sensitive hold is lost.

## Step 4: Urgency
- Write down what low, medium and high mean, and ask for approval.
- Then create labelled examples and train a classifier on `e5` vectors.
- It may only suggest raising urgency. It never lowers a rule's urgency.
- The U-number in the token stays as urgency at creation. Live priority is stored separately.
- Repeats from one citizen do not count as several people.
- Child-safety and danger cases are high from the first report; show 112 and Childline 1098 for child safety.
- Report urgent cases rated low, and non-urgent cases rated high, by language.
- Keep only if fewer urgent cases are missed without flooding officers.

## Step 5: Area problem analysis
- Group related non-sensitive complaints by `e5` vectors, then split by locality and time.
- Each member must be close to most others in its group, not just chained to one.
- Code counts complaints, distinct citizens, trend and recurrence after closure.
- An agent writes a short officer alert: issue, area, count, trend, complaint IDs.
- It claims no unverified cause and cannot close, merge or reroute anything. No maps or drawings.
- Test against hand-labelled groups: wrong members, missed members and wrong counts.

## Step 6: Final check
- Run the full suite with all new features off, then with the ones that passed switched on.
- Repeat the live test from Step A with the features shown.
- Check `/staff` in a browser and provide screenshots.
- Update `README.md`.
- Final report: what works, before and after numbers, what stays off and why, what is untested, and what the user must do.
