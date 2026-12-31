"""Send one real test email through your SMTP settings, to check them before turning on staff 2FA.

    set EMAIL_BACKEND=smtp SMTP_HOST=smtp.gmail.com SMTP_PORT=587 SMTP_USER=you@gmail.com SMTP_PASSWORD=<app password> ^
        EMAIL_FROM="Shikayat Sarathi <you@gmail.com>"          (PowerShell: $env:EMAIL_BACKEND="smtp"; ...)
    python scripts/send_test_email.py someone@example.com

Prints OK or a short reason. It never prints the password. The code in the message is a dummy (000000)."""
import sys

from app.core.config import settings
from app.services import email_sender

if len(sys.argv) != 2:
    sys.exit("usage: python scripts/send_test_email.py recipient@example.com")
try:
    to = email_sender.normalize_email(sys.argv[1])
except ValueError:
    sys.exit("That does not look like an email address.")
if (settings.EMAIL_BACKEND or "").lower() != "smtp":
    sys.exit("Set EMAIL_BACKEND=smtp first (it is '%s')." % settings.EMAIL_BACKEND)
missing = [k for k in ("SMTP_HOST", "EMAIL_FROM") if not getattr(settings, k)]
if missing:
    sys.exit("Missing settings: " + ", ".join(missing))
try:
    email_sender.send_code(to, "000000", "en")
except email_sender.EmailSendError as e:
    sys.exit(f"FAILED ({e}). Check host, port, SMTP_SECURITY (starttls for 587, ssl for 465), user and app password.")
print(f"OK: test message sent to {email_sender.mask(to)} via {settings.SMTP_HOST}:{settings.SMTP_PORT}. Check the inbox and the spam folder.")
