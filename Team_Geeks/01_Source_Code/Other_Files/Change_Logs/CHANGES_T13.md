# T13: Policy checker and 7-extension demo script (30 Dec 2026)

Built on `v4` (all tracks T0B–T12). Not pushed or deployed.

## Added
- `scripts/check_policy_cases.py`: independent checker that reads `handoff/HackFusion_Policy_Updates.zip` (`V2`, `V3`, `V4` `policy_cases.csv` + the four config CSVs) without reusing the app's decision functions, derives expected `(department_id, due_date, human_review, identity_protection, missing_fields, evidence_mode, escalation_hours)` from the `README.txt` rules with demo date `2026-12-29`, and compares against `policy_apply.resolve_rule()` and `policy_fields.missing_or_invalid_fields()`.
- `scripts/demo_all_extensions.py`: end-to-end demo script with one check for each of the seven extensions against an isolated temporary SQLite DB.

## Results
- `python scripts/check_policy_cases.py`:
  - `[V2] checked=8000 (NEW=5990, OPEN=2010) mismatches=0`
  - `[V3] checked=8000 (NEW=6410, OPEN=1590) mismatches=0`
  - `[V4] checked=8000 (NEW=6660, OPEN=1340) mismatches=0`
  - `TOTAL: checked=24000 mismatches=0 demo_date=2026-12-29`
- `python scripts/demo_all_extensions.py`:
  - `Ext 1 (Live Policy Updates): PASS`
  - `Ext 2 (Prompt Injection & Privacy): PASS`
  - `Ext 3 (Dependencies & Loop Stop): PASS`
  - `Ext 4 (Photo Evidence module & flag-off safety): PASS`
  - `Ext 5 (Silent Citizens): PASS`
  - `Ext 6 (Recurring Hotspots): PASS`
  - `Ext 7 (Reopening & Escalation): PASS`
  - `ALL 7 EXTENSIONS DEMO: PASS` (exit code 0)

## No migration / No new flag
Scripts only.
