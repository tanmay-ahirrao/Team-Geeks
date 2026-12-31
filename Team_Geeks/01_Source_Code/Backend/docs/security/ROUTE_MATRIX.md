# Route matrix (v27.1 + 4 routes added by Tracks 3 in v27.5)

Generated from the running app (`app.routes`, flattened through `_IncludedRouter`), not read from files. 111 entries (including docs, static mount and 4 web routes). Machine-readable copy: `tests/security/route_matrix.py`.

`not yet verified` in the object-check column means Phase A did not prove it. Only 4 id routes were probed live; the rest are covered by the Phase B matrix test.

| Method | Path | Auth applied | Id params | Flag | Object check |
|---|---|---|---|---|---|
| GET | `/` | none | - | - | - |
| GET | `/api/admin/announcements` | roles:ADMIN | - | - | - |
| POST | `/api/admin/announcements` | roles:ADMIN | - | - | - |
| PATCH | `/api/admin/announcements/{notice_id}` | roles:ADMIN | notice_id | - | not yet verified |
| POST | `/api/admin/demo/load` | roles:ADMIN | - | - | - |
| POST | `/api/admin/demo/reset` | roles:ADMIN | - | - | - |
| GET | `/api/admin/demo/status` | roles:ADMIN | - | - | - |
| GET | `/api/admin/diagnostics` | roles:ADMIN | - | - | - |
| GET | `/api/admin/sensitive-access` | roles:ADMIN | - | - | - |
| GET | `/api/admin/stats` | roles:ADMIN | - | - | - |
| GET | `/api/admin/users` | roles:ADMIN | - | - | - |
| POST | `/api/admin/users` | roles:ADMIN | - | - | - |
| PATCH | `/api/admin/users/{user_id}` | roles:ADMIN | user_id | - | not yet verified |
| PUT | `/api/admin/users/{user_id}/email` | roles:ADMIN | user_id | - | not yet verified |
| GET | `/api/agents/assessor/{ref}` | roles:OFFICER/ADMIN | ref | AGENT_ASSESSOR_ENABLED | not yet verified |
| POST | `/api/agents/assessor/{ref}/answers` | roles:CITIZEN | ref | AGENT_ASSESSOR_ENABLED | not yet verified |
| GET | `/api/agents/assessor/{ref}/questions` | roles:CITIZEN | ref | AGENT_ASSESSOR_ENABLED | not yet verified |
| POST | `/api/agents/copilot/{reference_no}/{action}` | manual (ports.current_user; role officer/admin) - ports not wired, returns 404 | reference_no, action | AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports) | not yet verified |
| GET | `/api/agents/duplicate/cases/{ref}` | roles:OFFICER/ADMIN | ref | AGENT_DUPLICATE_ENABLED | not yet verified |
| GET | `/api/agents/duplicate/incidents/{incident_id}` | roles:OFFICER/ADMIN | incident_id | AGENT_DUPLICATE_ENABLED | not yet verified |
| POST | `/api/agents/insight/ask` | manual (ports; admin) - ports not wired, returns 404 | - | AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports) | - |
| GET | `/api/agents/insight/questions` | manual (ports; admin) - ports not wired, returns 404 | - | AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports) | - |
| GET | `/api/agents/runtime/events/stats` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/agents/runtime/health` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/agents/runtime/runs` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/analytics/bottlenecks` | roles:ADMIN | - | - | - |
| GET | `/api/analytics/corrections.csv` | roles:ADMIN | - | - | - |
| GET | `/api/analytics/equity` | roles:ADMIN | - | - | - |
| GET | `/api/analytics/geo` | roles:ADMIN | - | - | - |
| GET | `/api/analytics/hotspots` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/analytics/overrides` | roles:ADMIN | - | - | - |
| GET | `/api/analytics/satisfaction` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/announcements` | none | - | - | - |
| GET | `/api/audit-logs` | roles:ADMIN | - | - | - |
| POST | `/api/auth/login` | none | - | - | - |
| POST | `/api/auth/login/resend` | none | - | - | - |
| POST | `/api/auth/login/verify` | none | - | - | - |
| GET | `/api/auth/me` | any_user | - | - | - |
| POST | `/api/auth/register` | none | - | - | - |
| GET | `/api/autonomy/approvals` | roles:OFFICER/ADMIN | - | - | - |
| POST | `/api/autonomy/approvals/{approval_id}/approve` | roles:OFFICER/ADMIN | approval_id | - | not yet verified |
| POST | `/api/autonomy/approvals/{approval_id}/reject` | roles:OFFICER/ADMIN | approval_id | - | not yet verified |
| POST | `/api/autonomy/run-now` | roles:ADMIN | - | - | - |
| GET | `/api/categories` | none | - | - | - |
| GET | `/api/departments` | none | - | - | - |
| GET | `/api/export/equity.csv` | roles:ADMIN | - | - | - |
| GET | `/api/export/grievances.csv` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/export/hotspots.csv` | roles:ADMIN | - | - | - |
| GET | `/api/geo/map-config` | none | - | - | - |
| GET | `/api/geo/resolve` | roles:CITIZEN | - | - | - |
| GET | `/api/geo/search` | roles:CITIZEN | - | - | - |
| GET | `/api/grievances` | roles:OFFICER/ADMIN | - | - | - |
| GET | `/api/grievances/history` | roles:OFFICER/ADMIN | - | - | - |
| POST | `/api/grievances/similar` | roles:CITIZEN | - | - | - |
| POST | `/api/grievances/similar/not-same` | roles:CITIZEN | - | - | - |
| POST | `/api/grievances/submit` | roles:CITIZEN | - | - | - |
| GET | `/api/grievances/{ref_no}` | case_viewer | ref_no | - | probed: other citizen 404, other-dept officer 404 |
| PATCH | `/api/grievances/{ref_no}/assign` | roles:ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/confirm-resolution` | roles:CITIZEN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/correct-category` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/dispute` | roles:CITIZEN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/flag-wrong-dept` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| GET | `/api/grievances/{ref_no}/location` | roles:OFFICER/ADMIN | ref_no | - | probed: other citizen 404, other-dept officer 404 |
| POST | `/api/grievances/{ref_no}/location/correct` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| GET | `/api/grievances/{ref_no}/nearby` | roles:OFFICER/ADMIN | ref_no | - | probed: other citizen 404, other-dept officer 404 |
| POST | `/api/grievances/{ref_no}/photo` | roles:CITIZEN | ref_no | - | not yet verified |
| GET | `/api/grievances/{ref_no}/photos` | case_viewer | ref_no | - | probed: other citizen 404, other-dept officer 404 |
| POST | `/api/grievances/{ref_no}/rate` | roles:CITIZEN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/request-sla-extension` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/resolution-photo` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/review/reviewed` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| PATCH | `/api/grievances/{ref_no}/status` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/translate` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/urgency/lower` | roles:OFFICER | ref_no | - | not yet verified |
| POST | `/api/grievances/{ref_no}/urgency/raise` | roles:OFFICER/ADMIN | ref_no | - | not yet verified |
| GET | `/api/health` | none | - | - | - |
| GET | `/api/incidents` | roles:OFFICER/ADMIN | - | - | - |
| POST | `/api/incidents/members/{member_id}/confirm` | roles:OFFICER/ADMIN | member_id | - | not yet verified |
| POST | `/api/incidents/members/{member_id}/reject` | roles:OFFICER/ADMIN | member_id | - | not yet verified |
| POST | `/api/intake/chat` | roles:CITIZEN | - | - | - |
| POST | `/api/intake/confirm` | roles:CITIZEN | - | - | - |
| POST | `/api/intake/enhance` | roles:CITIZEN | - | - | - |
| POST | `/api/intake/voice` | roles:CITIZEN | - | - | - |
| POST | `/api/knowledge` | roles:CITIZEN | - | - | - |
| POST | `/api/learning/corrections/{correction_id}/reject` | roles:ADMIN | correction_id | - | not yet verified |
| GET | `/api/learning/rules` | roles:ADMIN | - | - | - |
| GET | `/api/me/email` | any_user | - | - | - |
| POST | `/api/me/email/request` | any_user | - | - | - |
| POST | `/api/me/email/verify` | any_user | - | - | - |
| GET | `/api/my/data-export` | roles:CITIZEN | - | - | - |
| GET | `/api/my/grievances` | roles:CITIZEN | - | - | - |
| GET | `/api/photos/{photo_id}` | case_viewer | photo_id | - | not yet verified |
| GET | `/api/public/stats` | none | - | - | - |
| GET | `/api/queue` | roles:OFFICER/ADMIN | - | QUEUE_RANKING_ENABLED | - |
| GET | `/api/queue/alerts` | roles:OFFICER/ADMIN | - | QUEUE_RANKING_ENABLED | - |
| GET | `/api/ready` | none | - | - | - |
| GET | `/api/sla/alerts` | roles:OFFICER/ADMIN | - | - | - |
| POST | `/api/sla/scan` | roles:ADMIN | - | - | - |
| POST | `/api/translate` | roles:CITIZEN | - | - | - |
| POST | `/api/tts` | roles:CITIZEN | - | - | - |
| GET | `/docs` | none | - | - | - |
| GET | `/docs/oauth2-redirect` | none | - | - | - |
| GET | `/manifest.webmanifest` | none | - | - | - |
| GET | `/openapi.json` | none | - | - | - |
| GET | `/staff` | none | - | - | - |
| MOUNT | `/static` | none | - | - | - |
| GET | `/sw.js` | none | - | - | - |
| (v27.5 additions)
| POST | `/api/auth/change-password` | any_user | - | - | - |
| POST | `/api/auth/logout` | any_user | - | - | - |
| POST | `/api/auth/logout-all` | any_user | - | - | - |
| PATCH | `/api/auth/me` | roles:CITIZEN | - | - | - |

Notes
- `roles:OFFICER/ADMIN` also refuses officers with no department (`_deny_unassigned_officer`), probed: 403 on the 9 staff GET routes tried.
- Reviewer agent has no router in v27.1 (no `api.py`), so there are no reviewer endpoints to protect yet. `/api/agents/runtime/*` is always mounted.
- Copilot and insight check the caller inside the handler through `ports`; nothing calls `ports.configure()` in the shipped code, so they return 404 for everyone. A static scanner reading dependencies would show them as unauthenticated.
