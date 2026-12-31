# v5: similar complaints + join, translation, listen (on top of v4)

Served citizen UI is still `app/static/app/index.html` (the React source in `frontend/` is NOT served). Look and layout unchanged:
the new pieces reuse existing `.card`, `.chip`, `.sm`, `.btn` styles.

## What was added
| Feature | Backend | Citizen UI |
|---|---|---|
| Similar complaints nearby (before filing) | `POST /api/grievances/similar`, `app/services/similar.py`, `similar_core.py` | inline card in chat confirm + Quick Form: *Add my report to this* / *Continue as new complaint* / *Not the same issue* |
| Join existing incident | `join_handle` form field on `POST /api/grievances/submit` (own ticket + own reference; same Incident/IncidentMember rows officers already review) | success message says the report was added |
| "Not the same issue" | `POST /api/grievances/similar/not-same` (audited; hides that complaint for that citizen) | button on each suggestion |
| Idempotent submit | `idempotency_key` form field; new nullable column `grievances.idempotency_key` (auto-migrated SQLite + PostgreSQL) | key generated per filing attempt, reused on retry |
| Translation en/hi/mr | `POST /api/translate`, `app/services/translation.py` (numbers/ref numbers protected, LRU cache, no fake mode) | *Translate* dropdown under AI replies, labelled machine translation, *Show original* |
| Complaint wording help | `POST /api/intake/enhance`, `app/services/enhance.py` (rejects rewrites that add numbers/links, inflate length, or are unchanged) | *Improve wording* on the draft review card; shows enhanced text with *Use improved* / *Keep original* |
| Civic knowledge assistant | `POST /api/knowledge`, `app/services/knowledge.py` (answers only from category master + department directory; no model; says "not sure" when nothing matches; never files a complaint) | A chat message ending in `?` is answered as a question (new ❓ chip pre-fills one). The answer has a *File a complaint about this* button: filing happens only if the citizen taps it |
| Listen (voice output) | `POST /api/tts`, `app/services/tts.py` (Sarvam, configurable) | *Listen / Stop* under AI replies; browser voice only if the device has one for the language; text always visible |

## Safety / privacy decisions
- A suggestion is a signed, 45-minute handle bound to the asking account. Other citizens' reference numbers, text, names and coordinates are never returned; only category, locality, age, report count and a rounded distance.
- Nothing is merged from a score. The citizen must tap *Add my report*. Officers still confirm/reject the group (existing flow).
- Sensitive / identity-hidden complaints are never suggested and never joined. Resolved/closed targets and your own complaint cannot be joined. One citizen counts once per incident; replays return the same complaint.
- Joins and "not the same" are written to the audit log.

## Not done yet (from the roadmap)
map picker / public heatmap / staff heatmap + analytics,
resolution proof + feedback, offline drafts (IndexedDB), explainable-priority UI, notification delivery channels, TTS for tracking status,
translation of officer responses / status notes in the tracking view, staff-side translate.

## Verification status (be honest)
- Run in the build sandbox: `python -m py_compile` on every changed module, `node --check` on the citizen page script, and 39 pure-logic tests
  (`tests/test_similar_core.py`: handle signing, distance rounding, ranking, idempotency key format, translation placeholders/caching/errors).
- NOT run in the build sandbox (no network, FastAPI/SQLAlchemy not installable): the full `pytest tests -q` suite and the new API tests in
  `tests/test_similar_translate_tts.py`; no browser run of the new UI; no live Sarvam translate/TTS call. Run `pytest tests -q` first and report failures.
- Sarvam TTS URL/model/speaker are config values written from memory of the docs: confirm them before relying on voice output.

## Knowledge assistant notes
- The data files are the synthetic demo directory (the department rows say they are not real contacts), so answers name the department and typical SLA target only, never phone numbers or e-mail addresses, and the reply says it comes from this system's directory.
- Category/department names are shown in English (as stored); the surrounding sentences are in the citizen's language.
- A complaint that happens to end in `?` is treated as a question first; the *File a complaint about this* button files it normally.
- Hindi/Marathi questions rely on the existing stem map in `normalizer.py`; coverage is limited to the words it knows (answer is then "not sure").
