# Department permissions, part 2 (apply after permissions_fix.patch)

## Every route staff can use

Officer = own primary or secondary department. An officer with no department is refused (403) on all of the
role-gated and shared case routes. Admins are unchanged.

| Route | Officer sees or may do | Changed now |
|---|---|---|
| GET /api/grievances | Own cases | no department, references in rows |
| GET /api/grievances/{ref} | Own case | references, recurrence hint, precedents |
| GET /api/grievances/history | Own department, no sensitive rows | yes |
| GET /api/grievances/{ref}/nearby, /photos; GET /api/photos/{id} | Own case | no department |
| POST /api/grievances/{ref}/translate, flag-wrong-dept, request-sla-extension, resolution-photo, correct-category, urgency/lower; PATCH status | Own case | no department |
| GET /api/export/grievances.csv, /api/analytics/hotspots, /api/analytics/satisfaction | Own department (satisfaction: primary only) | no department |
| GET /api/incidents, POST .../confirm, .../reject | As in part 1 | no department is now 403 |
| GET /api/sla/alerts; GET approvals, POST approve/reject | As in part 1 | no department is now 403, references |
| GET /api/agents/assessor/{ref} | Own case | no department |
| GET /api/agents/runtime/runs | Runs on own cases; runs with no case are admin only | yes |
| GET /api/agents/runtime/events/stats, /health | System-wide counts, no case references | no department only |
| POST /api/agents/copilot/{ref}/{action}, GET/POST /api/agents/insight/* | Not wired in this build: 404 | no |
| assign, sla/scan, autonomy/run-now, other analytics, audit logs, admin/*, learning/* | Admin only | no |
| GET /api/auth/me, /api/me/email* | Own account | no |

"references": any case number the officer may not see is shown as "another department's case". The
complainant's own text is not rewritten.

## Choices to check
- Officers get no sensitive history rows, including their own department's.
- Precedents in case detail now come only from the officer's department, so there may be fewer.
- The recurrence hint looks only at the officer's own cases; a foreign-only match shows no hint.

## Not covered
- Report counts on a case still include other departments' reports (a number only).
- events/stats and health still show system-wide counts.
- Copilot and Insight must apply these rules when they are connected.
- Admins can still create an officer with no department; that account is refused until assigned.
