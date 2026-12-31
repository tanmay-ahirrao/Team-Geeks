# Backend needed (nothing under app/ was changed)

1. `updated_at` (or last status time) on each item of `GET /api/my/grievances`. Today "Updated ..." and "Recently updated" sort are only exact for cases whose detail was loaded.
2. A per-case `photo_count` and `open_questions` on the list, so every card can say "Add a photo" or "Answer 2 questions". Today the screen asks about the newest five open cases only.
3. Assessor questions: a `type` per question (yes/no, number, text), answering one question at a time, and the previous answers in the GET. Today POST accepts 1-2 answers once (409 after) and the screen shows answers read-only only in the same visit.
4. Photo limit: the 3-photo maximum counts the officer's resolution photo; the API could count only the citizen's photos or say so.
5. Dispute is accepted by the server also after "solved, you confirmed" (CITIZEN_SATISFIED); the page offers it only for RESOLVED, as before. Decide which is intended.
6. Stages 2 ("Forwarded") and 4 ("Resolution in progress") are never the current stage because STAGE maps no status to them.
7. Category and department names come in one language only (English); translations would let the card follow the chosen language.
8. When the agents feature is off, the questions route answers 404, so one 404 appears in the console per session; a 200 with an empty list would avoid it.

## Status in v28
- Done: 1 and 2 (list fields, now used by the page), 4 (photo limit), 7 (mr/hi names, draft translations).
- 3: partly. GET gives a `type` per question and the earlier answers. Answering one question at a time is not done.
- 5: decided. A case the citizen confirmed is closed; the server refuses a later dispute.
- 6: kept. No status means "Forwarded" or "Resolution in progress" (see session.js).
- 8: kept. All agent routes answer 404 when off. The page no longer probes the list for questions.
