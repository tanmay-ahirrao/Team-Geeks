# T10: Prompt injection and privacy (Extension 2) (30 Dec 2026)

Built on `v4` (T0B + T1 + T2 + T3 + T4 + T5 + T6 + T7 + T8 + T9 + T11). Not pushed or deployed.

## Changed
- `app/services/prompt_injection.py` (new):
  - `detect(text)`: detects instruction-override, privilege-escalation, and forced-action patterns in complaint/chat text.
  - `log_if_detected(db, text, reference_no, source)`: writes a non-PII `AuditLog` (`tool_action="prompt_injection_blocked"`, `policy_rule="RULE_PROMPT_INJECTION_DATA_ONLY"`) without logging citizen identity, location, or raw complaint text.
- `app/services/grievance_processor.py` & `app/api/endpoints.py` (`/api/intake/chat`): invokes `prompt_injection.log_if_detected()` while keeping the real complaint and enforcing all authorization/policy checks in code.
- `tests/test_t10_prompt_injection_privacy.py`: 2 tests verifying that a water complaint asking for admin access proceeds as a water complaint (`C003`/`C004`/`C005`) with permissions unchanged and non-PII audit logging, and that chat/sensitive/public-trace paths keep sensitive cases masked and free of public trace links.

## No migration / No new flag
No schema changes; security guard is always active.

## Tests (SQLite, Windows, Python 3.12.10)
- `tests/test_t10_prompt_injection_privacy.py`, `tests/agents/sentinel/test_sentinel.py`, `tests/test_privacy_chat_words.py`: **15 passed, 0 failed**.

## Not tested
Full 168-file suite re-run after T10, PostgreSQL, live browser UI.
