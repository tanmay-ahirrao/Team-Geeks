"""Generated in Phase A from app.routes (v27.1). Every route must be classified here (fail-closed test comes in Phase B).
auth values: none | any_user | case_viewer | roles:A/B | manual(...)
object_check: what stops user A reading B's record; 'not yet verified' = to be proven by the Phase B matrix test."""
ROUTES = [
 {
  "method": "GET",
  "path": "/api/analytics/map/clusters",
  "kind": "api",
  "auth": "roles:JUNIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/map/points",
  "kind": "api",
  "auth": "roles:JUNIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/dashboard",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/notifications",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/notifications/read",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/account-tree",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/grievances/{ref_no}/edit",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "admin only",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/grievances/{ref_no}/edit",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "admin only",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/announcements",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/announcements",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "PATCH",
  "path": "/api/admin/announcements/{notice_id}",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "notice_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/demo/load",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/demo/publish-trace/{ref_no}",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "synthetic demo cases only; anything else is 404 (tests/test_v40_8_demo_trace.py)",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/demo/reset",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/demo/status",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/diagnostics",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/queue-health",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/sensitive-access",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/stats",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/admin/users",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/admin/users",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "PATCH",
  "path": "/api/admin/users/{user_id}",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "user_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "PUT",
  "path": "/api/admin/users/{user_id}/email",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "user_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/assessor/{ref}",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref"
  ],
  "flag": "AGENT_ASSESSOR_ENABLED",
  "object_check": "not yet verified",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "POST",
  "path": "/api/agents/assessor/{ref}/answers",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref"
  ],
  "flag": "AGENT_ASSESSOR_ENABLED",
  "object_check": "not yet verified",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "GET",
  "path": "/api/agents/assessor/{ref}/questions",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref"
  ],
  "flag": "AGENT_ASSESSOR_ENABLED",
  "object_check": "not yet verified",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "POST",
  "path": "/api/agents/copilot/{reference_no}/{action}",
  "kind": "api",
  "auth": "manual (ports.current_user; role officer/admin) - ports not wired, returns 404",
  "id_params": [
   "reference_no",
   "action"
  ],
  "flag": "AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports)",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/duplicate/cases/{ref}",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref"
  ],
  "flag": "AGENT_DUPLICATE_ENABLED",
  "object_check": "not yet verified",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "GET",
  "path": "/api/agents/duplicate/incidents/{incident_id}",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "incident_id"
  ],
  "flag": "AGENT_DUPLICATE_ENABLED",
  "object_check": "not yet verified",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "POST",
  "path": "/api/agents/insight/ask",
  "kind": "api",
  "auth": "manual (ports; admin) - ports not wired, returns 404",
  "id_params": [],
  "flag": "AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports)",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/insight/questions",
  "kind": "api",
  "auth": "manual (ports; admin) - ports not wired, returns 404",
  "id_params": [],
  "flag": "AGENTS_ENABLED + AGENT_<NAME>_ENABLED (ports)",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/runtime/events/stats",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/runtime/health",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/agents/runtime/runs",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/bottlenecks",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/corrections.csv",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/equity",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/geo",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/heat",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/hotspots",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/overrides",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/analytics/satisfaction",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/announcements",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/audit-logs",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/change-password",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/login",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/login/resend",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/login/verify",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/logout",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/logout-all",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/auth/me",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "PATCH",
  "path": "/api/auth/me",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/auth/register",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/autonomy/approvals",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/autonomy/approvals/{approval_id}/approve",
  "kind": "api",
  "auth": "roles:SENIOR/ADMIN",
  "id_params": [
   "approval_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/autonomy/approvals/{approval_id}/reject",
  "kind": "api",
  "auth": "roles:SENIOR/ADMIN",
  "id_params": [
   "approval_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/autonomy/run-now",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/categories",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/departments",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/export/equity.csv",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/export/grievances.csv",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/export/hotspots.csv",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/geo/map-config",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/geo/resolve",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "GET",
  "path": "/api/geo/search",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/grievances",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/grievances/history",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/similar",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/grievances/similar/not-same",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/grievances/submit",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "GET",
  "path": "/api/grievances/{ref_no}",
  "kind": "api",
  "auth": "case_viewer",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "probed: other citizen 404, other-dept officer 404",
  "extra_deps": []
 },
 {
  "method": "PATCH",
  "path": "/api/grievances/{ref_no}/assign",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/confirm-resolution",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/correct-category",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/dispute",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/flag-wrong-dept",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/grievances/{ref_no}/location",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "probed: other citizen 404, other-dept officer 404",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/location/correct",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/grievances/{ref_no}/nearby",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "probed: other citizen 404, other-dept officer 404",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/photo",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/grievances/{ref_no}/photos",
  "kind": "api",
  "auth": "case_viewer",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "probed: other citizen 404, other-dept officer 404",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/rate",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/request-sla-extension",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/resolution-photo",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/review/reviewed",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "PATCH",
  "path": "/api/grievances/{ref_no}/status",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/translate",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": [
   "_staff_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/urgency/lower",
  "kind": "api",
  "auth": "roles:JUNIOR",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/grievances/{ref_no}/urgency/raise",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "ref_no"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/health",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/incidents",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/incidents/members/{member_id}/confirm",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "member_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/incidents/members/{member_id}/reject",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [
   "member_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/intake/chat",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/intake/confirm",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/intake/enhance",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/intake/voice",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/knowledge",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/learning/corrections/{correction_id}/reject",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [
   "correction_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/learning/rules",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/me/email",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/me/email/request",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/me/email/verify",
  "kind": "api",
  "auth": "any_user",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/my/data-export",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/my/grievances",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/photos/{photo_id}",
  "kind": "api",
  "auth": "case_viewer",
  "id_params": [
   "photo_id"
  ],
  "flag": "",
  "object_check": "not yet verified",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/public/stats",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/queue",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "QUEUE_RANKING_ENABLED",
  "object_check": "-",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "GET",
  "path": "/api/queue/alerts",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "QUEUE_RANKING_ENABLED",
  "object_check": "-",
  "extra_deps": [
   "_enabled"
  ]
 },
 {
  "method": "GET",
  "path": "/api/ready",
  "kind": "api",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/silent-cases",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "SILENT_CITIZEN_ENABLED",
  "object_check": "own departments only (staff_scope.allowed_refs); references, no complaint text",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/api/sla/alerts",
  "kind": "api",
  "auth": "roles:JUNIOR/SENIOR/ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/sla/scan",
  "kind": "api",
  "auth": "roles:ADMIN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "POST",
  "path": "/api/translate",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "POST",
  "path": "/api/tts",
  "kind": "api",
  "auth": "roles:CITIZEN",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": [
   "_ai_limit"
  ]
 },
 {
  "method": "GET",
  "path": "/docs",
  "kind": "docs (dev only)",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/docs/oauth2-redirect",
  "kind": "docs (dev only)",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/manifest.webmanifest",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/openapi.json",
  "kind": "docs (dev only)",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/staff",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/junior",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/senior",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/admin",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/officer",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "MOUNT",
  "path": "/static",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 },
 {
  "method": "GET",
  "path": "/sw.js",
  "kind": "web",
  "auth": "none",
  "id_params": [],
  "flag": "",
  "object_check": "-",
  "extra_deps": []
 }
]


# Track 8: the information pages (app/web_pages.py). Public static HTML, GET only (HEAD is allowed), no data, no auth, with and without a trailing slash.
ROUTES = ROUTES + [
    {"method": "GET", "path": p + s, "kind": "web", "auth": "none", "id_params": [], "flag": "", "object_check": "-", "extra_deps": []}
    for p in ("/about", "/how-it-works", "/help", "/contact", "/privacy", "/terms", "/accessibility") for s in ("", "/")
]

# Evidence RAG: similar past cases for staff
ROUTES = ROUTES + [{"method": "GET", "path": "/api/grievances/{ref_no}/evidence", "kind": "api", "auth": "roles:JUNIOR/SENIOR/ADMIN",
                    "id_params": ["ref_no"], "flag": "",
                    "object_check": "probed in tests/test_rag_evidence.py: other-dept officer 404",
                    "extra_deps": []}]

# Citizen email-code sign-in (404 while off; probed in tests/test_email_login.py)
ROUTES = ROUTES + [
    {"method": "GET", "path": "/api/auth/email/status", "kind": "api", "auth": "none", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
    {"method": "POST", "path": "/api/auth/email/request", "kind": "api", "auth": "none", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
    {"method": "POST", "path": "/api/auth/email/verify", "kind": "api", "auth": "none", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
]

# Self-service (404 while switched off; probed in tests/test_pilot.py)
ROUTES = ROUTES + [
    {"method": "POST", "path": "/api/auth/password/forgot", "kind": "api", "auth": "none", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
    {"method": "POST", "path": "/api/auth/password/reset", "kind": "api", "auth": "none", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
    {"method": "POST", "path": "/api/my/delete-account", "kind": "api", "auth": "roles:CITIZEN", "id_params": [], "flag": "",
     "object_check": "-", "extra_deps": []},
]

# Field work (app/api/field.py). Worker routes check the task belongs to the caller; staff routes use _can_view.
ROUTES = ROUTES + [
    {"method": m, "path": p, "kind": "web" if p == "/worker" else "api", "auth": a, "id_params": ids, "flag": "",
     "object_check": check, "extra_deps": []}
    for m, p, a, ids, check in (
        ("GET", "/worker", "none", [], "-"),
        ("GET", "/api/field/tasks", "roles:WORKER", [], "own tasks only"),
        ("GET", "/api/field/tasks/{task_id}/photos/{photo_id}", "roles:WORKER", ["task_id", "photo_id"], "task owner"),
        ("POST", "/api/field/tasks/{task_id}/start", "roles:WORKER", ["task_id"], "task owner"),
        ("POST", "/api/field/tasks/{task_id}/cannot-complete", "roles:WORKER", ["task_id"], "task owner"),
        ("POST", "/api/field/tasks/{task_id}/done", "roles:WORKER", ["task_id"], "task owner"),
        ("GET", "/api/field/cases/{ref}", "roles:JUNIOR/SENIOR/ADMIN", ["ref"], "_can_view"),
        ("POST", "/api/field/cases/{ref}/approve", "roles:JUNIOR/SENIOR/ADMIN", ["ref"], "_can_view"),
        ("POST", "/api/field/cases/{ref}/send-back", "roles:JUNIOR/SENIOR/ADMIN", ["ref"], "_can_view"),
        ("POST", "/api/field/cases/{ref}/assign", "roles:JUNIOR/SENIOR/ADMIN", ["ref"], "_can_view"),
        ("GET", "/api/field/board", "roles:JUNIOR/SENIOR/ADMIN", [], "own department"),
        ("POST", "/api/field/workers", "roles:JUNIOR/SENIOR/ADMIN", [], "own department"),
        ("POST", "/api/field/tasks/{task_id}/translate", "roles:WORKER", ["task_id"], "task owner"),
        ("POST", "/api/field/cases/{ref}/translate-note", "roles:JUNIOR/SENIOR/ADMIN", ["ref"], "_can_view"),
    )
]

# AI duplicate suggestions (app/api/dup_ai.py), off by default.
ROUTES = ROUTES + [
    {"method": m, "path": "/api/dup-ai/cases/{ref}" + p, "kind": "api", "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref"],
     "flag": "", "object_check": "own department", "extra_deps": []}
    for m, p in (("GET", ""), ("POST", "/check"), ("POST", "/decide"))
]

# Officer case view (app/api/case_view.py). Department scope is in services/case_query.py; see test_case_view.py.
ROUTES = ROUTES + [
    {"method": "GET", "path": p, "kind": "api", "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": [], "flag": "",
     "object_check": "own department", "extra_deps": []}
    for p in ("/api/case-view/cases", "/api/case-view/departments", "/api/case-view/export.csv")
]

from app.core.track_b_settings import flags as _track_b

if _track_b.MOCK_WEBHOOK_ENABLED:
    ROUTES.append({"method": "POST", "path": "/api/mock/department-webhook", "kind": "api", "auth": "none",
                   "id_params": [], "flag": "", "object_check": "queued delivery key", "extra_deps": []})

# Public map and open data (app/api/public_data.py): no sign-in, aggregated counts only, off by default.
ROUTES = ROUTES + [
    {"method": "GET", "path": "/api/public/" + p, "kind": "api", "auth": "none", "id_params": [],
     "flag": "PUBLIC_MAP_ENABLED", "object_check": "-", "extra_deps": []}
    for p in ("map", "open-data.json", "open-data.csv")
]

# Policy snapshot import (app/api/policy.py, Track T5), off by default.
ROUTES = ROUTES + [
    {"method": me, "path": "/api/admin/policy/" + p, "kind": "api", "auth": "roles:ADMIN", "id_params": [],
     "flag": "POLICY_VERSIONS_ENABLED", "object_check": "admin only; no case data", "extra_deps": ["_enabled"]}
    for me, p in (("POST", "import"), ("GET", "versions"))
]

# Duplicate suggestions on a case.
ROUTES = ROUTES + [
    {"method": "GET", "path": "/api/grievances/{ref_no}/duplicate-suggestions", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/duplicate-suggestions/decide", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "own department", "extra_deps": []},
]

# Grievance tasks (Track T2 / T3 / T4).
ROUTES = ROUTES + [
    {"method": "GET", "path": "/api/grievances/{ref_no}/tasks", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/tasks", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "MULTI_CATEGORY_ENABLED", "object_check": "own department", "extra_deps": []},
    {"method": "GET", "path": "/api/tasks/{task_id}", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "PATCH", "path": "/api/tasks/{task_id}", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/cancel", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "MULTI_CATEGORY_ENABLED", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/share", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "TASK_ROUTING_ENABLED", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/forward", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "TASK_ROUTING_ENABLED", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/depend", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "TASK_ROUTING_ENABLED", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "GET", "path": "/api/tasks/{task_id}/history", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["task_id"], "flag": "TASK_ROUTING_ENABLED", "object_check": "task belongs to caller's department", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/deadline", "kind": "api",
     "auth": "roles:ADMIN", "id_params": ["task_id"], "flag": "POLICY_APPLY_ENABLED", "object_check": "supervisor or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/grievances/{ref_no}/policy-questions", "kind": "api",
     "auth": "case_viewer", "id_params": ["ref_no"], "flag": "POLICY_FIELDS_ENABLED", "object_check": "citizen own or staff own department", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/policy-answers", "kind": "api",
     "auth": "roles:CITIZEN", "id_params": ["ref_no"], "flag": "POLICY_FIELDS_ENABLED", "object_check": "citizen own case", "extra_deps": []},
    {"method": "GET", "path": "/api/analytics/recurring-hotspots", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": [], "flag": "RECURRING_HOTSPOTS_ENABLED", "object_check": "own department", "extra_deps": []},
    {"method": "GET", "path": "/api/public/charts", "kind": "api",
     "auth": "none", "id_params": [], "flag": "", "object_check": "-", "extra_deps": []},
    {"method": "GET", "path": "/api/staff/charts", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "GET", "path": "/api/attention", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/attention/{flag_id}/clear", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["flag_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/escalations", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/escalations/{review_id}/reject", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["review_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/grievances/{ref_no}/department-suggestion", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "GET", "path": "/api/grievances/{ref_no}/departments", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/departments/{department_id}/remove", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["ref_no", "department_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/escalation-photo", "kind": "api",
     "auth": "roles:CITIZEN", "id_params": ["ref_no"], "flag": "", "object_check": "citizen own case", "extra_deps": []},
    {"method": "POST", "path": "/api/grievances/{ref_no}/take-over", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["ref_no"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/merges", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/incidents/{incident_id}/undo", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["incident_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/transfers", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "POST", "path": "/api/transfers/{approval_id}/send-back", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["approval_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "GET", "path": "/api/worker-flags", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/worker-flags/{flag_id}/clear", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["flag_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
    {"method": "POST", "path": "/api/approval-requests", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": [], "flag": "", "object_check": "own department", "extra_deps": []},
    {"method": "POST", "path": "/api/autonomy/approvals/{approval_id}/withdraw", "kind": "api",
     "auth": "roles:JUNIOR/SENIOR/ADMIN", "id_params": ["approval_id"], "flag": "", "object_check": "own request", "extra_deps": []},
    {"method": "POST", "path": "/api/tasks/{task_id}/plan", "kind": "api",
     "auth": "roles:SENIOR/ADMIN", "id_params": ["task_id"], "flag": "", "object_check": "senior group or admin", "extra_deps": []},
]
