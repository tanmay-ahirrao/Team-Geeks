"""Import one policy folder while the app runs (Track T5).

    python scripts/import_policy.py path/to/V2 --dry-run
    python scripts/import_policy.py path/to/V2

Reads only the four policy files. policy_cases.csv is never opened. Needs POLICY_VERSIONS_ENABLED=true.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import policy_store  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate and activate a policy snapshot folder.")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--version", help="version label (default: the folder name)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not settings.POLICY_VERSIONS_ENABLED:
        print("POLICY_VERSIONS_ENABLED is off; nothing was done.")
        return 2
    files = {n: (args.folder / f"{n}.csv").read_bytes() for n in policy_store.FILES
             if (args.folder / f"{n}.csv").is_file()}
    db = SessionLocal()
    try:
        result = policy_store.import_snapshot(db, files, args.version or args.folder.resolve().name,
                                              "cli-admin", dry_run=args.dry_run)
    except policy_store.PolicyError as exc:
        print(json.dumps({"status": "rejected", "errors": exc.errors}, indent=2))
        return 1
    finally:
        db.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
