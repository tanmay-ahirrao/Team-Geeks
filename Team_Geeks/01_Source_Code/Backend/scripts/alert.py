"""Send one plain email with the app's own SMTP settings. Used by the monitor and to test delivery.

    python -m scripts.alert "message" [address]        # address defaults to ALERT_EMAIL"""
import sys

from app.core.config import settings
from app.services.notifications import SmtpProvider


def main(argv: list) -> int:
    to = argv[1] if len(argv) > 1 else settings.ALERT_EMAIL
    if not argv or not to:
        print("Usage: python -m scripts.alert \"message\" [address]")
        return 2
    ok = SmtpProvider().send(to, "Shikayat Sarathi alert", argv[0])
    print("Sent." if ok else "NOT sent: check SMTP_HOST, SMTP_FROM, SMTP_USER and SMTP_PASSWORD.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
