# v6 Track 4: worker assignment

**Not tested.** No tests were run (new or old), at the owner's request. Only Python and JavaScript syntax checks.
This is PRD v6 Track 4; `CHANGES_T4.md` is an older, different T4.

## Upgrade
Back up, then `alembic upgrade head` (new revision `b7e2d4f9c615`, three added columns on `field_tasks`).
A database made by starting the app without Alembic needs `alembic stamp a6d1c3e8b502` first (only if it is
already at that schema).

## Changed
- Assignment: fewest open jobs, then assigned least recently. Manual choices are marked MANUAL and kept
  unless the worker becomes unavailable or the department changes.
- Fixed: a job closed because no other worker was free was never assigned again. It is now UNASSIGNED and retried.
- Workers can report "cannot complete" (status RETURNED, deadline unchanged).
- Officers see open and overdue counts and the assignment history. A stale screen gets 409.
- Seniors can use the case field panel, assign and the field board, within their group.
- In-app notification records for "no worker" and "cannot complete".

## Limits
- No screen lists notifications yet (Track 13).
- `seen` is optional on the assign API, so older callers are not checked against a stale screen.
- Seniors cannot approve or send back work yet (Track 5); those buttons are hidden for them.
- Task mode: a senior with two departments on one case acts on the first task only.
- Jobs already stuck as CLOSED from the old behaviour are not revived; assign them by hand.
- New Hindi and Marathi strings need review by a native speaker.
- Depends on Tracks 2 and 3, which their own notes mark as partial.

## Tests written, not run
`tests/test_v6_t4_assignment.py`. `tests/v6_t2_routes.txt` and `tests/security/route_matrix.py` updated.
