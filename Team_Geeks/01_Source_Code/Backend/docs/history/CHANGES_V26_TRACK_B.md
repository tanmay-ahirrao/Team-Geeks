# Track B: Assessor Agent

**Enable:** set `AGENTS_ENABLED=true`, `AGENT_ASSESSOR_ENABLED=true` and the Sarvam API key. Both flags are off by default.

**Flow:** new case -> model proposes points with quotes -> quotes are verified -> level is updated through
`urgency.py` -> up to 2 follow-up questions -> citizen answers -> re-scored.

**API** (`/api/agents/assessor/`)
- `GET {ref}/questions` (citizen who owns the case)
- `POST {ref}/answers` body `{"answers": {"duration": "since Monday"}}`
- `GET {ref}` (staff): assessment and quotes

**Limits**
- Photos are not read; the model used here takes text only.
- A verified quote shows the words exist, not that the points are right. Test on labelled complaints.
- Sensitive cases are skipped. A sensitive follow-up answer raises the level but its text is not kept.
- No frontend for the questions yet. Citizens are not notified.
- Not tested against the live model (400-token reply cap may be tight for Marathi/Hindi quotes).
