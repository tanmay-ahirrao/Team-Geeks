# v40.1 = v40 + PRD Track 1 (bribery)

## Problem (reproduced on v40)
Bribery complaints in English, Hindi, Marathi and romanised text were AUTO_HANDLE with no identity mask.
"The clerk asked me for 500 rupees to move my file" was held only for low confidence, unmasked.

## Changed
- app/services/safety_guard.py: a demand detector (who, asks or pays, money, condition) added to the bribery step.
  It only adds caution (officer review, identity masked, no outside AI). Official fee wording is excluded
  unless something says the money is irregular.
- tests/test_bribery_hold.py: 8 bribery and 5 fee sentences, submitted and processed end to end.
- eval/bribery_holdout.py: check sentences (python -m eval.bribery_holdout).
No database change, no new package, app/static/ untouched. No page change needed.

## Measured (sentences written by the same AI that wrote the patterns, so not independent)
- Set 1 first run: 4/15 bribery caught, 0/15 harmless held. General fixes were then made from these misses.
- Set 2, not tuned: 3/15 bribery caught, 1/15 harmless held. THIS IS THE FIGURE TO QUOTE.
Keyword patterns do not catch most new wording. Do not claim that all bribery complaints are held.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
With live translation, a bribery flag found only in the English translation is still not applied by
grievance_processor (unchanged; not exercised).

## Test results
See TEST_RESULTS_V40_1.txt.
