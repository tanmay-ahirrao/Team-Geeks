import pytest
from fastapi import HTTPException

from app.services import lifecycle


@pytest.mark.parametrize("status,worker,stage", [
    ("RECEIVED", None, "ROUTED"), ("DISPATCHED", "ASSIGNED", "ASSIGNED"), ("TRIAGED", "SENT_BACK", "ASSIGNED"),
    ("TRIAGED", "STARTED", "IN_PROGRESS"), ("IN_PROGRESS", None, "IN_PROGRESS"), ("ESCALATED", None, "ROUTED"),
    ("IN_PROGRESS", "DONE", "AWAITING_VERIFICATION"), ("SENSITIVE_HOLD", "DONE", "NEEDS_ATTENTION"),
    ("DISPUTED_REOPENED", "DONE", "ESCALATED_REVIEW"), ("RESOLVED", "DONE", "RESOLVED"),
    ("CITIZEN_SATISFIED", None, "CLOSED"),
])
def test_stage(status, worker, stage):
    assert lifecycle.stage_of(status, worker) == stage


@pytest.mark.parametrize("old,new", [("CITIZEN_SATISFIED", "IN_PROGRESS"), ("CLOSED", "RESOLVED"),
                                     ("IN_PROGRESS", "CITIZEN_SATISFIED"), ("TRIAGED", "DISPUTED_REOPENED")])
def test_illegal_moves_refused(old, new):
    with pytest.raises(HTTPException):
        lifecycle.check(old, new)
