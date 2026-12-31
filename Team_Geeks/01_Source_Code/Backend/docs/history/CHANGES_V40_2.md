# v40.2 = v40.1 + PRD Track 2 (harassment, violence, ragging, caste, danger)

## Problem (reproduced on v40.1, safety guard only)
Of 14 PRD sentences, 1 was a sensitive hold (Marathi live wire). 3 were held for review and masked, not as
sensitive. 10 were not flagged, including "Transformer is on fire near the school".

## Changed
- app/services/safety_guard.py: sentence-level rules added after the five category lists.
  Women safety and violence at home -> C017; ragging and caste -> C026; fire at electrical equipment -> C010.
- tests/test_track2_sensitive.py: 14 PRD sentences end to end, 5 look-alikes. NOT RUN (see below).
- eval/track2_holdout.py: unseen check sentences (python -m eval.track2_holdout).
No database change, no new package, app/static/ untouched. No page change needed.

## Measured (safety guard only)
- 14/14 PRD sentences are now sensitive and masked.
- Unseen set, run once, not tuned: 3/15 caught, 0/15 harmless held. THIS IS THE FIGURE TO QUOTE.
  10 of the 12 misses were not even masked. Same author wrote patterns and sentences, so not independent.
- Old and new guard compared on 8015 strings from the repo: 1 changed (a Marathi pole sparking / house fire row
  in eval/urgency_test.jsonl, now C010; it is labelled L6 and life threatening there).
Keyword rules do not catch most new wording. Do not claim these complaints are all held.

## Not tested
FastAPI, SQLAlchemy and pytest were not available where this was built and could not be installed.
So: no end-to-end run, no test suite (0 passed, 0 failed, 0 skipped: nothing ran), no SQLite or PostgreSQL,
no live Sarvam or Langfuse, Docker, browser or phone.
TEST_RESULTS_V40_1.txt is for v40.1, not this version.
Before using: python -m pytest
