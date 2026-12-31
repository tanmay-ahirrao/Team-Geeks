"""Fill the sentiment of complaints saved before v40.7. Local rules only; dry run unless --apply.

    python scripts/backfill_sentiment.py            # show how many would change
    python scripts/backfill_sentiment.py --apply

Only the sentiment column is written; updated_at is kept.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import update                      # noqa: E402

from app.db.models import Grievance                # noqa: E402
from app.db.session import SessionLocal            # noqa: E402
from app.services import sentiment                 # noqa: E402


def backfill(db, apply: bool = False) -> Counter:
    changed: Counter = Counter()
    rows = db.query(Grievance.id, Grievance.raw_text, Grievance.sentiment, Grievance.updated_at).all()
    for row_id, text, old, updated_at in rows:
        new = sentiment.detect(text)
        if new == (old or "NEUTRAL"):
            continue
        changed[new] += 1
        if apply:
            db.execute(update(Grievance).where(Grievance.id == row_id).values(sentiment=new, updated_at=updated_at))
    if apply:
        db.commit()
    return changed


if __name__ == "__main__":
    session = SessionLocal()
    try:
        done = "--apply" in sys.argv[1:]
        print("updated" if done else "would update (dry run)", dict(backfill(session, done)))
    finally:
        session.close()
