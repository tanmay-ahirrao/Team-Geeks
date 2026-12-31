# v33: secret scan and dependency audit

Base: v32. No app code, schema, migration or flag changes.

## Secret scan
- Ten flagged lines checked, all false positives: a throwaway localhost CI database URL in a note, a "your key"
  instruction, an Alembic revision id, three placeholders in `k8s/secret.example.yaml`, a random load-test password,
  a test sentence and two test passwords.
- Added to `.secrets.baseline` with `is_secret: false`. No real secret found on those lines, so nothing to rotate.

## Pillow CVE-2026-137940
- Not upgraded: no fixed release on PyPI on 26 December 2026. See `docs/DEPENDENCY_RISKS.md`.
- The audit is not suppressed, so the CI `security` job still fails on it.

## Not included
The auto-resolve proposal is waiting for approval.

## Tests
| Full run | Passed | Failed | Skipped |
|---|---|---|---|
| SQLite | 3086 | 0 | 100 |
| PostgreSQL 16 | 3090 | 0 | 96 |

The two tests that need `TEST_POSTGRES_URL` were run separately: the main PostgreSQL run was 3088 passed, 98 skipped.

Run file by file because of a command time limit. Not tested: the GitHub Actions run itself, Docker, Kubernetes,
a browser, live outside services.
