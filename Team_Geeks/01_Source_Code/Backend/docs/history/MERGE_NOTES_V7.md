# v7 = v6 (our line) + "similar / translate / TTS / voice-location" zip

**This is a merge base, not a fixed release.** Nothing was fixed during the merge, so the known problems below are still present.

## Sources
| Part | From |
|---|---|
| Citizen page (logo shrink, language slider, bottom bar, Quick form, chat, voice, photo, GPS), before/after photos, public stats card, listen button, service worker at `/sw.js` | v6 |
| Department routing/classifier, hybrid incident token, free features (public stats, hotspots, CSV, SLA extension, resolution photo), staff-desk fixes | v6 (user's v5 + our fixes) |
| Similar complaints + join, idempotent submit, translate, wording help, knowledge assistant, TTS endpoint, voice language hint, GPS coordinates + `/geo/resolve`, staff "Open map" | new zip |

## How conflicts were resolved
* `endpoints.py` imports: kept both sets. Submit flow: v6's "own token minted once, adopt incident token" plus the new zip's join-an-incident path (joined complaints adopt the incident token through `adopt_incident_token`).
* `staff.html`: kept v6's richer token line and added the new zip's location/map line.
* `index.html` (citizen page): merged the translation table by adding v6's keys (`listen, before, after, pub*`) to the new zip's table for mr/hi/en.
* `README.md`: kept both sections. `models.py`, `session.py`, `intake_agent.py`, `sarvam.py` merged automatically.

## Baseline (measured on this merged tree)
* `python -m compileall app`: OK. `node --check` on the citizen page script: OK.
* `pytest tests -q`: **199 passed, 4 failed** (all in `tests/test_similar_translate_tts.py`, order-dependent; see FIX_PROMPT_V7.md).
* Browser checks passed with no JS errors: chat + photo filing, similar-complaint "add my report" flow, before/after photos, public stats card, service worker scope `/`.

## Known problems carried into v7 (to fix next)
See `FIX_PROMPT_V7.md`.
