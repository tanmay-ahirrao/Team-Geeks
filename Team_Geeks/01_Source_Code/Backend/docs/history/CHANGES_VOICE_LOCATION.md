# Voice + location update

Frontend style and method are unchanged (same single page, same CSS, same buttons); only the behaviour behind the existing mic and pin buttons changed.

## Voice
- Citizen's selected language (mr/hi/en) is now sent to Sarvam as `language_code`; falls back to auto-detect if the API rejects the hint. Marathi vs Hindi share a script and are easy to confuse without it.
- If the Sarvam call fails, the next mic tap uses the browser's speech recognition with the right locale (live interim text, mic shows the recording state).
- Transcript is still shown for the citizen to edit before it is used.

## Location
- Pin button now sends real coordinates to the server (previously only pasted `[GPS lat,lon]` into the locality text, which polluted locality/clustering and never reached the backend).
- New `GET /api/geo/resolve`: in-district check + best-effort taluka/locality suggestion (reverse geocoding). No hard-coded taluka coordinates.
- New columns on `grievances`: `latitude`, `longitude`, `location_accuracy_m`, `location_source` (auto-migrated on SQLite and PostgreSQL).
- Chat turn accepts the pin: if location was the only missing detail, the bot skips the "where is this?" question (decided in code, not by the model).
- Geohash/incident token use the real position when available.
- Privacy: sensitive / identity-hidden cases keep only ~1 km coarse coordinates; citizens' list views never include coordinates; out-of-district pins are not stored.
- Staff page: "Open map" link in the case detail.

## Tests
- `pytest tests -q`: 118 passed (82 existing + 36 new in `tests/test_voice_location.py`).
- Also verified in headless Chromium (fake microphone + simulated GPS): 36/36 browser checks across mr/hi/en, out-of-district pin, denied permission, voice-service-down fallback and the quick form.
- Not verified here: live Sarvam STT and live Nominatim (no network from the build sandbox). Both were exercised through fakes; try each once on your machine.
