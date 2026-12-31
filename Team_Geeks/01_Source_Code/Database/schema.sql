CREATE TABLE ag_assessments (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	input_id VARCHAR(40) NOT NULL, 
	factors_json TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (reference_no, input_id)
);

CREATE TABLE ag_cm_state (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(40) NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	last_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (reference_no, action)
);

CREATE TABLE ag_duplicate_pairs (
	id INTEGER NOT NULL, 
	ref_a VARCHAR(50) NOT NULL, 
	ref_b VARCHAR(50) NOT NULL, 
	verdict VARCHAR(10) NOT NULL, 
	judged_by VARCHAR(8) NOT NULL, 
	quote_a TEXT NOT NULL, 
	quote_b TEXT NOT NULL, 
	incident_id INTEGER, 
	joiner_ref VARCHAR(50), 
	raise_pending BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (ref_a, ref_b)
);

CREATE TABLE ag_events (
	id INTEGER NOT NULL, 
	type VARCHAR(60) NOT NULL, 
	reference_no VARCHAR(50), 
	payload_json TEXT NOT NULL, 
	dedupe_key VARCHAR(160) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	available_at DATETIME NOT NULL, 
	attempts INTEGER NOT NULL, 
	error VARCHAR(120), 
	claimed_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (dedupe_key)
);

