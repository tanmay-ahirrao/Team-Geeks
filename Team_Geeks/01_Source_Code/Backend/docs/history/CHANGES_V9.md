# v9 = v8 + v5 "maps / voice / location" line, plus fixes

## Sources
| Part | From |
|---|---|
| Everything in v8: agent loop, write tools, chat reliability, citizen redesign, similar/join, idempotent submit, translation layer, TTS (`/api/tts`), before/after photos, SLA extension, public stats, Hotspots table, CSV export | v8 (base) |
| Admin "Map & Equity" tab (Leaflet map, ~1 km cells, hotspots, taluka equity), nearby open cases, photo-EXIF vs pin flag (`location_flag`), staff case translation, official taluka boundaries (GeoJSON point-in-polygon), haversine | v5-maps |

## How conflicts were resolved
* **TTS:** v5 had `POST /api/intake/speak` (Sarvam Bulbul inside `sarvam.py`), v8 has `POST /api/tts` (`tts.py`) already wired into
  the citizen page. Kept v8's one path; v5's speak tests were dropped (v8's TTS tests cover it).
* **Translation:** v5's staff endpoint `POST /api/grievances/{ref}/translate` called a separate sarvam-translate client. In v9 it uses
  v8's `translation_service` (number/reference protection, cache, no fake output). The response keeps `translated_text` and
  `citizen_language`, which the staff page reads. Tests rewritten for this.
* **Citizen page and React frontend:** v8's (newer redesign, already has voice language hint, GPS pin, listen button).
* **Staff page:** v8's page plus v5's map tab, mismatch warning, nearby box, translate buttons; Leaflet bundled locally.
* `geo.py`: v5's version (a strict superset of v8's).

## New in v9
* CSV: grievance export gains latitude, longitude, location_source, location_flag, language, sensitive, overdue; filters
  `status`, `taluka`, `days`; 5,000-row cap; UTF-8 BOM; spreadsheet formula-injection guard. New admin exports
  `/api/export/equity.csv` and `/api/export/hotspots.csv` (CSV buttons on the Map & Equity tab).

## Bugs fixed
1. **Substring keyword matching misrouted complaints** (classifier + normalizer). "hiv" matched inside "Shivaji", so every
   Shivaji Nagar complaint became C030 *confidential medical* (identity-masked, hidden from joining). Also "dam" in
   "damaged" -> irrigation, "gun" in "Gunj"/"Malgund" -> weapons, "rice" in "price", "current" in "currently". Latin keywords
   now match whole words (plus s/es/ed/ing/age endings); Devanagari stems keep substring matching. A few missing keywords added.
   Held-out intake set (60): 90.0% -> 91.7%. 800-case history: 74.8% -> 88.8% (keywords were partly added from this data,
   so treat that figure as optimistic).
2. **~29% of ordinary complaints were identity-masked and held.** Retrieval's taluka/locality boost pulled unrelated sensitive
   past cases from the same area (similarity ~0.35) into the top 5, and any sensitive neighbour triggered RULE_02. Now only
   sensitive neighbours with similarity >= `SENSITIVE_NEIGHBOR_MIN_SIMILARITY` (0.45) count: false holds 97/340 -> 3/340 on
   the history set; sensitive cases are still caught by the safety guard, the sensitive categories and close neighbours.
3. **PostgreSQL auto-migration** only added the location columns; older Postgres databases would fail on
   `attachments.kind`, `incidents.report_count`, `grievances.idempotency_key` etc. All newer columns are now added with
   `ADD COLUMN IF NOT EXISTS` (not run against a live Postgres here).
4. **The 4 tests failing since v7** (`test_similar_translate_tts.py`): three depended on test order (other modules filed the
   same pothole on Station Road, Nanded, in the shared test DB) - the module now uses its own taluka; the fourth was bug 1.

## Verified here
* `pytest tests -q`: **317 passed, 0 failed** (v8: 280 passed, 4 failed). New: `test_geo_features.py`, `test_csv_exports.py`,
  `test_keyword_boundaries.py`.
* Old v5 and v8 SQLite databases upgrade in place.
* Headless Chromium against a running server: Map & Equity tab (Leaflet loaded, cells + hotspot ring drawn), hotspot and equity
  CSV downloads, grievance CSV (BOM + new columns), photo/pin mismatch warning, nearby cases, Translate button on a Marathi case,
  zero JS errors.

## Not verified here (no internet in the build sandbox)
Bootstrap/OSM tiles from CDNs, live Sarvam translate/TTS/STT, live reverse geocoding, PostgreSQL. Try each once on your machine.
