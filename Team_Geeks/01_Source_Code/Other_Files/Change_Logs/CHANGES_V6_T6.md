# v6 Track 6: approval workflow

**Not tested.** No tests, syntax checks or app start, at the owner's request.
This is PRD v6 Track 6; `CHANGES_T6.md` is an older, different T6.

## Upgrade
Back up, then `alembic upgrade head` (new revision `c6a1f0d2e8b4`, three columns on `approval_requests`).
This is required before starting the app.

## Changed
- app/services/approvals.py (new): request, decide, withdraw, outdated check, 24h and 48h reminders.
- Types: change department, change deadline (up or down, 14 days from filing at most), add second department.
- Only senior or admin can approve or reject. Reject needs a reason. A changed value can be approved.
- Juniors can no longer add, share, forward or cancel department tasks directly.
- Approvals tab: request form, old and new value, history, withdraw.

## Track 9 fix
Seniors were blocked from the merge review and undo by the allowed-route list in app/core/roles.py, and had
no tab for it. Both are fixed; seniors now have Merges and Approvals tabs.

## Limits
- Requests queued by the AI have no old value, so they are not checked for being outdated.
- "Wrong Dept" still suggests the target itself (Track 7 changes this).
- Reminders run only while the worker process is running.
- Worker reassignment after an approved department change relies on the existing field sweep.
- No new tests. Older tests where an officer approves, or rejects without a reason, are expected to fail,
  as may permission route lists in `tests/`.
- New screen text is English only.
