# Field work (officer and worker side)

## Flow
Complaint arrives -> assigned automatically to the least-loaded field worker of its department -> worker starts it at
`/worker` -> submits a note and photo -> officer approves (Resolved) or sends it back -> citizen confirms or disputes.
A dispute reopens the job. Cases list by token, and each case shows worker, step, due date and before/after photos.

## Rules
- Sensitive cases are never sent to field workers. Cases held for human review wait for an officer.
- Workers see the complaint, place and photos, not the citizen's identity, and cannot open the case APIs.
- Only an officer (or admin) resolves a case.

## Citizen's own words
For chat filings the citizen's messages (typed, or voice as transcribed) are stored encrypted in `citizen_originals`,
with phone and ID numbers scrubbed, and screened for sensitive content at filing. Officers see them on the case, with
the confirmed summary below; lists show the summary; workers see only the summary. They are in the citizen's data
export. Complaints filed before this change have only the summary. The privacy notice should mention this storage.

## Setup
`alembic upgrade head`, run `python -m app.worker`, then add workers in the staff page's **Field Work** tab.

## Limits
- A worker is chosen by department and load only, not by area or skill. The worker page is English only.
- Checked in a simulated browser (jsdom), not on a real phone.
