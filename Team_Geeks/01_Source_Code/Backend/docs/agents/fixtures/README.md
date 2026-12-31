# Agent Activity fixtures (Track J)

`runs.json` and `runs_empty.json` are hand-written sample data in the Appendix A `RunRecord` shape. **None of it came from a real run**; the `live` and `fixed` values only exercise the UI, which labels them "sample".

The envelope `{runs, pending_events, fixture}` and the optional per-run `scripted` flag are additions for this UI. A bare `RunRecord[]` also works.

## Not wired
- **Runs endpoint:** the PRD names none. Set `AGENT_ACTIVITY_CONFIG.runsUrl`.
- **Undo endpoint:** none in the contract. Set `AGENT_ACTIVITY_CONFIG.undo`; until then the button is disabled.
- **Approvals tab link:** set `AGENT_ACTIVITY_CONFIG.openApprovals`.
- **Auth:** pass `AGENT_ACTIVITY_CONFIG.fetch` if the staff API needs headers.
- **Day-0 hook:** pending. The file assumes `StaffPlugins.register({... render(el)})`. The case widget is exposed as `AgentActivity.caseWidget(ref, el)`; the hook or case panel must call it. The same timeline already opens inside the tab.
- **Role names** `officer` and `admin` are assumed; check them against v21.
