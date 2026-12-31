# v40.3 = v40.2 + PRD Track 3 (self-harm)

## Problem (reproduced on v40.2, offline)
Four self-harm sentences (English, Hindi, Marathi, romanised) were filed as scholarship (C019) or wrong routing
(C028), one was routed as routine work, the chat asked for a locality, and no helpline was shown.

## Changed
- app/services/self_harm.py (new): keyword rules and a fixed notice in English, Hindi and Marathi.
- app/services/safety_guard.py: checked first. Sensitive hold under C026, identity masked, L6, no outside AI.
  The Category Master has no self-harm category, so C026 (Police / Public Safety Liaison) is the closest.
  CONFIRM THIS CHOICE: police may not be the right first contact.
- app/api/endpoints.py: new field safety_notice (quick form, chat, confirm, case detail). So that the current
  page shows it, the notice also replaces status_message after the quick form and leads assistant_reply in chat.
  A chat AI_UNAVAILABLE turn with a notice is returned as ERROR, because the page hides the text otherwise.
- tests/test_track3_self_harm.py, eval/self_harm_holdout.py, eval/self_harm_holdout2.py
No database change, no new package, app/static/ not edited.

## Helplines and sources
- Tele-MANAS 14416 or 1800-891-4416, 24x7, Ministry of Health and Family Welfare:
  https://x.com/MoHFW_INDIA/status/1606537496011354113
- Emergency 112: https://112.gov.in
Call both before the demo. Ask a fluent speaker (and ideally a counsellor) to check the wording.

## Measured (sentences written by the same AI as the patterns)
- Unseen set 1, first run: 0/15 caught. Unseen set 2, first run after widening: 0/15 caught.
  THESE ARE THE FIGURES TO QUOTE: most new wording is missed.
- Patterns were then added from both sets (15/15 and 14/15), so neither set is unseen any more.
- Harmless sentences held: 0/10 in each set.

## Tests (SQLite, offline, in batches)
3,308 passed, 1 failed, 100 skipped. The failure is
tests/test_quality_privacy.py::test_override_dashboard_is_admin_only_and_computes_rates; its file passed alone.

## Limits
- Voice input goes to the outside speech service before the words can be checked.
- Bare words such as "suicide" also hold complaints about someone else's death (chosen on the side of caution).
- A held case is not watched in real time by this system. Someone must be named to act on it.

## Page changes to make (app/static/)
Show safety_notice prominently, with tel:14416 and tel:112 links, on the form result, chat and case page.
Consider showing the Tele-MANAS line permanently, since keywords miss most wording.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
