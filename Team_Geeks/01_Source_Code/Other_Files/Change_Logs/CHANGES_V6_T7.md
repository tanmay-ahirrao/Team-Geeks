# v6 Track 7: misrouting and re-routing

**Not tested.** No tests, syntax checks or app start, at the owner's request.
This is PRD v6 Track 7; `CHANGES_T7.md` is an older, different T7. Includes Tracks 6 and 9.

## Upgrade
Back up, then `alembic upgrade head` (applies `c6a1f0d2e8b4` and `d8b3e5a7c901`).

## Changed
- "Wrong Dept": the officer chooses the department and gives a reason; the system only suggests.
- A junior's transfer waits for the senior and is marked "Transfer pending" in the queue.
- On approval: tasks and token move, the field job goes to a worker of the new department, new officers are
  notified, `reroute_count` rises. The deadline does not restart.
- A receiving senior from another group can send a transfer back once, with a reason.
- A senior can take over a case (new `owner_user_id`), choosing the correct department.
- Old department sees one "moved to X" line with no complaint text.
- Every re-route request is stored as routing feedback.

## Limits
- Seniors have no case screen, so they take over from the Approvals tab and change the worker in Field Work.
  Resolving without a worker photo has no senior screen yet (the status API allows it with a reason).
- Transfers list covers the latest 200 moves approved through requests; admin direct re-routes are not listed.
- If no worker is free in the new department, the job stays unassigned and officers are notified.
- No new tests. Older tests that call "flag-wrong-dept" without a body are expected to fail, and permission
  route lists in `tests/` are not updated.
- New screen text is English only.
