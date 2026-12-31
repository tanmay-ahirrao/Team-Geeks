# Operations changes

1. Old frontend: `frontend/` now builds to `frontend/dist/`; the npm step is gone from DEPLOY.md.
2. Removed `fix.py` (already applied) and `data/.cache/`. Secret-scan findings were all placeholders, UI text,
   revision ids or test passwords; they are recorded in `.secrets.baseline`. New secrets still fail the scan.
   Pillow CVE-2026-137940: not fixed, see below.
3. The scheduler runs in one web process (`app/services/leader.py`).
4. Exact versions in `requirements.txt` and `constraints.txt` (Python 3.12).
5. `scripts/backup.sh`, `scripts/restore.sh`, steps in DEPLOY.md.
6. Load test is now Locust in `loadtest/`; `scripts/loadtest.py` is removed.
7. README claims corrected.

Also fixed: on a fresh PostgreSQL database gunicorn could fail to boot, because every web process created the agent
tables at once. `init_db` (run by `scripts.prestart`) now creates them first.

## Pillow advisory
CVE-2026-137940 (medium, 5.7): a crafted TIFF can crash a process that divides images with `ImageMath`.
The CVE record says versions before 13.1.0 are affected; 13.1.0 was not available from the package index used
(newest: 13.0.0). Some databases word the range as "up to and including 13.1.0". No `ImageMath` use was found in
this project's code. The audit step in CI will stay red until Pillow can be upgraded; it was not suppressed.

## Not tested
Docker image build, `docker compose` form of the backup scripts, Windows form of the scheduler lock, CI on GitHub.
