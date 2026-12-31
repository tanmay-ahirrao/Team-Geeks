# v14 = v13 + demo console, area notices, accessibility toggles, encryption at rest

Already in v13 and NOT repeated: staff two-step login with an email one-time code (`STAFF_EMAIL_2FA`, off by default), consent,
quality tab, ratings, hotspot/equity map, CSV exports.

| Feature | What it does | Where |
|---|---|---|
| **Demo console** (admin) | One click files the three required judging scenarios through the real API as a dedicated demo citizen (`demo_judge`, nobody can log in to it): routine (auto-handled), sensitive (held for a human), duplicate pair (suggested group). Shows verdicts and trace links. Pressing Load twice never duplicates. **Reset removes only the demo citizen's cases** and what hangs off them; real complaints are never touched. | `app/api/extras.py`, staff tab "Demo console" |
| **Area notices** | Admin publishes a notice (title and message in Marathi, Hindi, English; optional taluka / locality / category; optional start and end time). Citizens see matching active notices on the Home screen in their own language. Public read-only endpoint `GET /api/announcements`. | `app/api/extras.py`, staff tab "Notices", citizen Home card |
| **Accessibility** | Settings has "Large text" and "High contrast" switches (keyboard and screen-reader labelled, translated, remembered in the browser). | citizen page |
| **Encryption at rest** | Complaint text (`raw_text`, `normalized_text`) is stored as `enc:v1:<Fernet token>` and decrypted transparently. Key = `DATA_ENCRYPTION_KEY` (several keys allowed, so keys can be rotated); if unset a key is derived from `SECRET_KEY` (development only). Old plaintext rows still read. A wrong key shows a placeholder instead of crashing. Staff free-text search now matches in Python on decrypted text (up to 2,000 recent matching rows). | `app/core/crypto.py`, `models.py`, `endpoints.py` |

## Operational notes
- **Production:** set `DATA_ENCRYPTION_KEY` (see `.env.example`) and keep it separate from `SECRET_KEY`. If the key is lost, stored complaint text cannot be recovered. If you rely on the derived key, rotating `SECRET_KEY` makes old complaints unreadable.
- Encryption protects the database file and backups; anyone with the running app and its key can still read complaints, as intended.
- Large-text mode uses CSS `zoom` (supported by Chrome, Edge, Safari and Firefox 126+).
- Draft field for AI confidence is `category_confidence` (the demo console uses it).

## Verified
- `python -m pytest tests -q`: all tests pass (403 from v13 + 10 new in `tests/test_v14_extras.py`: ciphertext in the database, API still readable, plaintext legacy rows, wrong key, key rotation, staff search, notice lifecycle / expiry / validation / permissions, demo console permissions / load / idempotence / reset / real data untouched, routine scenario auto-handled, duplicate group suggested).
- Real browser (headless Chromium): notice card in Marathi and English, switches change page classes and persist after reload, no sideways scrolling, no console errors; staff Notices and Demo console tabs work.

## Not verified / not done
- Not run against PostgreSQL; encryption and the demo reset use portable SQLAlchemy but were only run on SQLite.
- Real Sarvam and Langfuse calls (no keys here): trace links in the demo console show "none" until Langfuse is configured.
- Not added: a printable acknowledgement slip, offline complaint queue, officer workload view, authenticator-app (TOTP) login.
