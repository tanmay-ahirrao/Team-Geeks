# v11: safety evaluation, feedback loop, ratings, access log, consent, CI

New: `eval/` (safety sets + runner), `app/api/quality.py`, new tables (`officer_corrections`, `citizen_ratings`,
`sensitive_access_log`, `consents`; created automatically, no migration), `.github/workflows/ci.yml`,
`scripts/ui_check_quality.py`, staff "Quality & Privacy" tab, star rating and consent box on the citizen page.

Changed: `safety_guard.py` (patterns, de-obfuscation, `risk_cue` safety net), `endpoints.py` (hooks only: consent on submit,
correction records, access log, `my_rating`, repeat-dispute escalation, public satisfaction), citizen and staff pages.

Not done: Telegram/web-push delivery, staff 2FA, encryption of sensitive fields at rest, erasure/retention rules,
officer-labelled evaluation data, a run of CI on GitHub, PostgreSQL verification.
