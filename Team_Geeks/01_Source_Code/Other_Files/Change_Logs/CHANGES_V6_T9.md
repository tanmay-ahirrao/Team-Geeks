# v6 Track 9: duplicate merge and undo

**Not tested.** No tests, syntax checks or app start, at the owner's request. No database migration.
This is PRD v6 Track 9; `CHANGES_T9.md` is an older, different T9.

## Changed
- app/services/merge_undo.py (new): senior merge list, undo of one member or the whole group.
- app/api/endpoints.py: `GET /merges`, `POST /incidents/{id}/undo` (senior and admin, reason required).
- Juniors can no longer remove an already merged complaint.
- A junior cannot merge into a group that reaches outside their departments (suggestion and AI paths too).
- app/static/staff_app.js: "Merges to review" on the Duplicates tab, with who, when and similarity.

## Behaviour
- Merging never changed owner, state, deadline or worker, so undo leaves them as they are now.
- If the parent is resolved, a removed member resolved after the merge goes back to IN_PROGRESS.
- A removed pair is not suggested again (same as Reject).

## Limits
- Urgency raised by a merge is not lowered; the case is flagged for an officer (existing rule). This differs
  from the PRD "data as before" line.
- CLOSED members are not reopened; the screen names them.
- The parent itself cannot be removed; undo the whole group.
- No new tests. Permission route lists in `tests/` were not updated, so they may fail for the two new routes.
- New screen text is English only.
