# v6 Track 11: escalation and revisit

**Not tested.** No tests, syntax checks or app start, at the owner's request.
This is PRD v6 Track 11; `CHANGES_T11.md` is an older, different T11. Built on v6 T10 and T12.

## Upgrade
Back up, then `alembic upgrade head` (applies `a3d7e1f4c926`). The worker process must be running.

## Changed
- A citizen can escalate only a resolved complaint, within 7 days and before confirming, with an optional photo.
- The first escalation goes to the senior, the second to the admin, and there is no third.
- Stored status for the review is `DISPUTED_REOPENED`. It stays until the complaint is resolved or rejected.
- 3-day review deadline, separate from the 14-day limit. A missed senior review moves to the admin.
  T10 timers skip complaints under review.
- While under review a junior can view but not act.
- New "Escalations" tab for senior and admin: read, resolve with a reason, or reject with a reason the citizen sees.
- The manual staff "Escalate" button is gone and the status API refuses `ESCALATED`.
- A dispute no longer calls the older escalation-level ladder.
- Citizen app cache version raised to 27.10.

## Limits
- The existing auto-reassignment of the worker on a reopened complaint is unchanged; the senior can change it
  in Field Work, where proof is verified.
- The escalation photo has no dedicated preview in the Escalations tab.
- The older React app in `frontend/` is unchanged.
- Complaints already reopened before this upgrade have no review record.
- No new tests. Older tests that set `ESCALATED` by hand, dispute a third time, expect the old escalation
  ladder, or let a junior act on a disputed complaint are expected to fail. `tests/v6_t2_routes.txt` and
  `tests/security/route_matrix.py` do not list the new routes.