CREATE TABLE ag_pending (
	id INTEGER NOT NULL, 
	approval_id INTEGER NOT NULL, 
	tool_name VARCHAR(60) NOT NULL, 
	agent VARCHAR(60) NOT NULL, 
	agent_version VARCHAR(20) NOT NULL, 
	reference_no VARCHAR(50), 
	args_json TEXT NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	error VARCHAR(60), 
	trace_id VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	executed_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE ag_questions (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	factors_json TEXT NOT NULL, 
	answers_json TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE ag_reviews (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	input_id VARCHAR(60) NOT NULL, 
	kind VARCHAR(8) NOT NULL, 
	codes VARCHAR(80) NOT NULL, 
	decision VARCHAR(12) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (reference_no, input_id, kind)
);

CREATE TABLE ag_runs (
	id INTEGER NOT NULL, 
	agent VARCHAR(60) NOT NULL, 
	version VARCHAR(20) NOT NULL, 
	event_id INTEGER, 
	event_type VARCHAR(60), 
	reference_no VARCHAR(50), 
	mode VARCHAR(10) NOT NULL, 
	outcome VARCHAR(12) NOT NULL, 
	steps INTEGER NOT NULL, 
	model_calls INTEGER NOT NULL, 
	duration_ms INTEGER NOT NULL, 
	started_at DATETIME NOT NULL, 
	actions_json TEXT NOT NULL, 
	summary VARCHAR(200), 
	trace_id VARCHAR(64), 
	PRIMARY KEY (id)
);

CREATE TABLE ag_verify_results (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(40) NOT NULL, 
	verdict VARCHAR(20) NOT NULL, 
	reasons VARCHAR(200) NOT NULL, 
	explanation VARCHAR(300) NOT NULL, 
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE announcements (
	id INTEGER NOT NULL, 
	title_mr VARCHAR(200), 
	title_hi VARCHAR(200), 
	title_en VARCHAR(200), 
	body_mr TEXT, 
	body_hi TEXT, 
	body_en TEXT, 
	taluka VARCHAR(100), 
	locality VARCHAR(150), 
	category_id VARCHAR(50), 
	starts_at DATETIME, 
	ends_at DATETIME, 
	active BOOLEAN, 
	created_by VARCHAR(80), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE approval_requests (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	action_type VARCHAR(60) NOT NULL, 
	payload_json TEXT NOT NULL, 
	reason TEXT NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	requested_by VARCHAR(80) NOT NULL, 
	reviewed_by VARCHAR(80), 
	reviewed_at DATETIME, 
	approver_id INTEGER, 
	decision_note VARCHAR(400), 
	decided_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE attachments (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	task_id INTEGER, 
	content_type VARCHAR(40) NOT NULL, 
	data BLOB NOT NULL, 
	phash VARCHAR(32), 
	analysis_json TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE attention_flags (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	flag_type VARCHAR(20) NOT NULL, 
	departments VARCHAR(400) DEFAULT '' NOT NULL, 
	created_at DATETIME NOT NULL, 
	renotified_at DATETIME, 
	released_to INTEGER, 
	resolved_at DATETIME, 
	resolved_by VARCHAR(80), 
	note VARCHAR(400), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_attention_ref_type UNIQUE (reference_no, flag_type)
);

CREATE TABLE audit_log (
	id INTEGER NOT NULL, 
	timestamp DATETIME, 
	actor VARCHAR(100) NOT NULL, 
	agent_name VARCHAR(100), 
	model_name VARCHAR(100), 
	tool_action VARCHAR(100) NOT NULL, 
	affected_record VARCHAR(100) NOT NULL, 
	confidence FLOAT, 
	policy_rule VARCHAR(100), 
	summary TEXT NOT NULL, 
	trace_id VARCHAR(100), 
	PRIMARY KEY (id)
);

CREATE TABLE categories (
	category_id VARCHAR(50) NOT NULL, 
	category VARCHAR(100) NOT NULL, 
	subcategory VARCHAR(150) NOT NULL, 
	responsible_department_id VARCHAR(50) NOT NULL, 
	responsible_department VARCHAR(150), 
	default_assignee VARCHAR(150) NOT NULL, 
	sla_days INTEGER NOT NULL, 
	sensitive BOOLEAN NOT NULL, 
	identity_hiding BOOLEAN NOT NULL, 
	default_priority VARCHAR(20) NOT NULL, 
	auto_resolution_allowed BOOLEAN NOT NULL, 
	policy_note TEXT, 
	PRIMARY KEY (category_id), 
	FOREIGN KEY(responsible_department_id) REFERENCES departments (department_id)
);

CREATE TABLE citizen_originals (
	reference_no VARCHAR(50) NOT NULL, 
	text TEXT NOT NULL, 
	PRIMARY KEY (reference_no)
);

CREATE TABLE citizen_ratings (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	citizen_id VARCHAR(50) NOT NULL, 
	stars INTEGER NOT NULL, 
	comment VARCHAR(300), 
	department_id VARCHAR(50), 
	category_id VARCHAR(50), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE consents (
	id INTEGER NOT NULL, 
	citizen_id VARCHAR(50) NOT NULL, 
	reference_no VARCHAR(50), 
	purpose VARCHAR(60) NOT NULL, 
	notice_version VARCHAR(20) NOT NULL, 
	language VARCHAR(20), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE decisions (
	id INTEGER NOT NULL, 
	complaint_id VARCHAR(50) NOT NULL, 
	category_id VARCHAR(50), 
	department_id VARCHAR(50), 
	verdict VARCHAR(40) NOT NULL, 
	confidence FLOAT NOT NULL, 
	rule_id VARCHAR(100), 
	reason TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(complaint_id) REFERENCES grievances (reference_no)
);

CREATE TABLE departments (
	department_id VARCHAR(50) NOT NULL, 
	department_name VARCHAR(150) NOT NULL, 
	service_scope TEXT NOT NULL, 
	jurisdiction_type VARCHAR(50) NOT NULL, 
	jurisdiction_mapping TEXT NOT NULL, 
	contact_email_demo VARCHAR(100) NOT NULL, 
	contact_channel VARCHAR(50) NOT NULL, 
	mock_webhook_id VARCHAR(100) NOT NULL, 
	is_real_contact BOOLEAN NOT NULL, 
	notes TEXT, 
	PRIMARY KEY (department_id)
);

CREATE TABLE email_otps (
	id INTEGER NOT NULL, 
	purpose VARCHAR(20) NOT NULL, 
	user_id INTEGER NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	code_hash VARCHAR(64) NOT NULL, 
	attempts INTEGER NOT NULL, 
	created_at DATETIME, 
	expires_at DATETIME NOT NULL, 
	used_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE escalation_reviews (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	level VARCHAR(10) NOT NULL, 
	reason TEXT NOT NULL, 
	photo_id INTEGER, 
	created_at DATETIME NOT NULL, 
	due_at DATETIME NOT NULL, 
	closed_at DATETIME, 
	outcome VARCHAR(20), 
	closed_by VARCHAR(80), 
	note VARCHAR(500), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_escalation_level UNIQUE (reference_no, level)
);

CREATE TABLE field_tasks (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	task_id INTEGER, 
	worker_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	due_at DATETIME NOT NULL, 
	note VARCHAR(500), 
	assignment_mode VARCHAR(10) DEFAULT 'AUTO' NOT NULL, 
	assigned_by VARCHAR(100), 
	assigned_at DATETIME, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (task_id), 
	FOREIGN KEY(task_id) REFERENCES grievance_tasks (id) ON DELETE CASCADE
);

CREATE TABLE grievance_task_history (
	id INTEGER NOT NULL, 
	task_id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	actor VARCHAR(100) NOT NULL, 
	field VARCHAR(30) NOT NULL, 
	from_value VARCHAR(150), 
	to_value VARCHAR(150), 
	reason VARCHAR(200), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_id) REFERENCES grievance_tasks (id) ON DELETE CASCADE
);

CREATE TABLE grievance_tasks (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	category_id VARCHAR(50) NOT NULL, 
	department_id VARCHAR(50), 
	assignee VARCHAR(150), 
	status VARCHAR(50) NOT NULL, 
	due_date DATETIME, 
	depends_on_task_id INTEGER, 
	shared_from_task_id INTEGER, 
	transfer_locked BOOLEAN DEFAULT '0' NOT NULL, 
	deadline_overridden BOOLEAN DEFAULT '0' NOT NULL, 
	deadline_override_flagged BOOLEAN DEFAULT '0' NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_grievance_task_ref_cat_dept UNIQUE (reference_no, category_id, department_id), 
	FOREIGN KEY(reference_no) REFERENCES grievances (reference_no) ON DELETE CASCADE, 
	FOREIGN KEY(depends_on_task_id) REFERENCES grievance_tasks (id) ON DELETE SET NULL, 
	FOREIGN KEY(shared_from_task_id) REFERENCES grievance_tasks (id) ON DELETE SET NULL
);

CREATE TABLE grievances (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	citizen_id VARCHAR(50) NOT NULL, 
	raw_text TEXT NOT NULL, 
	normalized_text TEXT, 
	language VARCHAR(20) NOT NULL, 
	category_id VARCHAR(50), 
	department_id VARCHAR(50), 
	secondary_department_id VARCHAR(50), 
	taluka VARCHAR(100), 
	locality VARCHAR(100), 
	urgency_level VARCHAR(20), 
	priority VARCHAR(20), 
	factor_scores TEXT, 
	urgency_evidence TEXT, 
	urgency_confidence FLOAT, 
	needs_review BOOLEAN NOT NULL, 
	review_reason VARCHAR(80), 
	urgency_override VARCHAR(4), 
	urgency_override_inputs TEXT, 
	status VARCHAR(50), 
	geohash VARCHAR(24), 
	incident_token VARCHAR(120), 
	citizen_flagged_recurring BOOLEAN NOT NULL, 
	recurrence_verified BOOLEAN NOT NULL, 
	recurrence_note TEXT, 
	confidence FLOAT, 
	policy_verdict VARCHAR(50), 
	policy_rule VARCHAR(100), 
	identity_mask BOOLEAN, 
	sentiment VARCHAR(50), 
	summary TEXT, 
	ai_auto_closed BOOLEAN, 
	assigned_to VARCHAR(150), 
	created_at DATETIME, 
	updated_at DATETIME, 
	due_date DATETIME, 
	owner_user_id INTEGER, 
	reroute_count INTEGER DEFAULT '0' NOT NULL, 
	latitude FLOAT, 
	longitude FLOAT, 
	location_accuracy_m FLOAT, 
	location_source VARCHAR(20), 
	idempotency_key VARCHAR(64), 
	idempotency_hash VARCHAR(64), 
	location_flag VARCHAR(60), 
	location_needs_review BOOLEAN NOT NULL, 
	location_confirmed_by VARCHAR(20), 
	landmark VARCHAR(160), 
	location_captured_at DATETIME, 
	capture_seconds FLOAT, 
	original_latitude FLOAT, 
	original_longitude FLOAT, 
	original_accuracy_m FLOAT, 
	original_source VARCHAR(20), 
	answers_json TEXT, 
	asked_fields_json TEXT, 
	owner_level VARCHAR(20) DEFAULT 'OFFICER' NOT NULL, 
	escalation_due_at DATETIME, 
	human_intervention_required BOOLEAN DEFAULT '0' NOT NULL, 
	processed_escalation_triggers_json TEXT, 
	location_reviewed_by VARCHAR(100), 
	location_reviewed_at DATETIME, 
	ward_or_village VARCHAR(100), 
	nearby_landmark VARCHAR(160), 
	nearby_landmark_m FLOAT, 
	asset_number VARCHAR(40), 
	asset_verified BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_grievance_citizen_idem UNIQUE (citizen_id, idempotency_key), 
	FOREIGN KEY(category_id) REFERENCES categories (category_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE TABLE incident_members (
	id INTEGER NOT NULL, 
	incident_id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	similarity FLOAT NOT NULL, 
	status VARCHAR(50), 
	confirmed_by VARCHAR(100), 
	confirmed_at DATETIME, 
	raise_on_confirm BOOLEAN DEFAULT '0' NOT NULL, 
	ai_says_different BOOLEAN DEFAULT '0' NOT NULL, 
	location_verdict VARCHAR(12), 
	match_reason VARCHAR(200), 
	task_id INTEGER, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_incident_member_pair UNIQUE (incident_id, grievance_id), 
	FOREIGN KEY(incident_id) REFERENCES incidents (id), 
	FOREIGN KEY(task_id) REFERENCES grievance_tasks (id) ON DELETE SET NULL
);

CREATE TABLE incidents (
	id INTEGER NOT NULL, 
	root_grievance_id VARCHAR(50) NOT NULL, 
	category_id VARCHAR(50) NOT NULL, 
	taluka VARCHAR(100) NOT NULL, 
	locality VARCHAR(100) NOT NULL, 
	geohash VARCHAR(24), 
	incident_token VARCHAR(120), 
	report_count INTEGER NOT NULL, 
	status VARCHAR(50), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE jobs (
	id INTEGER NOT NULL, 
	complaint_id VARCHAR(50) NOT NULL, 
	type VARCHAR(40) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	priority INTEGER NOT NULL, 
	attempts INTEGER NOT NULL, 
	run_after DATETIME NOT NULL, 
	locked_at DATETIME, 
	locked_by VARCHAR(80), 
	last_error TEXT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_jobs_complaint_type UNIQUE (complaint_id, type), 
	FOREIGN KEY(complaint_id) REFERENCES grievances (reference_no)
);

CREATE TABLE learned_examples (
	id INTEGER NOT NULL, 
	complaint_id VARCHAR(50), 
	category_id VARCHAR(50) NOT NULL, 
	clean_text TEXT NOT NULL, 
	approved_by VARCHAR(100) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	indexed_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(complaint_id) REFERENCES grievances (reference_no)
);

CREATE TABLE location_history (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	latitude FLOAT NOT NULL, 
	longitude FLOAT NOT NULL, 
	accuracy_m FLOAT, 
	source VARCHAR(20) NOT NULL, 
	actor VARCHAR(100) NOT NULL, 
	note TEXT, 
	captured_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE mock_grievance_history (
	grievance_id VARCHAR(50) NOT NULL, 
	complaint_text TEXT NOT NULL, 
	category_id VARCHAR(50) NOT NULL, 
	category VARCHAR(100) NOT NULL, 
	subcategory VARCHAR(150) NOT NULL, 
	department_id VARCHAR(50) NOT NULL, 
	broad_location_taluka VARCHAR(100) NOT NULL, 
	broad_location_locality VARCHAR(100) NOT NULL, 
	submission_date VARCHAR(50) NOT NULL, 
	resolution_date VARCHAR(50), 
	status VARCHAR(50) NOT NULL, 
	resolution_text TEXT, 
	citizen_feedback TEXT, 
	priority VARCHAR(20) NOT NULL, 
	sla_days INTEGER NOT NULL, 
	sensitive BOOLEAN NOT NULL, 
	identity_hiding BOOLEAN NOT NULL, 
	resolution_actor VARCHAR(50), 
	ai_auto_closed BOOLEAN NOT NULL, 
	data_origin VARCHAR(50), 
	PRIMARY KEY (grievance_id), 
	FOREIGN KEY(category_id) REFERENCES categories (category_id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id)
);

CREATE TABLE notifications (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	channel VARCHAR(50) NOT NULL, 
	recipient VARCHAR(100) NOT NULL, 
	message TEXT NOT NULL, 
	status VARCHAR(50), 
	idempotency_key VARCHAR(120), 
	attempts INTEGER NOT NULL, 
	last_error TEXT, 
	next_retry_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE officer_corrections (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	original_value VARCHAR(50), 
	corrected_value VARCHAR(50) NOT NULL, 
	officer VARCHAR(100) NOT NULL, 
	reason VARCHAR(200), 
	status VARCHAR(20) NOT NULL, 
	approval_id INTEGER, 
	text_snapshot TEXT, 
	created_at DATETIME, 
	resolved_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE photo_evidence (
	attachment_id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	original_sha256 VARCHAR(64), 
	captured_at DATETIME, 
	distance_m INTEGER, 
	location_source VARCHAR(10), 
	verdict VARCHAR(12), 
	result_json TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (attachment_id), 
	FOREIGN KEY(attachment_id) REFERENCES attachments (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE policy_versions (
	id INTEGER NOT NULL, 
	label VARCHAR(30) NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	snapshot TEXT NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	activated_by VARCHAR(100) NOT NULL, 
	activated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (label)
);

CREATE TABLE queue_alerts (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (reference_no, kind)
);

CREATE TABLE revoked_sessions (
	jti VARCHAR(40) NOT NULL, 
	user_id INTEGER NOT NULL, 
	expires_at DATETIME NOT NULL, 
	revoked_at DATETIME, 
	PRIMARY KEY (jti), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE sensitive_access_log (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	staff_username VARCHAR(100) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	action VARCHAR(40) NOT NULL, 
	reason VARCHAR(200), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE sla_alerts (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	breach_probability FLOAT NOT NULL, 
	reason TEXT NOT NULL, 
	due_date DATETIME NOT NULL, 
	status VARCHAR(50), 
	acknowledged_by VARCHAR(100), 
	created_at DATETIME, 
	PRIMARY KEY (id)
);

CREATE TABLE sla_events (
	id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	stage VARCHAR(20) NOT NULL, 
	due_at DATETIME NOT NULL, 
	fired_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sla_event UNIQUE (reference_no, stage, due_at)
);

CREATE TABLE status_history (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	from_status VARCHAR(50), 
	to_status VARCHAR(50) NOT NULL, 
	actor VARCHAR(100) NOT NULL, 
	note TEXT, 
	timestamp DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE user_emails (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	verified_at DATETIME, 
	verified_via VARCHAR(10), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE users (
	id INTEGER NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	full_name VARCHAR(150) NOT NULL, 
	password_hash VARCHAR(300) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	department_id VARCHAR(50), 
	reports_to INTEGER, 
	is_active BOOLEAN NOT NULL, 
	created_at DATETIME, 
	token_version INTEGER DEFAULT '0' NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(department_id) REFERENCES departments (department_id), 
	CONSTRAINT fk_users_reports_to FOREIGN KEY(reports_to) REFERENCES users (id)
);

CREATE TABLE webhook_deliveries (
	id INTEGER NOT NULL, 
	"key" VARCHAR(120) NOT NULL, 
	work_order_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	attempts INTEGER NOT NULL, 
	next_attempt_at DATETIME NOT NULL, 
	last_error VARCHAR(200), 
	delivered_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE ("key")
);

CREATE TABLE work_orders (
	id INTEGER NOT NULL, 
	grievance_id VARCHAR(50) NOT NULL, 
	department_id VARCHAR(50) NOT NULL, 
	assignee VARCHAR(150) NOT NULL, 
	mock_webhook_id VARCHAR(100) NOT NULL, 
	payload TEXT NOT NULL, 
	status VARCHAR(50), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_work_order_grievance_dept UNIQUE (grievance_id, department_id), 
	FOREIGN KEY(grievance_id) REFERENCES grievances (reference_no)
);

CREATE TABLE worker_flags (
	id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	reference_no VARCHAR(50) NOT NULL, 
	reason VARCHAR(200) NOT NULL, 
	due_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	cleared_by VARCHAR(80), 
	cleared_at DATETIME, 
	clear_reason VARCHAR(400), 
	PRIMARY KEY (id)
);

CREATE INDEX ix_ag_assessments_reference_no ON ag_assessments (reference_no);

CREATE INDEX ix_ag_cm_state_reference_no ON ag_cm_state (reference_no);

CREATE INDEX ix_ag_duplicate_pairs_incident_id ON ag_duplicate_pairs (incident_id);

CREATE INDEX ix_ag_duplicate_pairs_ref_a ON ag_duplicate_pairs (ref_a);

CREATE INDEX ix_ag_duplicate_pairs_ref_b ON ag_duplicate_pairs (ref_b);

CREATE INDEX ix_ag_events_claim ON ag_events (status, type, available_at);

CREATE INDEX ix_ag_events_reference_no ON ag_events (reference_no);

CREATE INDEX ix_ag_events_status ON ag_events (status);

CREATE INDEX ix_ag_events_type ON ag_events (type);

CREATE UNIQUE INDEX ix_ag_pending_approval_id ON ag_pending (approval_id);

CREATE INDEX ix_ag_pending_reference_no ON ag_pending (reference_no);

CREATE INDEX ix_ag_pending_status ON ag_pending (status);

CREATE UNIQUE INDEX ix_ag_questions_reference_no ON ag_questions (reference_no);

CREATE INDEX ix_ag_reviews_reference_no ON ag_reviews (reference_no);

CREATE INDEX ix_ag_runs_agent ON ag_runs (agent);

CREATE INDEX ix_ag_runs_event_agent ON ag_runs (event_id, agent);

CREATE INDEX ix_ag_runs_event_id ON ag_runs (event_id);

CREATE INDEX ix_ag_runs_reference_no ON ag_runs (reference_no);

CREATE INDEX ix_ag_runs_started_at ON ag_runs (started_at);

CREATE INDEX ix_ag_verify_results_reference_no ON ag_verify_results (reference_no);

CREATE INDEX ix_approval_requests_grievance_id ON approval_requests (grievance_id);

CREATE INDEX ix_approval_requests_status ON approval_requests (status);

CREATE INDEX ix_attachments_grievance_id ON attachments (grievance_id);

CREATE INDEX ix_attachments_phash ON attachments (phash);

CREATE INDEX ix_attention_flags_reference_no ON attention_flags (reference_no);

CREATE INDEX ix_citizen_ratings_citizen_id ON citizen_ratings (citizen_id);

CREATE INDEX ix_citizen_ratings_department_id ON citizen_ratings (department_id);

CREATE UNIQUE INDEX ix_citizen_ratings_reference_no ON citizen_ratings (reference_no);

CREATE INDEX ix_consents_citizen_id ON consents (citizen_id);

CREATE INDEX ix_consents_reference_no ON consents (reference_no);

CREATE INDEX ix_decisions_complaint_id ON decisions (complaint_id);

CREATE INDEX ix_email_otps_created_at ON email_otps (created_at);

CREATE INDEX ix_email_otps_email ON email_otps (email);

CREATE INDEX ix_email_otps_purpose ON email_otps (purpose);

CREATE INDEX ix_email_otps_user_id ON email_otps (user_id);

CREATE INDEX ix_escalation_reviews_reference_no ON escalation_reviews (reference_no);

CREATE INDEX ix_field_tasks_reference_no ON field_tasks (reference_no);

CREATE INDEX ix_field_tasks_worker_id ON field_tasks (worker_id);

CREATE INDEX ix_grievance_task_history_reference_no ON grievance_task_history (reference_no);

CREATE INDEX ix_grievance_task_history_task_id ON grievance_task_history (task_id);

CREATE INDEX ix_grievance_tasks_department_id ON grievance_tasks (department_id);

CREATE INDEX ix_grievance_tasks_depends_on_task_id ON grievance_tasks (depends_on_task_id);

CREATE INDEX ix_grievances_citizen_id ON grievances (citizen_id);

CREATE INDEX ix_grievances_created_at ON grievances (created_at);

CREATE INDEX ix_grievances_department_id ON grievances (department_id);

CREATE INDEX ix_grievances_geohash ON grievances (geohash);

CREATE INDEX ix_grievances_idempotency_key ON grievances (idempotency_key);

CREATE INDEX ix_grievances_incident_token ON grievances (incident_token);

CREATE UNIQUE INDEX ix_grievances_reference_no ON grievances (reference_no);

CREATE INDEX ix_grievances_secondary_department_id ON grievances (secondary_department_id);

CREATE INDEX ix_grievances_status ON grievances (status);

CREATE INDEX ix_incident_members_task_id ON incident_members (task_id);

CREATE INDEX ix_jobs_claim ON jobs (status, priority, run_after, created_at);

CREATE INDEX ix_jobs_complaint_id ON jobs (complaint_id);

CREATE INDEX ix_learned_examples_category_id ON learned_examples (category_id);

CREATE INDEX ix_learned_examples_complaint_id ON learned_examples (complaint_id);

CREATE INDEX ix_location_history_grievance_id ON location_history (grievance_id);

CREATE UNIQUE INDEX ix_notifications_idempotency_key ON notifications (idempotency_key);

CREATE INDEX ix_officer_corrections_approval_id ON officer_corrections (approval_id);

CREATE INDEX ix_officer_corrections_reference_no ON officer_corrections (reference_no);

CREATE INDEX ix_photo_evidence_grievance_id ON photo_evidence (grievance_id);

CREATE INDEX ix_photo_evidence_original_sha256 ON photo_evidence (original_sha256);

CREATE INDEX ix_queue_alerts_reference_no ON queue_alerts (reference_no);

CREATE INDEX ix_revoked_sessions_expires_at ON revoked_sessions (expires_at);

CREATE INDEX ix_revoked_sessions_user_id ON revoked_sessions (user_id);

CREATE INDEX ix_sensitive_access_log_reference_no ON sensitive_access_log (reference_no);

CREATE INDEX ix_sla_events_reference_no ON sla_events (reference_no);

CREATE INDEX ix_user_emails_email ON user_emails (email);

CREATE UNIQUE INDEX ix_user_emails_user_id ON user_emails (user_id);

CREATE INDEX ix_users_reports_to ON users (reports_to);

CREATE UNIQUE INDEX ix_users_username ON users (username);

CREATE INDEX ix_worker_flags_reference_no ON worker_flags (reference_no);

CREATE INDEX ix_worker_flags_worker_id ON worker_flags (worker_id);

