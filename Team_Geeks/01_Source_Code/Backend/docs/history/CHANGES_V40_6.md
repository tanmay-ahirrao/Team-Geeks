# v40.6 = v40.5 + fixes for what v40.5 left wrong

## Fixed
- "Road light off" in Hindi (सड़क की बत्ती / लाइट) went to Roads (C001). Now C009.
- "Water supply has stopped / been cut off", "water has stopped coming" now recognised as a water supply
  report, so these group with other water reports.
- Safety: a fallen or hanging wire at a street light or pole was handled automatically unless the text
  mentioned electricity. Now held (C010) in Hindi, Marathi, English and romanised forms.
- Tests added to tests/test_track5_routing_grouping.py.
No database, API or app/static/ change. No new package.

## Results
- Tests (SQLite, offline): 3,396 passed, 2 failed, 100 skipped. The 2 are the same
  tests/security/test_demo_repair.py log-capture failures seen on untouched v40.4.
- Routing evaluation unchanged: dev 67/68, test 65/68, fresh 30/44.

## Limits
- The wire rule is keyword-based and will miss other wordings.
- A sentence naming both a broken road and a dead light is filed under the road only.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.

---

# PRD Track 6: audit log actor (added to v40.6, same version number)

## Problem (reproduced, offline)
AI audit rows were written as AI_WORKER, AI_ACTION_AGENT, AI_DUPLICATE_ENGINE, AI_AGENT:<name> and others.

## Changed
- app/db/models.py: at insert time those names become actor AI_SYSTEM; the old name is kept in agent_name
  (an agent_name already set is not replaced). A new AI actor name must be added to AI_ACTOR_NAMES.
- /audit-logs now returns model_name.
- Duplicate engine rows record "rules", or the hosted embedding model when it was used.
- tests/test_track6_audit_actor.py (new). Lookups in tests/test_agent_write.py and
  tests/agents/runtime/test_runtime_platform.py now ask for actor AI_SYSTEM plus agent_name.

No migration (both columns already exist). Old rows are not rewritten. No app/static/ change.

## Not changed
- Case status history keeps its names: it is the case timeline, and code filters on those names.
- SYSTEM, TOKEN_SERVICE, API_SUBMIT, OBSERVABILITY and people keep their names.
- Some other rule-based rows still have no model_name.

## Page change to make (app/static/staff_app.js, audit table)
The actor column will now read AI_SYSTEM. Show agent_name and model_name next to it.

## Results
Tests (SQLite, offline, in 8 batches): 3,423 passed, 0 failed, 100 skipped.

## Not tested
PostgreSQL, live Sarvam or hosted embeddings, Langfuse, Docker, browser.
