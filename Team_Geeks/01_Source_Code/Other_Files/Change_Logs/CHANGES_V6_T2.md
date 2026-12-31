# V6 Track 2: department isolation (PARTIAL)

## Route table
Generated from the source. "Scoping seen" is a name match, **not an audit**. Paths omit router prefixes.

| Method | Path | Handler | Guard | Scoping seen | Senior |
|---|---|---|---|---|---|
| GET | /{ref}/questions | agents.assessor.api:questions | require_roles(roles.CITIZEN), _enabled | _case, redact | not added |
| POST | /{ref}/answers | agents.assessor.api:answer | require_roles(roles.CITIZEN), _enabled | redact | not added |
| GET | /{ref} | agents.assessor.api:view | require_roles(*roles.CASE_STAFF), _enabled | _case, department_id | not added |
| POST | /{reference_no}/{action} | agents.copilot.api:run | none seen | _case | not added |
| GET | /incidents/{incident_id} | agents.duplicate.api:view | require_roles(*roles.CASE_STAFF), _enabled | _case, _scope, allowed_refs | not added |
| GET | /cases/{ref} | agents.duplicate.api:case_pairs | require_roles(*roles.CASE_STAFF), _enabled | _case, _scope, allowed_refs | not added |
| GET | /questions | agents.insight.api:questions | none seen | none seen | not added |
| POST | /ask | agents.insight.api:ask | none seen | none seen | not added |
| GET | /runs | agents.runtime.api:list_runs | require_roles(*roles.CASE_STAFF) | _scope, own_cases, redact | not added |
| GET | /events/stats | agents.runtime.api:event_stats | require_roles(*roles.CASE_STAFF) | none seen | not added |
| GET | /health | agents.runtime.api:health | require_roles(*roles.CASE_STAFF) | none seen | not added |
| POST | /auth/change-password | api.account:change_password | get_current_user | none seen | not added |
| POST | /auth/logout | api.account:logout | _bearer, get_current_user | none seen | not added |
| POST | /auth/logout-all | api.account:logout_all | get_current_user | none seen | not added |
| PATCH | /auth/me | api.account:update_profile | require_roles(roles.CITIZEN) | none seen | not added |
| POST | /auth/password/forgot | api.account_self:forgot | none seen | none seen | not added |
| POST | /auth/password/reset | api.account_self:reset | none seen | none seen | not added |
| POST | /my/delete-account | api.account_self:delete_account | require_roles(roles.CITIZEN) | _case | not added |
| GET | /departments | api.case_view:departments | filters, require_roles(*roles.CASE_STAFF) | none seen | not added |
| GET | /cases | api.case_view:cases | filters, require_roles(*roles.CASE_STAFF) | none seen | not added |
| GET | /export.csv | api.case_view:export_csv | filters, require_roles(*roles.CASE_STAFF) | _case, department_id | not added |
| GET | /public/charts | api.chart_stats:public_charts | none seen | none seen | not added |
| GET | /staff/charts | api.chart_stats:staff_charts | STAFF | _scope, department_id | not added |
| GET | /cases/{ref} | api.dup_ai:count | _case, require_roles(*roles.CASE_STAFF) | _case | not added |
| POST | /cases/{ref}/check | api.dup_ai:check | _case, require_roles(*roles.CASE_STAFF), limit('dup_ai', 20) | _case | not added |
| POST | /cases/{ref}/decide | api.dup_ai:decide | _case, require_roles(*roles.CASE_STAFF) | _case | not added |
| GET | /auth/email/status | api.email_login:status | none seen | none seen | not added |
| POST | /auth/email/request | api.email_login:request_code | none seen | none seen | not added |
| POST | /auth/email/verify | api.email_login:verify_code | none seen | department_id | not added |
| GET | /health | api.endpoints:health | none seen | none seen | not added |
| GET | /ready | api.endpoints:ready | none seen | none seen | not added |
| GET | /admin/queue-health | api.endpoints:admin_queue_health | require_roles(roles.ADMIN) | none seen | not added |
| POST | /auth/register | api.endpoints:register | none seen | none seen | not added |
| POST | /auth/login | api.endpoints:login | none seen | none seen | not added |
| GET | /auth/me | api.endpoints:me | get_current_user | none seen | not added |
| GET | /categories | api.endpoints:get_categories | none seen | department_id | not added |
| GET | /departments | api.endpoints:get_departments | none seen | _scope, department_id | not added |
| GET | /grievances/history | api.endpoints:get_grievance_history | require_roles(*roles.CASE_STAFF) | _scope, own_history | not added |
| GET | /geo/resolve | api.endpoints:geo_resolve | _ai_limit | none seen | not added |
| GET | /geo/search | api.endpoints:geo_search | require_roles(roles.CITIZEN) | none seen | not added |
| GET | /geo/map-config | api.endpoints:geo_map_config | none seen | none seen | not added |
| POST | /intake/chat | api.endpoints:intake_chat_turn | _ai_limit | none seen | not added |
| POST | /intake/confirm | api.endpoints:intake_confirm_draft | _ai_limit | none seen | not added |
| POST | /intake/voice | api.endpoints:intake_voice | _ai_limit | none seen | not added |
| POST | /grievances/submit | api.endpoints:direct_submit_grievance | _ai_limit | none seen | not added |
| GET | /silent-cases | api.endpoints:silent_cases | require_roles(*roles.CASE_STAFF), _silent_enabled | _case, _scope, allowed_refs | not added |
| POST | /grievances/similar | api.endpoints:similar_complaints | _ai_limit | none seen | not added |
| POST | /grievances/similar/not-same | api.endpoints:similar_not_same | _ai_limit | none seen | not added |
| POST | /translate | api.endpoints:translate_text | _ai_limit | none seen | not added |
| POST | /knowledge | api.endpoints:civic_knowledge | _ai_limit | _scope, department_id | not added |
| POST | /intake/enhance | api.endpoints:enhance_complaint | _ai_limit | none seen | not added |
| POST | /tts | api.endpoints:text_to_speech | _ai_limit | none seen | not added |
| POST | /grievances/{ref_no}/translate | api.endpoints:translate_grievance | _staff_ai_limit | _can_view, _case | not added |
| GET | /grievances/{ref_no}/nearby | api.endpoints:grievance_nearby | require_roles(*roles.CASE_STAFF) | _can_view, _case, department_id | not added |
| GET | /grievances/{ref_no}/location | api.endpoints:grievance_location | require_roles(*roles.CASE_STAFF) | _case | not added |
| POST | /grievances/{ref_no}/location/correct | api.endpoints:grievance_location_correct | require_roles(*roles.CASE_STAFF) | _case | not added |
| GET | /analytics/geo | api.endpoints:analytics_geo | require_roles(roles.ADMIN) | none seen | not added |
| GET | /analytics/equity | api.endpoints:analytics_equity | require_roles(roles.ADMIN) | none seen | not added |
| GET | /analytics/heat | api.endpoints:analytics_heat | require_roles(*roles.CASE_STAFF) | _scope | not added |
| GET | /my/grievances | api.endpoints:my_grievances | require_roles(roles.CITIZEN) | none seen | not added |
| GET | /grievances | api.endpoints:list_grievances | require_roles(*roles.CASE_STAFF) | _scope, department_id, redact | allowed |
| GET | /grievances/{ref_no}/evidence | api.endpoints:get_case_evidence | require_roles(*roles.CASE_STAFF) | _can_view, _case, _scope, department_id | not added |
| GET | /grievances/{ref_no} | api.endpoints:get_grievance_details | current_case_viewer | _can_view, _case, _scope, department_id, own_cases, redact | allowed |
| POST | /grievances/{ref_no}/urgency/lower | api.endpoints:lower_urgency | require_roles(roles.JUNIOR) | _can_view | not added |
| PATCH | /grievances/{ref_no}/status | api.endpoints:update_grievance_status | require_roles(*roles.CASE_STAFF) | _can_view, department_id | allowed |
| PATCH | /grievances/{ref_no}/assign | api.endpoints:reassign_grievance | require_roles(roles.ADMIN) | department_id | not added |
| POST | /grievances/{ref_no}/tasks | api.endpoints:add_case_task | require_roles(*roles.CASE_STAFF), _multi_category_enabled | _can_view, _case, department_id | not added |
| POST | /tasks/{task_id}/share | api.endpoints:share_case_task | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case, department_id | not added |
| POST | /tasks/{task_id}/forward | api.endpoints:forward_case_task | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case, department_id | not added |
| POST | /tasks/{task_id}/depend | api.endpoints:set_case_task_dependency | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case | not added |
| GET | /tasks/{task_id}/history | api.endpoints:get_task_history | require_roles(*roles.CASE_STAFF), _task_routing_enabled | none seen | not added |
| POST | /tasks/{task_id}/deadline | api.endpoints:override_task_deadline | require_roles(roles.ADMIN), _policy_apply_enabled | none seen | not added |
| GET | /grievances/{ref_no}/policy-questions | api.endpoints:get_policy_questions | current_case_viewer, _policy_fields_enabled | _can_view, _case | not added |
| POST | /grievances/{ref_no}/policy-answers | api.endpoints:post_policy_answers | require_roles(roles.CITIZEN), _policy_fields_enabled | _own_grievance | not added |
| POST | /tasks/{task_id}/cancel | api.endpoints:cancel_case_task | require_roles(*roles.CASE_STAFF), _multi_category_enabled | _case | not added |
| POST | /tasks/{task_id}/share | api.endpoints:share_case_task | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case, department_id | not added |
| POST | /tasks/{task_id}/forward | api.endpoints:forward_case_task | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case, department_id | not added |
| POST | /tasks/{task_id}/depend | api.endpoints:set_case_task_dependency | require_roles(*roles.CASE_STAFF), _task_routing_enabled | _case | not added |
| GET | /tasks/{task_id}/history | api.endpoints:get_task_history | require_roles(*roles.CASE_STAFF), _task_routing_enabled | none seen | not added |
| POST | /tasks/{task_id}/deadline | api.endpoints:override_task_deadline | require_roles(roles.ADMIN), _policy_apply_enabled | none seen | not added |
| GET | /grievances/{ref_no}/policy-questions | api.endpoints:get_policy_questions | current_case_viewer, _policy_fields_enabled | _can_view, _case | not added |
| POST | /grievances/{ref_no}/policy-answers | api.endpoints:post_policy_answers | require_roles(roles.CITIZEN), _policy_fields_enabled | _own_grievance | not added |
| GET | /grievances/{ref_no}/tasks | api.endpoints:list_case_tasks | require_roles(*roles.CASE_STAFF) | _can_view, _case, sees | not added |
| GET | /tasks/{task_id} | api.endpoints:get_task | require_roles(*roles.CASE_STAFF) | none seen | not added |
| PATCH | /tasks/{task_id} | api.endpoints:update_task | require_roles(*roles.CASE_STAFF) | none seen | not added |
| POST | /grievances/{ref_no}/dispute | api.endpoints:dispute_resolution | require_roles(roles.CITIZEN) | _own_grievance | not added |
| POST | /grievances/{ref_no}/confirm-resolution | api.endpoints:confirm_resolution | require_roles(roles.CITIZEN) | _own_grievance | not added |
| POST | /grievances/{ref_no}/urgency/raise | api.endpoints:raise_urgency | require_roles(*roles.CASE_STAFF) | _department_case | not added |
| POST | /grievances/{ref_no}/review/reviewed | api.endpoints:mark_flag_reviewed | require_roles(*roles.CASE_STAFF) | _department_case | not added |
| GET | /incidents | api.endpoints:list_incidents | require_roles(*roles.CASE_STAFF) | _scope, allowed_refs, own_cases, sees | not added |
| POST | /incidents/members/{member_id}/confirm | api.endpoints:confirm_duplicate_member | require_roles(*roles.CASE_STAFF) | _scope | not added |
| POST | /incidents/members/{member_id}/reject | api.endpoints:reject_duplicate_member | require_roles(*roles.CASE_STAFF) | none seen | not added |
| GET | /grievances/{ref_no}/duplicate-suggestions | api.endpoints:get_duplicate_suggestions | require_roles(*roles.CASE_STAFF) | _case, _department_case, _scope, allowed_refs, department_id | not added |
| POST | /grievances/{ref_no}/duplicate-suggestions/decide | api.endpoints:decide_duplicate_suggestion | require_roles(*roles.CASE_STAFF) | _department_case | not added |
| GET | /sla/alerts | api.endpoints:get_sla_alerts | require_roles(*roles.CASE_STAFF) | _scope, own_cases, redact | not added |
| POST | /sla/scan | api.endpoints:trigger_sla_scan | require_roles(roles.ADMIN) | _case | not added |
| GET | /analytics/bottlenecks | api.endpoints:get_bottlenecks | require_roles(roles.ADMIN) | none seen | not added |
| GET | /analytics/recurring-hotspots | api.endpoints:get_recurring_hotspots | require_roles(*roles.CASE_STAFF), _recurring_hotspots_enabled | _scope, redact | not added |
| GET | /audit-logs | api.endpoints:get_audit_logs | require_roles(roles.ADMIN) | none seen | not added |
| GET | /admin/users | api.endpoints:admin_list_users | require_roles(roles.ADMIN) | none seen | not added |
| POST | /admin/users | api.endpoints:admin_create_user | require_roles(roles.ADMIN) | department_id | not added |
| PATCH | /admin/users/{user_id} | api.endpoints:admin_update_user | require_roles(roles.ADMIN) | department_id | not added |
| GET | /admin/stats | api.endpoints:admin_stats | require_roles(roles.ADMIN) | none seen | not added |
| POST | /autonomy/run-now | api.endpoints:trigger_autonomy_cycle | require_roles(roles.ADMIN) | none seen | not added |
| GET | /autonomy/approvals | api.endpoints:list_approvals | require_roles(*roles.CASE_STAFF) | _scope, own_cases, redact | not added |
| POST | /autonomy/approvals/{approval_id}/approve | api.endpoints:approve_autonomy_action | require_roles(*roles.CASE_STAFF) | none seen | not added |
| POST | /autonomy/approvals/{approval_id}/reject | api.endpoints:reject_autonomy_action | require_roles(*roles.CASE_STAFF) | none seen | not added |
| POST | /grievances/{ref_no}/flag-wrong-dept | api.endpoints:flag_wrong_department | require_roles(*roles.CASE_STAFF) | _can_view, department_id | not added |
| POST | /grievances/{ref_no}/photo | api.endpoints:upload_photo | require_roles(roles.CITIZEN) | _own_grievance | not added |
| GET | /grievances/{ref_no}/photos | api.endpoints:list_photos | current_case_viewer | _can_view, _case | not added |
| GET | /photos/{photo_id} | api.endpoints:get_photo | current_case_viewer | _can_view, _case | not added |
| GET | /public/stats | api.endpoints:public_transparency_stats | none seen | _case, department_id | not added |
| GET | /analytics/hotspots | api.endpoints:get_taluka_locality_hotspots | require_roles(*roles.CASE_STAFF) | _scope, department_id | not added |
| GET | /export/grievances.csv | api.endpoints:export_grievances_csv | require_roles(*roles.CASE_STAFF) | _scope, department_id | not added |
| GET | /export/equity.csv | api.endpoints:export_equity_csv | require_roles(roles.ADMIN) | none seen | not added |
| GET | /export/hotspots.csv | api.endpoints:export_hotspots_csv | require_roles(roles.ADMIN) | none seen | not added |
| POST | /grievances/{ref_no}/request-sla-extension | api.endpoints:request_sla_extension | require_roles(*roles.CASE_STAFF) | _can_view | not added |
| POST | /grievances/{ref_no}/resolution-photo | api.endpoints:upload_resolution_photo | require_roles(*roles.CASE_STAFF) | _can_view, _scope, redact | not added |
| GET | /admin/diagnostics | api.endpoints:admin_diagnostics | require_roles(roles.ADMIN) | none seen | not added |
| GET | /announcements | api.extras:public_notices | none seen | none seen | not added |
| GET | /admin/announcements | api.extras:admin_notices | require_roles(roles.ADMIN) | none seen | not added |
| POST | /admin/announcements | api.extras:create_notice | require_roles(roles.ADMIN) | none seen | not added |
| PATCH | /admin/announcements/{notice_id} | api.extras:toggle_notice | require_roles(roles.ADMIN) | none seen | not added |
| GET | /admin/demo/status | api.extras:demo_status | require_roles(roles.ADMIN) | _case | not added |
| POST | /admin/demo/load | api.extras:demo_load | require_roles(roles.ADMIN) | _case | not added |
| POST | /admin/demo/publish-trace/{ref_no} | api.extras:demo_publish_trace | require_roles(roles.ADMIN) | _case | not added |
| POST | /admin/demo/reset | api.extras:demo_reset | require_roles(roles.ADMIN) | _case | not added |
| GET | /tasks | api.field:my_tasks | require_roles(roles.WORKER) | none seen | not added |
| POST | /tasks/{task_id}/translate | api.field:translate_task | _worker_ai_limit | none seen | not added |
| GET | /tasks/{task_id}/photos/{photo_id} | api.field:task_photo | require_roles(roles.WORKER) | none seen | not added |
| POST | /tasks/{task_id}/start | api.field:start | require_roles(roles.WORKER) | none seen | not added |
| POST | /tasks/{task_id}/done | api.field:done | require_roles(roles.WORKER) | none seen | not added |
| GET | /cases/{ref} | api.field:case_field | require_roles(*roles.CASE_STAFF) | _case, department_id | not added |
| POST | /cases/{ref}/translate-note | api.field:translate_note | _staff_ai_limit | _case | not added |
| POST | /cases/{ref}/approve | api.field:approve | require_roles(*roles.CASE_STAFF) | _case | not added |
| POST | /cases/{ref}/send-back | api.field:send_back | require_roles(*roles.CASE_STAFF) | _case | not added |
| POST | /cases/{ref}/assign | api.field:assign | require_roles(*roles.CASE_STAFF) | _case, department_id | not added |
| GET | /board | api.field:board | require_roles(*roles.CASE_STAFF) | _can_view, department_id | not added |
| POST | /workers | api.field:add_worker | require_roles(*roles.CASE_STAFF) | department_id | not added |
| GET | /learning/rules | api.learning:learned_rules | require_roles(roles.ADMIN) | none seen | not added |
| POST | /learning/corrections/{correction_id}/reject | api.learning:reject_example | require_roles(roles.ADMIN) | none seen | not added |
| POST | /mock/department-webhook | api.mock_webhook:receive | none seen | none seen | not added |
| GET | /me/email | api.otp:my_email | get_current_user | none seen | not added |
| POST | /me/email/request | api.otp:request_email_code | get_current_user | none seen | not added |
| POST | /me/email/verify | api.otp:verify_email_code | get_current_user | sees | not added |
| POST | /auth/login/verify | api.otp:login_verify | none seen | none seen | not added |
| POST | /auth/login/resend | api.otp:login_resend | none seen | none seen | not added |
| PUT | /admin/users/{user_id}/email | api.otp:admin_set_email | require_roles(roles.ADMIN) | none seen | not added |
| POST | /import | api.policy:import_policy | require_roles(roles.ADMIN) | none seen | not added |
| GET | /versions | api.policy:versions | require_roles(roles.ADMIN) | none seen | not added |
| GET | /public/map | api.public_data:public_map | _months | none seen | not added |
| GET | /public/open-data.json | api.public_data:open_data_json | _months | none seen | not added |
| GET | /public/open-data.csv | api.public_data:open_data_csv | _months | none seen | not added |
| POST | /grievances/{ref_no}/correct-category | api.quality:correct_category | require_roles(*roles.CASE_STAFF) | _can_view | not added |
| GET | /analytics/overrides | api.quality:override_rates | require_roles(roles.ADMIN) | _case | not added |
| GET | /analytics/corrections.csv | api.quality:corrections_csv | require_roles(roles.ADMIN) | none seen | not added |
| POST | /grievances/{ref_no}/rate | api.quality:rate_resolution | require_roles(roles.CITIZEN) | department_id | not added |
| GET | /analytics/satisfaction | api.quality:satisfaction | require_roles(*roles.CASE_STAFF) | department_id | not added |
| GET | /admin/sensitive-access | api.quality:sensitive_access | require_roles(roles.ADMIN) | none seen | not added |
| GET | /my/data-export | api.quality:my_data_export | require_roles(roles.CITIZEN) | none seen | not added |
| GET | /queue | api.queue:queue | require_roles(*roles.CASE_STAFF), _enabled | none seen | not added |
| GET | /queue/alerts | api.queue:alerts | require_roles(*roles.CASE_STAFF), _enabled | none seen | not added |
| GET | / | main:serve_index | none seen | none seen | not added |
| GET | /manifest.webmanifest | main:serve_manifest | none seen | none seen | not added |
| GET | /sw.js | main:serve_sw | none seen | none seen | not added |
| GET | /worker | main:serve_worker | none seen | none seen | not added |
| GET | /junior | main:serve_junior | none seen | none seen | not added |
| GET | /senior | main:serve_senior | none seen | none seen | not added |
| GET | /admin | main:serve_admin | none seen | none seen | not added |
| GET | /officer | main:serve_chooser | none seen | none seen | not added |
| GET | /staff | main:serve_chooser | none seen | none seen | not added |

