# Track E: Officer Copilot

**Flag:** `AGENT_COPILOT_ENABLED` (off). **Routes:** `POST /api/agents/copilot/{ref}/summary|draft-reply|next-steps`.

## What works (tested against stand-ins)
- Three L0 read-only tools. Summary is built from case fields; a model note is added only if its figures occur in the complaint.
- Draft: fixed template in en/hi/mr plus an optional model body. The body is rejected if it has any figure, listed number or promise word, a link, a wrong script or a false "resolved" claim.
- Next steps: fixed wording with timeline ids. The model only picks codes; unknown ids are dropped.
- Sensitive case: no model call. Model off: template and rule output.
- Nothing is sent to anyone.

## Not wired
All ports in `ports.py`: flags, sign-in, DB session, case loading with department scoping, timeline, platform context.
Until then the flag reads off and the routes return 404.

## Demo (after wiring)
Turn on the flags, open a case, press Summary, Draft reply and Next steps.

## Known limits
- Word lists are best effort and can miss a promise or reject a harmless sentence (which falls back to the template). Officers must read drafts.
- The panel assumes the Day-0 hook calls `StaffPlugins.caseWidget(ref, el)` and that plugins may wrap it; the PRD does not say how a plugin adds a case panel. It sends cookies only; set `StaffPlugins.fetch` if v21 needs an auth header.
- Contract v1.0 has no on-demand run entry, so these requests make no RunRecord unless Track A's `call_tool` records one.
- Marathi and Hindi text needs native review.
- `python -m pytest tests/agents/copilot` runs the 30 scripted cases in `eval/agents/copilot/cases.jsonl` (author-written).
