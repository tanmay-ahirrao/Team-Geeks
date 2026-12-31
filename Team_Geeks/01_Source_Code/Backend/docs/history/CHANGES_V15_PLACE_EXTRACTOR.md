# v15 = v14 + place extractor

| Change | Where |
|---|---|
| **New `extract_place(text)`**: finds the taluka and the locality in a complaint written in Marathi, Hindi or English. Deterministic (no network, no model), never raises. | `app/services/place_extractor.py` |
| Offline chat fallback now uses it instead of a short hard-coded keyword list | `app/services/sarvam.py` (`_mock_chat_completion`) |
| 34 new tests (unit + chat fallback) | `tests/test_place_extractor.py` |

## What it does
- **Taluka**: all 16 talukas, Latin and Devanagari spellings (`Deglur`/`Degloor`/`देगलूर`), Marathi/Hindi suffixes glued to the name (`नांदेडमध्ये`). `Mudkhed` is never read as `Mukhed`, and `Loha` is not matched inside `Lohar`.
- **Locality**, three ways, strongest first:
  1. Known names (`Vazirabad`, `CIDCO`, `Taroda`, `Vishnupuri`, `Shivaji Nagar`, `Station Road`, bus stand, ...). Confidence 0.95. A known locality also fills in the taluka when the text does not name one (`taluka_inferred = true`).
  2. `<Name> nagar / colony / road / chowk / naka / peth ...` and the Devanagari equivalents. Confidence 0.8.
  3. `near / in / at <Capitalised Name>` and `<नाव> जवळ / मध्ये / के पास`. Confidence 0.6.
- A taluka written in the text always beats one inferred from a locality. If two talukas are named, the first is returned and the rest are in `taluka_alternatives` so the citizen can be asked.
- Unknown text gives `None`, never a guess. Generic words (house, water, school, street, घर, पाणी, शाळा ...) are never a locality.

## Result shape
`{taluka, locality, taluka_inferred, confidence, source, matches, taluka_alternatives}`; `source` is `gazetteer`, `place_word`, `preposition` or `taluka_only`.

## Adding a locality
Add one line to `_LOCALITIES` in `place_extractor.py`: `"Canonical Name": ("Taluka or None", ("latin alias", "देवनागरी alias"))`. Only set the taluka when you are sure of it.

## Behaviour change to know about
Previously any unknown place became `General Area`; now a locality such as `Ganesh Nagar` or `गणेश नगर` is kept as written. When nothing is found, the old defaults (`General Area`, taluka `Nanded`) still apply, and the bot still asks "where is this?" when there is no place at all.

## Verified
`python -m pytest tests -q`: 447 passed (413 existing + 34 new).

## Not done
- Not wired into the real Sarvam path as a cross-check of the model's answer (it is a pure function, so that is a small follow-up).
- The known-locality list is short and Nanded-centred; extend it from `data/mock_grievance_history.csv` or your ward list.

## Added for local testing
- `RUN_LOCAL.md`: start the app locally and test languages and speech-to-text.
- `scripts/check_languages.py`: files Marathi / Hindi / English complaints through chat + confirm and checks category, taluka, locality, sensitive hold.
- `scripts/check_voice.py`: posts a recording to `/api/intake/voice`, explains error codes, scores accuracy with `--expect`, can file the transcript as a ticket.
- Extractor fix found by that run: Hindi/Marathi particles (`में`, `पर`, `के`, `जवळ` ...) no longer leak into a locality name (37 extractor tests).
