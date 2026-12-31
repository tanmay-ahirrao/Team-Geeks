# Part C: agent ports wired to v21

## Result
- The ports of case_manager, verifier, incident, copilot, insight and sentinel are wired at start-up
  (`loader.install` calls `wiring.wire()`), except `merge_incidents` (no such service).
- No flag changed. All agents are still off; copilot and insight routes return 404.
- Only `app/agents/` (not `duplicate/`) and `tests/agents/` changed.

## Files
| File | Change |
|---|---|
| `app/agents/wiring.py` | new: wires the six tracks; never replaces a port already configured |
| `app/agents/adapter_common.py`, `adapter_web.py` | new: shared sensitive-case check; sign-in, DB session, context |
| `app/agents/<track>/adapter.py` (6) | new: one per track |
| `app/agents/loader.py` | calls `wiring.wire()` |
| `app/agents/copilot/tools.py` | bug fix: summary raised TypeError on a due date in the real runtime |
| `tests/agents/wiring/test_wiring.py` | new: 22 tests on a real DB, runtime, approvals and routes |

## Behaviour choices (please check)
- **Sensitive cases:** copilot answers 404 (its confidential template is now unreachable); verifier and sentinel
  refuse; incident drops them from groups; insight leaves them out of every figure, so its totals are lower than
  the dashboard's. Case manager only runs the existing escalation ladder on them.
- **Escalate to supervisor** only once overdue, because the service writes "SLA breached" and notifies the citizen.
- **Officer notes** are staff-only history rows. Refused on disputed cases (a row there counts as another dispute).
- **Verifier flag** uses the existing `CONFLICT` review flag ("Evidence disagrees").
- **Reopen** (after approval) sets `IN_PROGRESS`, not `DISPUTED_REOPENED`: the citizen disputed nothing.
- **Closure messages** only for officer-confirmed groups.
- **Direct table writes** where no service exists: reopen, sentinel verdict change, work order `NEEDS_REVIEW`
  (a new status value).

## Needs a change outside app/agents (not made)
1. **Officer UI:** `staff.html` does not load `copilot.js` or `insight.js`, and `StaffPlugins` is not defined, so those
   panels do not appear. When added, they must also send the Bearer token (they send cookies only).
2. **Verifier has little evidence.** Resolution photo position and photo labels are not stored, so `CONSISTENT` is
   unreachable. The upload route already rejects a copied photo, so `SUSPICIOUS` will be rare.
3. **Verifier reminder** will practically never send: the agent runs soon after resolution, before the reminder is
   due. The existing ladder still sends it. A delayed event would fix this.
4. **Incident merge:** no merge service in `services/clustering.py`. Also, the L2 queue needs a case reference and
   `incident.changed` has none, so a merge proposal would still fail.
5. **Incident closure:** a group confirmed after its case.resolved events gets no closure draft.
6. **Sentinel timing:** `case.created` can run before triage sets a verdict; it is skipped and not retried.
7. **Digest email:** `notifications.grievance_id` is required, so the digest cannot use the outbox. It is sent
   directly. **With no `SMTP_HOST`/`SMTP_FROM` it is only logged, yet recorded as sent.**
8. **Reopen service:** move the adapter's logic into `services/`.
9. **Existing issue, `services/autonomy.py`:** ladder notes on a disputed case add a `DISPUTED_REOPENED` history
   row, so the citizen's next dispute is treated as a repeat. Agent nudges use the same service.
10. **Docs:** `docs/agents/*.md` still say "not wired".

## Known limits inside app/agents (not changed)
- Copilot, insight, incident and sentinel charge the model budget twice per call. Worked around for copilot and
  insight; the sentinel red team still gets 1 paraphrase a night instead of 3.
- Agent history rows restart the `case.stale` clock.
- Live model, SMTP and PostgreSQL were not tested.

## Tests
| Run | Passed | Skipped | Failed |
|---|---|---|---|
| Before | 2837 | 98 | 0 |
| After | 2859 | 98 | 0 |

Run in three parts (agents; security + test_a–k; test_l–z) because of a 5-minute command limit. Agents were also
run in one process with each other part. Real-runtime contract suite (`AGENTS_CONFORMANCE=real`): 16 passed, 1 skipped.
