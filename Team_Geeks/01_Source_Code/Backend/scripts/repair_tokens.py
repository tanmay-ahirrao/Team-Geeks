"""Fix tokens whose department code no longer matches the ticket's department (left stale by older re-routes).

    python -m scripts.repair_tokens            # report only
    python -m scripts.repair_tokens --apply    # fix and write audit rows
"""
import sys

from app.db.session import SessionLocal
from app.services.token_service import find_token_department_mismatches, repair_token_departments


def main(apply: bool) -> None:
    with SessionLocal() as db:
        bad = find_token_department_mismatches(db)
        print(f"{len(bad)} ticket(s) with a token department that does not match their department")
        for g in bad[:50]:
            print(f"  {g.reference_no}: dept {g.department_id}  token {g.incident_token}")
        if apply and bad:
            print(f"fixed {repair_token_departments(db)} ticket(s)")
        elif bad:
            print("run again with --apply to fix them")


if __name__ == "__main__":
    main("--apply" in sys.argv)
