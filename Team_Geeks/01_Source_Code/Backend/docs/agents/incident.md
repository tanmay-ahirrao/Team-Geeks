# Track D: Incident Agent

**Flag:** `AGENT_INCIDENT_ENABLED` (default off; the platform enforces it).

## What it does
- `incident.changed`: saves a brief (L0). Facts are computed by code. The model adds only a root-cause
  hypothesis, kept only if every citation is a real member, and may propose a merge (L2).
- `case.resolved`: when every visible member is `RESOLVED`, queues one fixed closure message per language (L2).
  At send time the group is re-read, the text must equal the template, and each citizen gets at most one
  message per incident (`ag_incident_sends`).
- Model off: facts-only brief, no hypothesis, no merge proposal.

## Demo (after wiring)
Publish `incident.changed` for a seeded group, open the run record, resolve all members, approve the messages.
Seeded groups: `eval/agents/incident/groups.jsonl` (synthetic, author-written).

## Not wired
All five ports in `ports.py`. No `api.py`: the v21 staff auth was not supplied, so briefs have no screen yet.

## Known limits
- The outbox port must use the passed session and not commit, or duplicate protection weakens.
- A group reopened and resolved again sends no second message.
- Members resolving together may queue repeat approvals; dedupe stops repeat sends.
- Only `RESOLVED` counts as resolved. Marathi/Hindi templates need native review.
- The templates have no variable slots.
- Tables use their own MetaData and are created on first use; move them to the v21 Base.
