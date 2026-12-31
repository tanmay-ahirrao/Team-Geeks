# v19 - the token carries the right department, and the department is chosen better from the text

Token format is unchanged (`DEPT-AREA-CAT-URGENCY-DATE-SERIAL`), so old tokens, parsing and exports keep working.

Fixed
- A ticket with no department (or an unknown one) used to get `PWD` in its token. It now gets `GEN` (District Grievance Coordination Cell). New helper: `dept_code()`.
- A re-route used to rebuild the whole token, so urgency, date and serial could silently change (U3 became U4 because the priority had drifted). Now only the department code is swapped (`retarget_token_department`).
- Re-routing the root of a duplicate group used to leave the group's token and the other tickets on the old department. The group token and every ticket holding it now move together (audited).
- A ticket in a group that is re-routed to a different department now leaves the shared token and gets its own token with the right department. The group link in the database is kept.
- Re-routing to the department a ticket is already in no longer writes anything.

Added
- `find_token_department_mismatches()` / `repair_token_departments()` and `python -m scripts.repair_tokens [--apply]` to fix tokens made stale by earlier versions.
- `tests/test_token_department.py` (7 tests). 6 of them fail on v18 code.

Not changed on purpose
- A ticket that joined a group keeps the group's token, so its code is the group's lead department, not necessarily its own. Its own department stays in the database.
- The secondary department of a mixed-department complaint is not in the token.
- A member that leaves a group gets a token built from its current priority, because the priority it was created with is not stored.

Tested: 482 tests pass. Not run against Postgres.


## Choosing the department from the complaint text

Measured with `python -m eval.routing_eval` (department picked from the text, same path as the submit form).

| Set | v18 | v19 |
|---|---|---|
| dev (68, used to find mistakes) | 55 (81%) | 67 (98%) |
| test (68, not used to tune, but written by the same person who wrote the new vocabulary) | 53 (78%) | 65 (96%) |
| fresh (44, everyday wording, written afterwards) | 13 (30%) | 23 (52%) |

Read the fresh row as the honest one. Keyword routing is strong when the complaint contains the usual word and weak when
the citizen describes the problem in plain language. Most fresh misses land in D020 with confidence 0.35, so an officer
sees them; 7 of 21 were wrong with confidence above 0.62.

Fixed
- Devanagari stems matched in the middle of words: `पूर` (flood) fired on `पूरी/पूरा` (whole), `वैद्यकीय` (medical) on
  `पशुवैद्यकीय` (veterinary), so a cow complaint became a confidential human medical case. Stems now start at a word edge
  and short stems may only carry a case ending.
- Spelling variants are folded before matching (`अँधेरा`/`अंधेरा`, `सड़क`/`सडक`, `कचऱ्या`/`कचर्या`).
- A road noun followed by "on/in" (`सड़क पर`) names a place, not a road complaint.
- About 400 everyday civic words added (tanker, borewell, rubbish, transformer, nala, pension, gai, janavar, ...).
- Safety guard: a boy or girl working at a stall, shop, hotel or kiln, or working instead of going to school, is now a
  child-safety case. Additive only; the comma/full-stop limit keeps "street light near Hotel, child friendly park" clear.
- `classify_category` returns `matched_terms` and `routed_by`.

Added
- `app/services/route_model.py`: when keyword confidence is below 0.62 and a Sarvam key is set, the model proposes one of
  the 25 non-sensitive categories. Invalid or sensitive codes are ignored, confidence is capped at 0.68 (below the 0.75
  auto-handle line), an audit row `route_by_model` is written, and any failure leaves the keyword result. Switch off with
  `ROUTE_MODEL_CHECK=false`. NOT tested against the live Sarvam API (no key here); only against a stand-in.
- `eval/routing_eval.py` with three labelled sets, `tests/test_route_model.py` (11), `tests/test_routing_text.py` (12).

Left alone on purpose
- "women are afraid to walk there" on a street-light complaint still goes to the women-safety department (D017) for human
  review. The safety guard errs on the side of holding the case.

Tested: 505 tests pass (SQLite).
