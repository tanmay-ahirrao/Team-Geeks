# v5: merged_v4 + injection wording fix + decided frontend
- app/services/prompt_injection.py and tests/test_injection_wording.py from injection_fix.zip.
- Frontend from frontend_v11 (see DESIGN_DECISIONS.md), merged three-way against v40. Conflicts in
  staff.html, app/static/app/sw.js and index.html resolved by keeping both sides.
- similar.js: note that joining a similar complaint waits for an officer's approval.
- Added endpoint /api/public/charts and /api/staff/charts, and server password rules (from frontend_v11).
- Run: alembic upgrade head; pip install -r requirements.txt; server and worker.
- Tests: classified the two chart routes, listed reviewed sink lines, changed one sample password that contained the sample name.
