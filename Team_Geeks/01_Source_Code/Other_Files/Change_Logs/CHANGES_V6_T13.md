# v6 Track 13: dashboards and notifications

**Not tested.** No tests (new or old) were run and the app was not started, at the owner's request.
Only syntax checks. This is PRD v6 Track 13; `CHANGES_T13.md` is an older, different T13.

## Upgrade
Back up, then `alembic upgrade head` (applies `c7f1a9d3e615`: `notifications.read_at`).

## Added
- "My work" first screen for junior, senior and admin. Senior can filter by junior and department.
- "Notifications" tab with unread count (checked every minute).
- Admin: account tree, search, and "Correct a complaint" (department, owner, worker, state, urgency, deadline;
  reason required; close as invalid instead of delete).
- Officer notifications for: worker assigned, resolved, merge and unmerge, request withdrawn, worker flag raised
  and cleared, department removed.
- Every staff tab shows loading, and an error with Retry.
- `tests/test_v6_t13.py` (not run).

## Fixed (found while reading the code)
- Removing a second department (T8) and rejecting an escalation (T11) imported `notify_status_change` from the
  wrong module, so both would have failed. Fixed in `two_department.py` and `appeals.py`.

## Limits
- Workers have no inbox screen.
- "Close as invalid" uses status CLOSED, marked in history and audit log; the citizen gets no message.
- A senior opens a case from the dashboard as read-only details.
- New screen text is English only.
- `tests/v6_t2_routes.txt` and `tests/security/route_matrix.py` do not list the new routes.
