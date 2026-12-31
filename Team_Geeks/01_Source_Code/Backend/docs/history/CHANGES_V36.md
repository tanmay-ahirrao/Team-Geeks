# v36: officer and worker screens in three languages

Base: v35. No database change, no migration.

## Added
- English / मराठी / हिंदी picker on the officer and worker screens (`app/static/staff_i18n.js`). Saved per browser.
- Translate buttons: complaint (officer: now into the chosen language), and, behind flags, worker screen
  (complaint, job note, dispute reason) and officer view of a worker's note. Originals stay; output is labelled
  machine translation.
- Flags, both off: `WORKER_TRANSLATE_ENABLED`, `NOTE_TRANSLATE_ENABLED` (need `SARVAM_API_KEY`).
- Workers see that a job was disputed, when, and why. Phone, ID, email and the citizen's name are removed.
  The reason is withheld if it looks personal or is about a person (money, threats, staff conduct).
- Officer job table: rows open the case; "waiting for approval" and "disputed" badges; stacked cards on phones.

## Fixed
- A worker could still open photos of a submitted job after the case became confidential.

## Turn the flags on
Linux server, in `.env`: `WORKER_TRANSLATE_ENABLED=true` and `NOTE_TRANSLATE_ENABLED=true`, then restart.
Windows PowerShell, for a local run: `$env:WORKER_TRANSLATE_ENABLED="true"; $env:NOTE_TRANSLATE_ENABLED="true"`

## Still in English
Data and server-written text: department and category names, places, timeline and audit notes, AI and rule
explanations (location, delay, precedent, SLA and search reasons), level names inside stored summaries.

## Limits
- The dictionary matches English text: a new or reworded screen string shows in English until added.
- The dispute filter is a word list. It can show a reason that identifies someone in another way, or withhold a harmless one.
- The complaint text workers already see is not scrubbed of phone numbers (unchanged behaviour).

## Tests (SQLite)
3164 passed, 0 failed, 100 skipped. No test weakened; two routes added to the route list.
Browser: Hindi and Marathi at 360 and 320 px (officer, admin, worker), no sideways page scroll, no script errors.
Not tested: PostgreSQL, a real phone, a real translation call (no API key), Docker, native-speaker review.
