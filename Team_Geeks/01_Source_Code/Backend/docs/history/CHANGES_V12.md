# v12 = v11 + the v10 fixes it was missing + install-as-app + phone-friendly staff desk

v11 (quality / ratings / consent / access log / CI) was built on a line that did not have the fixes made in v10. Nothing in v11 was removed; where v11 already had its own version of something, v11's was kept.

## Ported from v10 (v11 did not have them)
* **Wrong grouping across categories.** A keyword that only names a *place* ("near the bus stand") no longer decides the category (`classifier.py`, `normalizer.py`), and complaints of a different category AND department need near-identical text to be grouped (`CLUSTER_CROSS_CATEGORY_MIN_TEXT_SIM`, default 0.85; `clustering.py`). Tests: `test_location_keywords.py`, `test_cross_category_grouping.py`.
* **Photo privacy.** Stored photos are re-encoded (no EXIF/GPS/XMP), the exact photo GPS is not kept in `analysis_json`, undecodable files are rejected with 422. Tests: `test_photo_privacy.py`.
* **Admin diagnostics** `GET /api/admin/diagnostics`: key configured yes/no, models, TTS config warning, Langfuse enabled, DB dialect, last STT/TTS failure code and time. Never returns keys, URLs or provider text.
* **Staff desk works offline**: Bootstrap and Bootstrap Icons are bundled in `app/static/vendor/` (only map tiles need the internet).
* **Text-to-speech request**: sends `language_code` first and retries once with the older `target_language_code` (Sarvam's docs show both), and warns about a model/speaker pair that cannot work.
* Street-light stems and the Langfuse privacy ordering were already in v11 (kept as v11 had them).

## New in v12
* **Install as an app (citizen page).** `/manifest.webmanifest`, icons (192, 512, maskable, Apple touch icon) made from the logo, theme colour, and an "Install" row in Settings that appears only when the browser offers installation (plus an "Add to Home Screen" hint on iPhone). Test: `test_pwa_install.py`.
* **Staff desk on a phone.** After tapping a complaint the detail panel scrolls into view with a "Back to list" button; the after-photo field opens the rear camera (`capture="environment"`).

## Not verified
* Anything that needs a live Sarvam key, a real Langfuse project, PostgreSQL, or a GitHub CI run.
* Installing the app was tested by simulating the browser's install event, not on a real phone.
* v11's "Not done" list is unchanged: Telegram/web-push delivery, staff 2FA, encryption of sensitive fields at rest, erasure/retention rules.
