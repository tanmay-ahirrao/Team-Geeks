# v33: officer case view by department

Base: v32. No schema change, no migration, no new flag (read only, no AI).

## Added
- "By Department" tab: departments with open, overdue and urgent counts, then category, then incident, then case.
  Filters: area, category, date filed (Indian calendar days), serial number, include closed. 50 cases a page.
- `GET /api/case-view/cases` and `/api/case-view/departments`, staff only.
- `app/services/case_query.py`: `case_query()` is the single place for access limits, filters and ordering.
  CSV (next step) and search (Step 4) should call it.
- `tests/test_case_view.py` (10 tests); two new rows in `tests/security/route_matrix.py`.

## Rules to know
- An officer asking for another department gets 403.
- A sensitive case is listed only for its primary department. The older `/api/grievances` list and case detail
  still let a secondary department see it. Not changed.
- A case with a secondary department counts in both departments, so admin totals can add up to more than the cases.
- Urgent means L5 or L6. Suggested (unconfirmed) incidents are grouped too.
- A long incident can continue onto the next page.
- After a status change or re-route inside this tab, the case panel reloads but the list and counts refresh only when
  a filter or department is clicked.

## Tests
SQLite: 3112 passed, 0 failed, 100 skipped. PostgreSQL 16: 3116 passed, 0 failed, 96 skipped.
Not tested: a real browser (the tab was only syntax-checked and run against a stand-in DOM), speed with large data,
Docker.
