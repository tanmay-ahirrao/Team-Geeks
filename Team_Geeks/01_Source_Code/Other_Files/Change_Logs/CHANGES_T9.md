# T9: silent citizens and poor connectivity (30 Dec 2026)

No migration. Not pushed or deployed. Includes T0B, which was not applied in the handoff copy.

## Offline queue (bug fixes, always on)
- A queued report now stores exactly what the first attempt sent, plus its photos. Before, a retry after a lost
  reply got 409 for ever if the report had a photo, PIN code, extra information or chat category.
- One list per account. A rejected report is marked and skipped; it no longer blocks the others.
- 429 and server errors are retried on a timer.
- Storage full or blocked: the citizen is told and the form is kept. Nothing partial is saved.
- Join handle expired before the report arrived: the citizen chooses to send it separately.
- 409 that retrying cannot fix: plain message and a "Check my complaints" button. Sending as new is the citizen's choice.
- Reports queued by the old version are kept and converted.
- Log out with unsent reports asks: keep, delete, or stay signed in. An expired session never deletes.
- A chat photo that fails to upload after the report is now queued.
- Asset version 27.8 to 27.9 (service worker cache name unchanged; the file list did not change).

## Silent citizens (SILENT_CITIZEN_ENABLED, off by default)
- Waiting means: unanswered follow-up question (only with the assessor on), or resolved and not confirmed.
- L4 and above: flagged after SILENT_FLAG_HOURS (24). Unanswered question: one in-app reminder after
  SILENT_REMINDER_HOURS (48). Masked cases: never messaged; flagged (at 48 h if not urgent).
- A flag is a case-history note, an audit row, GET /api/silent-cases and a banner on the officer page.
  It is not a review code: the 80-character review column has no room, and an existing test enforces that.
- Nothing closes a case or changes status or urgency.

## Files
filing.js, chat.js, chat-media.js, quickform.js, settings.js, account.js, i18n-filing.js, filing.css, index.html,
sw.js, static pages (version only), scripts/track8_build_pages.py, config.py, scheduler.py, endpoints.py,
silent_citizens.py (new), staff.html, staff_plugins/silent.js (new), .env.example,
tests/test_silent_citizens.py, tests/test_offline_retry.py (new), scripts/t9_queue_check.py (new).

## Test results
- scripts/t9_queue_check.py (Chromium, real page, stand-in server): 19 of 19 passed.
- Static page tests run with a minimal stand-in for pytest and FastAPI: same results before and after, no new failures.
  This is not a pytest run.
- Python tests, including the 12 new ones: NOT RUN (dependencies could not be installed).

## Not tested
Real backend with the browser, PostgreSQL, a real phone, browsers other than Chromium, scripts/track5_flows.mjs,
officer banner in a browser. New Hindi and Marathi text needs a native speaker's review.

## Found, not fixed
1. Photo upload has no idempotency key: a lost reply to an upload can attach the same photo twice.
2. Deleting an account calls localStorage.clear(), which erases every user's unsent reports on that phone without asking.
3. The scheduler looks at 500 cases with no ordering, so beyond that some are never checked (the T9 check is separate).
4. The existing resolved-case escalation is only a history note, and masked cases get none.
