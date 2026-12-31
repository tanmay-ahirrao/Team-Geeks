# v37: AI duplicate suggestions

Base: v36. No migration (uses the existing `ag_duplicate_pairs` table).

## Added
- On a case, officers get "Check for possible duplicates (AI)" when borderline pairs exist. At most 3 model calls per click.
- The model only suggests. "Same problem: group them" confirms (work order and notices as before). "Not the same" is remembered.
- Flag `DUP_AI_ENABLED`, off by default. Needs `SARVAM_API_KEY`. Settings: `DUP_AI_MAX_CALLS`, `DUP_AI_MIN_SCORE`.
- `app/services/dup_ai.py`, `app/api/dup_ai.py`, `tests/test_dup_ai.py`, `eval/dup_ai_eval.py`.

## Safety
- Confidential cases, other departments' cases, other talukas and clearly different areas are never sent.
- Phone, email and ID numbers are removed. Names and addresses in the text are NOT removed.

## Turn it on (Linux server, `.env`, then restart)
`DUP_AI_ENABLED=true`

Windows PowerShell, local run: `$env:DUP_AI_ENABLED="true"; $env:SARVAM_API_KEY="<your key>"`

## Evaluation (`python -m eval.dup_ai_eval`, 10 hand-written pairs)
- Current matching: 0 wrong, 6 of 6 duplicates missed (reworded, Hindi, Marathi).
- All 6 reach the AI step; 2 different-problem pairs do too (8 calls). Different-area pairs do not.
- AI accuracy and delay: NOT MEASURED (no API key).

## Limits
- Only the 3 highest-scoring borderline cases are checked; a duplicate ranked lower is missed, and a repeat click checks the same ones.
- A case is only compared when it is opened and the button is pressed.

## Route list
Three entries added to `tests/security/route_matrix.py`. No existing test changed.

## Known, not fixed (present in v36)
`test_agents_get_the_same_pack_through_the_copilot` fails when the whole suite runs in one process.

## Tests (SQLite, three batches)
3203 passed, 0 failed, 100 skipped. One pre-existing random failure was seen once
(`test_complaint_text_is_encrypted...`: a random ID looked like a phone number) and did not repeat.
Not tested: PostgreSQL, the button in a browser, a real model call, Docker, native-speaker review of new labels.