## Background features (not audited)
Alerts (queue_ranking), notifications, field task sweep, escalation, clustering, SLA predictor, auto assignment (action_agent), agent bus.

## Changed
- staff_scope.py: departments, own_cases, can_see (the one rule).
- _can_view, queue_ranking.sees and quality._staff_can_view now call it.
- tasks.tasks_for_user, search and Track 3 tabs use the group departments.
- roles.py, security.py: SENIOR allowed on list, detail and status update only; every other complaint route stays closed to seniors.
- tests/test_v6_t2_scope.py and v6_t2_routes.txt (new).

## Tests
Not run, at your request. No new result to compare with the earlier baseline (3998 passed, 4 failed, 95 skipped).
Old tests expecting SENIOR to be refused on those three routes, or calling sees() with unsaved objects, may now fail. None were edited.

## Not done or not verified
- Seniors cannot yet use search extras, history, photos, location, approvals, field board, analytics, maps or exports. The staff screens were not changed for seniors.
- Junior scoping in analytics, maps, exports, notifications, audit and agent feeds was not re-audited.
- Other inline department checks remain (case_query, field, assessor, endpoints).
- Task mode off: a secondary-department junior can still change the whole complaint status. This breaks the two-department rule.
- Task mode off has no per-department status to show.
- can_see runs one query per case, so the ranked queue may be slower.
- The requested tests across all 20 departments and every route are not written.
