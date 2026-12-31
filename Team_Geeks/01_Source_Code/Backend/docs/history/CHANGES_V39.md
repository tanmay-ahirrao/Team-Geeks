# v39: merge of the two v36 lines

Both branches started at v32. v39 = v38 (branch A: case view, search, translations, AI duplicate suggestions, fixes)
+ branch B's v33-v36. No new migration, no new flag.

## Taken from branch B
- One line in `register` (cheaper sign-up under load).
- Question routing (`similar.js`), privacy and contact pages, `scripts/track8_content.py`, `NATIVE_REVIEW.md`.
- `.secrets.baseline`, `docs/DEPENDENCY_RISKS.md`, three test files.
- Its change notes, renamed `CHANGES_V33_BRANCH_B.md` to `CHANGES_V36_BRANCH_B.md`.

All other differences were branch A's newer work, which is kept. v32 itself was not available, so each difference was
attributed using both branches' change notes.

## Results
- 3212 passed, 0 failed, 100 skipped on SQLite and PostgreSQL 16 (three batches each).
- Access/consistency audit, all flags on, PostgreSQL: 4037 checks, 0 failures. Search: 105/105 and 91/102.
- Branch B's load test was not rerun on the merged code.

## Still open from branch B
- Pillow CVE-2026-137940: not upgraded, so the CI `security` job fails on it (not rechecked here).
- Load: target not reliably met at 200 users; failures at 500.
- Contact details on the site are blank until the team supplies them.
- The privacy page says saved chat words are not masked from officers on sensitive cases. That is existing behaviour
  and needs a team decision.
