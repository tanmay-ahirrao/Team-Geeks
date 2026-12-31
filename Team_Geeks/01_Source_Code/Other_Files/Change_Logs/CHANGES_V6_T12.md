# v6 Track 12: needs attention

**Not tested.** No tests, syntax checks or app start, at the owner's request.
This is PRD v6 Track 12; `CHANGES_T12.md` is an older, different T12. Built on v6 T7.

## Upgrade
Back up, then `alembic upgrade head` (applies `e1c4a7b9d206`).

## Changed
- New flags: Sensitive, Unclassified (no department, or confidence below 0.45), Bouncing (2+ moves, or a
  second transfer request after a rejection). One row per complaint and type.
- New "Needs attention" tab for senior and admin, sensitive first. Clearing needs a department, an owner and a note.
- A junior sees a sensitive complaint only after a senior or admin makes them its owner. A move ends that.
- A junior does not see an unclassified complaint until it is classified.
- A bouncing complaint refuses further junior transfer requests until the flag is cleared.
- Admins are notified when a flag is raised and once more after 24 hours.
- Opening a confidential case now needs a reason by default (`SENSITIVE_ACCESS_REASON_REQUIRED=true`), and
  includes category-sensitive cases. The staff list no longer shows their text.
- The assessor view now uses the same visibility rule as the rest of the app.
- Emergency and self-harm guidance for citizens is unchanged.

## Limits
- "Classify" sets the department only, not the category.
- If your `.env` sets `SENSITIVE_ACCESS_REASON_REQUIRED=false`, it still wins.
- Viewing evidence photos is not added to the access log.
- New screen text is English only.
- No new tests. Older tests where a junior opens a sensitive case, where staff open one without a reason,
  or that read its text from the list are expected to fail. `tests/v6_t2_routes.txt` and
  `tests/security/route_matrix.py` do not list the two new routes.
