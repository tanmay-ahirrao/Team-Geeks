# v6 Track 8: two-department complaints

**Not tested.** No tests were run (new or old) and the app was not started, at the owner's request.
Only parse checks. No new tests were written.
This is PRD v6 Track 8; `CHANGES_T8.md` is an older, different T8.

## Upgrade
Back up, then `alembic upgrade head` (applies `b4e8f2a6d137`).
**Flags:** `TASKS_AS_SOURCE_OF_TRUTH`, `MULTI_CATEGORY_ENABLED` and `TASK_ROUTING_ENABLED` now default to true.
A `.env` that sets them to false still wins, so change it, or this track does not work.

## Changed
- One task per department; the complaint's own department is primary. Other departments see status only
  (no other department's proof photos, deadline, work order or officer notes).
- Proof photos belong to a task. Verify, send back and assign work per task.
- Order of work and per-task deadline (14 days from filing at most): Approvals tab, senior and admin.
  A blocked task is not assigned, cannot be resolved and flags no worker.
- A junior can request another department from the complaint; a senior or admin can add or remove directly.
- "Waiting for <department>" shows in the queue and on the complaint.
- A clear second department is added at filing; a doubtful one becomes a request for the senior.
- A department's own earlier deadline now flags its worker.
- Escalation reopens every department's task; a senior or admin decision that resolves the whole case closes them.
- Re-routing onto a department that already has a task no longer makes a second one.
- Removed the second, identical copy of the task routes in `endpoints.py`.

## Limits
- The second department's junior cannot request a department change for the complaint.
- A junior does not see notes by seniors or admins on a two-department case, only that an entry exists.
- "Clear" means confidence 0.45 or more and at least two matching problem words. These values are a choice,
  not measured.
- The citizen app has no new "waiting for the other department" wording.
- New screen text is English only.
- Older tests that rely on the three flags being off, or on the old detector behaviour, are expected to fail.
  `tests/v6_t2_routes.txt` and `tests/security/route_matrix.py` do not list the three new routes.
