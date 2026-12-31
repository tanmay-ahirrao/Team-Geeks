# What a citizen receives about a case (Track 7)

Read from `app/api/endpoints.py` (v27.6). Only the citizen's own cases are returned; any other reference answers 404.
"Private" below means the case is sensitive: status `SENSITIVE_HOLD`, `policy_verdict_public = PRIORITY_REVIEW`, a sensitive or identity-hiding category, or a category the page could not look up. For private cases the screen shows nothing from the "text" rows.

| Field | Source | Shown where | Private case |
|---|---|---|---|
| reference_no | list, detail | list card, detail header, copy, share text | shown |
| status | list, detail | badge (word + icon), filters, stage | stage names 2-5 replaced by "Under officer review" (as before) |
| incident_token | list | detail, "Token" | shown (as before) |
| created_at | list, detail | "Filed" on card and detail, sort | shown |
| status_history (to_status, timestamp) | detail | timeline dates, "Last update", bell notices | shown |
| raw_text (what the citizen wrote) | list, detail | card summary (160 characters), detail "What you wrote" with Read more, search | never kept or shown |
| category_id, category, subcategory | list, detail, public /api/categories | card category, detail "Category" | card says "Sensitive complaint" |
| taluka, locality | detail | detail "Place you entered" | never shown |
| department_id | list | detail "Department" (name from public /api/departments) | never shown |
| due_date | list, detail | "Target date for this type of complaint" (hidden once resolved) | never shown |
| photos (id, kind) | /grievances/{ref}/photos | photos card, lightbox; kind RESOLUTION is labelled as the officer's photo | shown (as before) |
| my_rating | detail | stars card | shown |
| assessor questions | /agents/assessor/{ref}/questions | questions card | not asked |

Not received by citizens (so not shown): urgency or priority score, assigned officer, internal notes, AI analysis, SLA days of the case.

## What is saved on the phone
`localStorage` key `ss_cases:<user id>`: reference, status, created time, last known update, a private flag, and for non-private cases the category id and a summary of at most 160 characters. At most 200 cases. Time stamp inside; ignored and deleted after 7 days. Never saved: photos, full detail, place, department, answers, and any text of private cases. Removed by `casesReset()` (called from `wipeApp()` and `endSession()`: deliberate log-out, log-out everywhere, a different person logging in). A session that expired is not cleared, so the same person sees it after logging in again; another user id never reads it.
