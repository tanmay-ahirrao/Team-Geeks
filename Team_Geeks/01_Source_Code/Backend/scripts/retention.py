"""Erase personal data from closed cases older than RETENTION_DAYS. Shows the count unless --apply is given.

--repair runs erasure again on cases that are already erased, to remove what an earlier version left behind.
It works whether or not RETENTION_DAYS is set."""
import sys

from app.core.config import settings
from app.db.models import AuditLog
from app.db.session import SessionLocal
from app.services.erasure import erase_cases, erased_refs, expired_refs, purge_old_codes


def repair(apply: bool) -> int:
    db = SessionLocal()
    try:
        refs = erased_refs(db)
        if not apply:
            print(f"{len(refs)} cases were erased earlier. Add --apply to clean them again.")
            return 0
        erase_cases(db, refs)
        if refs:
            db.add(AuditLog(actor="SYSTEM", tool_action="erasure_repair", affected_record="cases",
                            summary=f"{len(refs)} erased cases cleaned again."))
        db.commit()
        print(f"Cleaned {len(refs)} erased cases.")
        return 0
    finally:
        db.close()


def main(argv: list) -> int:
    if "--repair" in argv:
        return repair("--apply" in argv)
    if settings.RETENTION_DAYS <= 0:
        print("RETENTION_DAYS is not set; nothing is erased.")
        return 0
    db = SessionLocal()
    try:
        refs = expired_refs(db, settings.RETENTION_DAYS)
        if "--apply" not in argv:
            print(f"{len(refs)} closed cases are older than {settings.RETENTION_DAYS} days. Add --apply to erase.")
            print(f"{purge_old_codes(db, settings.RETENTION_DAYS, False)} old sign-in codes would be deleted.")
            return 0
        erase_cases(db, refs)
        codes = purge_old_codes(db, settings.RETENTION_DAYS, True)
        if refs:
            db.add(AuditLog(actor="SYSTEM", tool_action="retention_erasure", affected_record="cases",
                            summary=f"{len(refs)} closed cases erased after {settings.RETENTION_DAYS} days."))
        db.commit()
        print(f"Erased personal data from {len(refs)} cases and deleted {codes} old sign-in codes.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
