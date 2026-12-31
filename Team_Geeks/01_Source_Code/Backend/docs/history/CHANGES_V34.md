# v34: totals and CSV for the case view

Base: v33. No schema change, no migration, no new flag.

## Added
- Under the list: total, with breakdowns by urgency, status and department, for the whole filtered result.
- "Download CSV" and `GET /api/case-view/export.csv`: same filters and order as the list, with department names,
  token and complaint text. Streamed, no row limit, UTF-8 with BOM.
- `app/services/csv_export.py`; `tests/test_case_export.py` (includes 5,203 cases); one route list entry.

## Changed
- The older `/api/export/grievances.csv` is streamed and no longer stops at 5,000 rows.
- All CSV downloads (cases, grievances, equity, hotspots) are recorded in the audit log.
- The formula guard also covers the full-width forms of = + - @.

## Rules to know
- Confidential cases are listed in the CSV, but complaint text and locality are withheld.
- The department breakdown uses the primary department, so it adds up to the total.
- The audit record says an area filter was used, not what was typed.
- Totals, pages and CSV match while the data is unchanged. A case changed during use can differ.

## Tests
SQLite: 3128 passed, 0 failed, 100 skipped. PostgreSQL 16: 3132 passed, 0 failed, 96 skipped.
Not tested: a real browser, Excel itself (BOM and guard are checked on the file bytes), memory or time under load,
Docker.
