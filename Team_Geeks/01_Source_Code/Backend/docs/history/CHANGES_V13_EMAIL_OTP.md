# v13: email one-time codes (citizen email verification, staff login second step)

New: `app/services/email_sender.py`, `app/services/email_otp.py`, `app/api/otp.py`, tables `user_emails` and `email_otps`
(created automatically, no migration), `scripts/send_test_email.py`, `scripts/ui_check_otp.py`, `tests/test_email_otp.py` (36 tests).
Changed: `endpoints.py` (login second step, language on login, diagnostics `email_otp`), `security.py` (a half-finished login token is never a
session; prod refuses unsafe 2FA setups), `db/session.py` (ADMIN_EMAIL bootstrap), `config.py`, staff login page (code step), citizen Settings (Email row).
Defaults change nothing: `STAFF_EMAIL_2FA=off`.

Not done: password reset by email, citizen 2FA, TOTP/authenticator app, an admin screen for staff emails (use the API), recovery codes,
real SMTP delivery tested (needs your account: use `scripts/send_test_email.py`), a GitHub CI run.
