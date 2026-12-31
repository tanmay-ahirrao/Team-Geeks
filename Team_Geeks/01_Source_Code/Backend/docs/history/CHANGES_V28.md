# v28
Merges: v27.10 duplicate fix, cross-language learning, rate limits, Part A, Part B with loose ends, Part C.
See CHANGES_PART_A.md, CHANGES_PART_B.md, CHANGES_LOOSE_ENDS.md, CHANGES_PART_C.md.

## In the merge
- Part C and the loose-ends set both wired the case manager. Only Part C's adapter is kept: it refuses sensitive and closed cases.

## Completed after the merge
- Citizen page uses `updated_at`, `photo_count`, `open_questions`.
- Assessor questions carry a `type`; earlier answers are returned and shown.
- **Behaviour change:** a case the citizen confirmed can no longer be disputed.
- Marathi and Hindi category and department names (draft translations).
- `test_audit_logs_recorded` no longer depends on test order.

## Deploy
- Run `alembic upgrade head`.

## Still open
- `site-config.js` is empty: needs the team's name, contacts, retention period and legal text.
- Copilot and insight staff panels are not loaded by `staff.html`, and `window.StaffPlugins` does not exist.
- Incident merge has no service behind it. Other limits: CHANGES_PART_C.md.
- One-question-at-a-time answering.
