# v6 Track 10: SLA, urgency and worker flags

**Not tested.** No tests, syntax checks or app start, at the owner's request.
This is PRD v6 Track 10; `CHANGES_T10.md` is an older, different T10. Built on v6 T12.

## Upgrade
Back up, then `alembic upgrade head` (applies `f2a9c5d8b317`). The worker process must be running for timers.

## Changed
- No deadline can pass 14 days from filing. Manual overrides past that, or in the past, are refused; other
  writers are capped. The 15-day category (C014) is now 14.
- Timers at 50%, 75%, missed, 24 h and 48 h overdue. Each fires once per deadline; a new deadline restarts them.
- Urgency goes up one level at 75% and at the miss (once per complaint each). "Highest" is L5, because L6 is
  reserved for a verified threat to life.
- 24 h overdue moves ownership to the senior without changing the state.
- Worker flags, with a tab for senior and admin to clear them with a reason. Not shown to citizens.
- Staff see days used, days left and possible extension on the complaint and on deadline requests.
- Complaints already overdue at upgrade get no 50%, 75% or missed actions, so no worker is flagged for them.
  The 24 h and 48 h steps still run for them.

## Limits
- Timers use the complaint's deadline, not each department task's.
- The older autonomy agent and escalation timers are unchanged; if switched on they can alert as well.
- New screen text is English only.
- No new tests. Older tests that expect a deadline beyond 14 days or a 15-day category are expected to fail.
  `tests/v6_t2_routes.txt` and `tests/security/route_matrix.py` do not list the two new routes.
