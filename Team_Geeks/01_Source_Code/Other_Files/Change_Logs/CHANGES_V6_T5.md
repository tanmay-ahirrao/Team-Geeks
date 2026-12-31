# v6 Track 5: proof, verification and closure

**Not tested.** No tests were run (new or old) and the app was not started, at the owner's request.
Only Python and JavaScript parse checks. No new tests were written. No database migration.
This is PRD v6 Track 5; `CHANGES_T5.md` is an older, different T5.

## Changed
- Juniors are notified when a worker submits proof; seniors after 24 hours unverified, and on a second send-back.
- Seniors can now verify and send back. The case screen shows before and after photos side by side.
- Juniors can no longer set RESOLVED directly. Senior or admin can, only with a written reason.
- Confirm and dispute are open for 7 days; the worker process then moves the case to CLOSED.
- CLOSED counts as done in analytics, exports and the citizen and staff screens.
- Already in place from earlier work: start, photo and note, photo checks, send back with the same deadline.

## Behaviour to expect
- On the first worker run after upgrade, every case resolved more than 7 days ago becomes CLOSED, and each
  such citizen gets a notification. Back up first.
- Sensitive cases have no field worker, so only a senior or admin can resolve them.
- Older tests where an officer resolves directly, or without a note, are expected to fail.
  Route lists in `tests/v6_t2_routes.txt` and `tests/security/route_matrix.py` were not updated.

## Limits
- Information answers resolved automatically (`action_agent.py`) still skip verification.
- A senior with two departments on one case still acts on the first task only.
- New Hindi and Marathi messages need review by a native speaker.
