# v40.7: Track 7, sentiment

## Problem (reproduced on v40.6, offline)
The `sentiment` column was never computed. An angry complaint, a thank-you and a Hindi distress line were all
stored as NEUTRAL.

## Fixed
- New `app/services/sentiment.py`: local keyword rules for English, Hindi, Marathi and romanised text.
  NEGATIVE = anger, frustration, distress, or being ignored. POSITIVE = thanks or praise with nothing still
  pending. NEUTRAL = everything else, including a plain report of a problem.
- Set on both submit paths (direct and queued), using the citizen's own words as well as the summary.
- New response field `sentiment` in `GET /api/grievances`, `GET /api/grievances/{ref}` (staff only) and
  `GET /api/queue`. It is null for held and identity-hidden cases. Citizens do not get it.
- Display only: nothing reads it for category, urgency, safety or auto-handling. Nothing is sent outside.
- `scripts/backfill_sentiment.py` fills older rows (dry run unless `--apply`).

No migration (the column already existed), no new package, `app/static/` unchanged.

## Accuracy (sentences written by the author of the rules, so likely optimistic)
| Set | Result |
|---|---|
| First unseen set, first rules (now `eval/sentiment_dev.py`; 31/31 after widening, not a measure) | 19/31 |
| Second unseen set, final rules (`eval/sentiment_holdout.py`) | 19/31 |

Second set: English 5/10, Hindi 5/7, Marathi 4/7, romanised 5/7. All 12 misses were read as NEUTRAL.
Expect about 6 in 10 on new wording; do not present this as a sentiment model.

## Badge to add to the page (frontend, not done here)
- In the officer list, ranked queue and case detail, next to the urgency badge.
- `NEGATIVE`: amber chip "Tone: upset". `POSITIVE`: green chip "Tone: positive".
- `NEUTRAL` or null: show nothing, since NEUTRAL often only means the rules did not recognise the wording.
- Keep the word on the chip (not colour alone), do not use the red of urgency, and do not sort or filter the
  queue by it. Tooltip: "Automatic guess from keywords. Does not affect priority."
- Add the two labels in Hindi and Marathi to the staff translations.

## Tests (SQLite, offline)
3,444 passed, 1 failed, 100 skipped. v40.6 untouched: 3,422 passed, 1 failed, 100 skipped.
The failure in both is `tests/test_rag_evidence.py::test_agents_get_the_same_pack_through_the_copilot`
(Track 9). The suite was run in six groups of files.

## Not tested
PostgreSQL, browser, phone, Docker, live Sarvam or Langfuse, the backfill script on a real database file.
