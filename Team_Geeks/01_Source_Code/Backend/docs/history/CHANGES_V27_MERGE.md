# v27: urgency Tracks A to E merged with location Tracks 1 and 2, department permissions and demo-password fixes

Two lines of work were joined: **urgency** (assessor, duplicate and reviewer agents, ranked queue, officer dashboard,
evaluation) and **security and location** (department permissions, demo passwords, stricter recurrence, location capture,
place matching, officer location map, field test).

## Decisions made while merging
| Where the two disagreed | Result |
|---|---|
| A match raised urgency at once (urgency line) or waited for an officer (location line) | **Waits for an officer**, for engine, agent and citizen-join matches. Confirming raises each report once, never past an officer's lowering (`raise_once`). Rejecting clears the pending raise. |
| Area names decided "same place" (duplicate agent) or coordinates did (location line) | **Coordinates first**, then area names (`app/agents/duplicate/place.py`). |
| Runs feed: two different department filters | The **department-permission version** (`staff_scope`): runs with no case are admin only, secondary departments included, references redacted. |
| Officers with no department: 404 in some new routes | **403 everywhere**, like the rest of the staff routes. |
| New duplicate-agent view showed other departments' members and quotes | Now shows only the officer's own cases and quotes. |
| Reviewer: two versions | The urgency line's final Track C version (`rules.py`, `tools.py`, reason codes `LOW_CONF` and so on). |

## Tests changed on purpose
- `test_no_second_escalation_after_clustering`, `test_report_already_counted_is_not_raised_twice`: a match no longer raises until confirmed.
- `test_track_e.py`: officers without a department get 403; runs with no case are admin only.
- `test_department_leaks.py`: turns on the duplicate-agent and queue flags so the route sweep reaches those routes.
- New: `test_positions_decide_the_place_before_area_names`.

## Still true
- Agents and the queue are off by default; flags are in `.env.example`.
- Not measured: real GPS accuracy, live Sarvam scoring, urgency accuracy against the 50 draft labels.
- Not run here: `scripts/ui_check.py`, `scripts/ui_check_officer_map.py` (need Playwright) and the PostgreSQL job.
