# V6 Track 3: lifecycle and Resolved section (PARTIAL)

## Root cause of "Mark Resolved does nothing"
1. Task mode: the status update changed only the first task the user could see. For an admin on a two-department
   case that was always the same task, so the second was never resolved.
2. The queue had no tabs or default status filter, and its sort ignored resolution.
Found by reading the code. Neither was reproduced in a running app.

## Changed
- app/services/lifecycle.py (new): stage_of, tab filters, transition check.
- app/api/endpoints.py: acts on open tasks; returns waiting_for; `tab` filter and counts; Active order;
  resolver details; officer update, dispute and confirm are checked against legal moves.
- app/static/staff_app.js, staff_i18n.js: five tabs, resolution line, real status in the message.
- tests/test_v6_t3_lifecycle.py (new): stage and illegal-move tests. No old test edited.

## Tests
Before (reported by you): 3998 passed, 4 failed (order-dependent policy tests), 95 skipped.
After: NOT RUN (pytest and the app's dependencies are not available here). Only syntax checks passed.
No browser check.

## Not done
- Citizen timeline still uses its old six stages.
- transition() is not used by worker.py, grievance_processor.py, action_agent.py, policy_apply.py,
  api/quality.py, api/field.py or tasks.sync_complaint_closing.
- stage_of is used by tests only; the tabs use the matching SQL in tab_filters.
- No API tests for resolve, two departments, counts, dispute or confirm.
- Proof photo is noted, not displayed. "Waiting for" shows department IDs, only in the message after the action.
- New Hindi and Marathi strings NEED REVIEW.

## Notes
- A worker task takes priority over status IN_PROGRESS when deciding the stage.
- Auto-resolve (action_agent.py) sets RESOLVED with no officer; left unchanged.
