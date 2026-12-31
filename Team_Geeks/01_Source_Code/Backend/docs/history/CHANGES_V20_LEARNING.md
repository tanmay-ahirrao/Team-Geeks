# v20 - routing that learns from officer corrections

Builds on v19 (token fixes + better department routing from text). 517 tests pass (SQLite only).

## How it works
Routing order: safety guard -> learned lessons -> keywords -> language-model fallback.

1. An officer or admin corrects a department or category. The correction is stored (`OfficerCorrection`, CONFIRMED).
2. A new complaint is compared with earlier corrected complaints (character n-gram similarity, threshold 0.40).
3. Lesson states:
   - TRIAL (1-2 similar corrections): a "known trouble spot". The ticket is never auto-handled (confidence capped at 0.6),
     the language model gets the lesson as a hint, and an audit row `route_trouble_spot` is written.
   - TRUSTED (at least 3 similar corrections from at least 2 different people): the complaint is routed to the corrected
     category (confidence capped at 0.8, an officer still reviews) with an audit row `route_by_learning`.
4. A trusted lesson is demoted to TRIAL by itself when, after 5 uses, more than 30% of its tickets were corrected again.

## Safeguards
- Only CONFIRMED corrections count. Sensitive cases and the sensitive categories (C010, C017, C018, C026, C030) are never
  learned or overridden. C028/C029 are never learned.
- The Category Master stays the source of truth: a CATEGORY is learned and the department follows from it. A
  department-only correction is turned into a category lesson only when that is unambiguous.
- A person cannot promote a lesson alone; an admin can reject any example.

## New
- `app/services/learned_routes.py`, `app/api/learning.py`
- `GET /api/learning/rules` (admin): what has been learned, how far each lesson has got, health.
- `POST /api/learning/corrections/{id}/reject` (admin): remove one bad example.
- An admin's direct re-route (`/assign`) is now recorded as a CONFIRMED department correction (it was not recorded before).
- "Flag wrong department" with no retrieval suggestion used to store a made-up department (D001/D002) as the correction.
  It is now marked `placeholder` and never learned.
- Works for the form/voice submit path and the chat confirm path.
- `eval/routing_learning.py` + `routing_learning.jsonl`: simulated learning curve.
- Settings: `LEARNING_ENABLED`, `LEARN_SIM_THRESHOLD`, `LEARN_PROMOTE_MIN`, `LEARN_MIN_OFFICERS`, `LEARN_MAX_CONFIDENCE`,
  `LEARN_TRIAL_MAX_CONFIDENCE`, `LEARN_DEMOTE_MIN_APPLICATIONS`, `LEARN_DEMOTE_OVERRIDE_RATE`.

## Simulated learning curve (`python -m eval.routing_learning`, 8 hand-written paraphrases per type)
| Type | Needed correction | Wrong and unflagged | Wrong but held for review | Routed right by learning |
|---|---|---|---|---|
| heap-EN | 5 | 1 | 4 | 3 |
| kundi-LATIN | 3 | 1 | 2 | 5 |
| nal-HI (control, keywords already right) | 0 | 0 | 0 | 0 |

The paraphrases are written by hand, so this shows the mechanism, not accuracy on real complaints.

## Limits
- (Fixed later, see CHANGES_LOOSE_ENDS.md.) Similarity is within a language. A correction in Marathi does not teach the same lesson for the Hindi or English wording
  of the same problem (cross-language similarity measured near 0 without a hosted embedding model).
- No admin screen yet; the lessons are visible through the API and the audit log.
- Not tested against the live Sarvam API (the model hint only matters when a key is set).
