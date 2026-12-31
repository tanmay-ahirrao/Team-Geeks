# What account deletion and retention erase

Code: `app/services/erasure.py`. Checked by `tests/test_erasure_complete.py`.

- **Account deletion** (`POST /api/my/delete-account`, needs `ACCOUNT_DELETION_ENABLED` and no open case): every case of
  that citizen, plus the account itself.
- **Retention** (`python -m scripts.retention --apply`, needs `RETENTION_DAYS` above 0; nothing schedules it): closed
  cases untouched for that long. The account stays.
- **Cases erased by an older version**: `python -m scripts.retention --repair --apply`. Run it once after upgrading.

## Tables

| Table | Erased | Kept, and why |
|---|---|---|
| `grievances` | complaint text, summary, urgency quotes, notes, coordinates, locality, ward or village, landmark, nearby landmark and distance, asset number, geohash, request hash | reference, category, department, taluka, dates, status, scores, flags, GPS accuracy figures: for counts and performance. `citizen_id` is only the account number. The incident token stays, see below |
| `citizen_originals` | whole row (the citizen's own chat words) | |
| `field_tasks` | worker's report or officer's send-back reason | which worker, status, due date: work record |
| `grievance_tasks` | nothing | category, department, assignee, status, due date: work record, no citizen text |
| `grievance_task_history` | nothing | old and new values of the task fields: work record, no citizen text |
| `attention_flags` | nothing | flag kind, departments, staff resolution note: operational review record, no citizen text |
| `escalation_reviews` | nothing | escalation level, review outcome, staff note: operational review record, no citizen text |
| `sla_events` | nothing | SLA stage and timestamps only: no citizen text |
| `worker_flags` | nothing | worker flag reason and clear note: staff operational record, no citizen text |
| `attachments` | whole row: citizen photos and field workers' "after" photos | |
| `photo_evidence` | whole row: capture time, file hash, distance and photo check result | |
| `location_history` | whole row | |
| `status_history` | note | status changes and who made them. A citizen's dispute is marked without their username |
| `notifications` | message, recipient, error; unsent ones are cancelled | channel and status |
| `approval_requests` | payload and reason | action, reviewer, outcome |
| `work_orders` | payload | department, status |
| `webhook_deliveries` | nothing | holds ids, status and an error type name only |
| `sla_alerts` | reason | probability, dates |
| `queue_alerts` | nothing | reference and alert kind only |
| `officer_corrections` | text copy and officer's reason | old and new category or department |
| `citizen_ratings` | comment | stars, for performance figures |
| `decisions` | reason | verdict, rule, confidence |
| `jobs` | error text | job state |
| `learned_examples` | whole row | |
| `incidents` | nothing | area and count shared with other citizens' cases |
| `incident_members` | match reason on this case's row | group membership |
| `consents` | nothing | evidence that consent was given; no free text |
| `sensitive_access_log` | nothing | who opened a confidential case and why: evidence against misuse. The reason is typed by staff |
| `audit_log` | nothing | evidence of what was done. See "Personal data still kept" |
| `users` | name, password, username (becomes `deleted_<id>`), account disabled. Deletion only | id and creation date |
| `user_emails` | whole row. Deletion only | |
| `email_otps` | whole row on deletion. Retention also deletes codes expired longer than `RETENTION_DAYS`, including unfinished sign-ups | |
| `revoked_sessions` | nothing | random session id, needed until the token expires |
| `ag_events` | whole row | |
| `ag_runs` | whole row | |
| `ag_pending` | whole row | |
| `ag_cm_state` | whole row | |
| `ag_reviews` | whole row | |
| `ag_assessments` | whole row | |
| `ag_questions` | whole row | |
| `ag_verify_results` | whole row | |
| `ag_duplicate_pairs` | every pair involving the case | |
| `ag_incident_briefs` | the model's suggested cause, when the case is in the group | counts, areas, references |
| `ag_incident_sends` | nothing | reference and a hash of the account id, so a closure message is not sent twice |
| `ag_insight_digests` | nothing | send dates, no citizen data |
| `categories`, `departments`, `announcements` | nothing | no citizen data |
| `policy_versions` | nothing | imported policy files and the admin who activated them; no citizen data |
| `mock_grievance_history` | nothing | synthetic demo records; the app never writes real cases into it |

## Files and other stores

| Place | What happens |
|---|---|
| Photos on disk | none: photos are stored only in `attachments` |
| `data/.cache/` (search vectors, embeddings) | built from `mock_grievance_history` only |
| `eval/agents/sentinel/generated/` | variants of synthetic seed texts only |
| Server logs | **not erased.** With the console notification provider, messages and recipients are logged. Set log rotation |
| Database backups | **not erased** until rotated out (`BACKUP_KEEP_DAYS`, default 14, for `deploy/backup.sh`; other copies are yours to delete). After restoring a backup, erasures made since it was taken are undone |
| Sent email, department webhooks, AI and translation providers, tracing | **cannot be recalled** from here; follow each provider's retention setting |
| The citizen's own browser | not reachable from the server |

## Personal data still kept (decide with whoever reviews your privacy notice)

- `audit_log`: citizen usernames on sign-in and password reset (a username they chose may be their name or number; email
  sign-ins use a keyed hash), the locality and taluka of a submitted case, and reasons typed by officers, which can
  quote the complaint. Erasing these would change the audit record, so this version does not.
- `sensitive_access_log.reason`: typed by staff.
- `incidents` and `grievances.incident_token`: an area code (geohash of roughly 1 km, or a taluka and locality code)
  shared by the cases in a group.
