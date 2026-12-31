# Department permissions: duplicate groups, SLA alerts, approvals

Before this change these routes had no department check.

| Route | Officer now |
|---|---|
| GET /api/incidents | Groups holding one of their cases; only their cases are listed inside |
| POST /api/incidents/members/{id}/confirm | Own case, and the whole group must be theirs (else 403, admin confirms) |
| POST /api/incidents/members/{id}/reject | Own case (also from a mixed group) |
| GET /api/sla/alerts | Alerts on own cases |
| GET /api/autonomy/approvals | Requests on own cases |
| POST /api/autonomy/approvals/{id}/approve, /reject | Own case; group-wide requests need the whole group |

- "Own" means primary or secondary department. Admins are unchanged.
- A foreign ID returns the same 404 as a missing one, and nothing is written.
- An officer account with no department gets nothing on these routes.
- Staff page: shows "Admin must confirm" where confirming is not allowed.
- Code: `app/services/staff_scope.py`. Tests: `tests/test_department_permissions.py`.
- `tests/test_advanced_features.py`: three direct function calls now pass an admin user.

## Not changed (outside this fix, seen in testing)
- GET /api/agents/runtime/runs returns other departments' case references to officers.
- GET /api/grievances/history returns all departments' historical rows, including sensitive ones.
- The recurrence hint in case detail can name another department's case reference.
- Elsewhere (queue, case detail, export) an officer with no department still sees everything.
