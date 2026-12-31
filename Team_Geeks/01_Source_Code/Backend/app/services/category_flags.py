"""Category Master flag lookups (`sensitive`, `identity_hiding`).

Reads flags from the `categories` table (Category Master) when a DB session is
available, falling back to `data/grievance_category_master.csv` when called
without a session. Avoids hardcoded category ID sets.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from typing import Dict, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Category


@lru_cache(maxsize=1)
def _csv_flags() -> Dict[str, Tuple[bool, bool, str]]:
    out: Dict[str, Tuple[bool, bool, str]] = {}
    csv_path = settings.DATA_DIR / "grievance_category_master.csv"
    if not csv_path.exists():
        return out
    try:
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                cid = (row.get("category_id") or "").strip()
                if not cid:
                    continue
                sens = (row.get("sensitive") or "").strip().lower() in ("true", "1", "yes")
                hid = (row.get("identity_hiding") or "").strip().lower() in ("true", "1", "yes")
                prio = (row.get("default_priority") or "HIGH").strip().upper()
                out[cid] = (sens, hid, prio)
    except OSError:
        return {}
    return out


def master_available(db: Optional[Session] = None, category: Optional[Category] = None) -> bool:
    """True if Category Master rows can be read from DB or CSV."""
    if db is not None:
        try:
            if db.query(Category.category_id).first() is not None:
                return True
        except Exception:
            pass
    return len(_csv_flags()) > 0


def category_known(
    category_id: Optional[str],
    db: Optional[Session] = None,
    category: Optional[Category] = None,
) -> bool:
    """True if `category_id` exists in Category Master."""
    if category is not None:
        return True
    if not category_id:
        return False
    if db is not None:
        try:
            if db.get(Category, category_id) is not None:
                return True
        except Exception:
            pass
    return category_id in _csv_flags()


def category_flags_for(
    category_id: Optional[str],
    db: Optional[Session] = None,
    category: Optional[Category] = None,
) -> Tuple[bool, bool]:
    """Return `(sensitive, identity_hiding)` from Category Master."""
    if category is not None:
        return bool(category.sensitive), bool(category.identity_hiding)
    if not category_id:
        return False, False
    if db is not None:
        row = db.get(Category, category_id)
        if row is not None:
            return bool(row.sensitive), bool(row.identity_hiding)
    flags = _csv_flags().get(category_id)
    if flags is not None:
        return flags[0], flags[1]
    return False, False


def sensitive_category_ids(db: Optional[Session] = None, include_identity_hiding: bool = True) -> Set[str]:
    """Return all category IDs flagged `sensitive` (and optionally `identity_hiding`) in Category Master."""
    if db is not None:
        rows = db.query(Category).all()
        if rows:
            return {
                r.category_id
                for r in rows
                if r.sensitive or (include_identity_hiding and r.identity_hiding)
            }
    return {
        cid
        for cid, (sens, hid, _prio) in _csv_flags().items()
        if sens or (include_identity_hiding and hid)
    }


def is_sensitive_category(
    category_id: Optional[str],
    db: Optional[Session] = None,
    category: Optional[Category] = None,
) -> bool:
    """True when Category Master marks the category as sensitive or identity_hiding."""
    sens, hid = category_flags_for(category_id, db=db, category=category)
    return sens or hid
