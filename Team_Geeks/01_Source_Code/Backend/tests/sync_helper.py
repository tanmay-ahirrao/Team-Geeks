"""Test-only wrapper that delegates queued grievance processing to the shared worker pipeline."""
from __future__ import annotations

from typing import Any, Dict, Optional

from app.db.models import Grievance, Job
from app.db.session import SessionLocal
from app.services.grievance_processor import process_complaint


def process_submitted(
    submit_json: Dict[str, Any],
    *,
    category_id: Optional[str] = None,
    is_recurring: bool = False,
    raw_photo_bytes: Optional[bytes] = None,
    join_handle: Optional[str] = None,
) -> Dict[str, Any]:
    ref_no = submit_json["reference_no"]
    db = SessionLocal()
    try:
        g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
        assert g is not None, f"Missing grievance {ref_no}"
        res = process_complaint(
            db,
            g,
            category_id=category_id,
            is_recurring=is_recurring,
            join_handle=join_handle,
            raw_photo_bytes=raw_photo_bytes,
        )
        job = db.query(Job).filter(Job.complaint_id == ref_no, Job.type == "process_complaint").first()
        if job is not None:
            job.status = "done"
            db.commit()
        return res
    finally:
        db.close()
