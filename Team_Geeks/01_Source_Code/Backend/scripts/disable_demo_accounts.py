"""Disable every account that still has a published demo password.

    python -m scripts.disable_demo_accounts          # uses DATABASE_URL from the environment / .env

Safe to run repeatedly. Prints usernames only. Does nothing while DEMO_MODE=true in ENV=dev.
"""
from app.core.demo import demo_mode
from app.db.session import SessionLocal
from app.services.demo_repair import disable_demo_accounts


def main() -> int:
    if demo_mode():
        print("DEMO_MODE is on in a dev environment: nothing changed.")
        return 0
    db = SessionLocal()
    try:
        hit = disable_demo_accounts(db)
    finally:
        db.close()
    print(f"Disabled {len(hit)} account(s)." + (" " + ", ".join(hit) if hit else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
