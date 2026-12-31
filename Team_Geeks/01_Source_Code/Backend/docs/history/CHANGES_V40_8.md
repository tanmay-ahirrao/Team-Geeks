# v40.8 = v40.7 + PRD Track 8 (judge-visible trace for synthetic demo cases)

## Added
- `POST /api/admin/demo/publish-trace/{ref_no}` (admin). Publishes a sanitised, public Langfuse trace for a
  SYNTHETIC demo case. `?dry_run=true` shows what would be sent and sends nothing.
- A case qualifies only if the console's demo citizen filed it AND its text is one of the fixed demo scenarios.
  Anything else answers 404. Real cases get no record and cannot be published.
- The public trace holds: rule id, verdict, category id, identity-masked / auto-resolve flags, confidence,
  retrieval quality, synthetic past-case ids, and the names of the agent steps (with a blocked flag).
  No text, location, account id, reference number or department. Its trace id is new and random.
- New `app/services/demo_trace.py`; the orchestrator stores the allow-listed fields as an audit row
  (`demo_trace_record`) for demo cases only. No migration, no new package, `app/static/` unchanged.

## How to use
Demo cases loaded before v40.8 have no record: reset them and load again. Then, as admin:

    curl -X POST -H "Authorization: Bearer $TOKEN" \
      https://YOUR-HOST/api/admin/demo/publish-trace/GRV-...?dry_run=true

Remove `?dry_run=true` to publish. The answer's `trace_link` is the link for judges.
Resetting the demo does not delete a trace already in Langfuse.

## Still sent for REAL sensitive or identity-masked cases (private traces, unchanged)
Seen on the wire with the real SDK and a local fake server (`tests/fake_langfuse.py`).
No complaint text, name, phone number, locality or account id was found in the test case.

| Sent | Where |
|---|---|
| Reference number | trace name, root input and metadata, Intake, Auto_Resolve_Decision |
| Trace id = SHA-256 of the reference number | every span |
| Sensitive and identity-masked flags | root metadata |
| Taluka | Intake, RAG retrieval |
| Category id (e.g. C017) | Intake, retrieval, policy gate, auto-resolve |
| Department id | Write_Step assign_department |
| Verdict, rule id and the policy reason sentence (names the kind of concern) | policy gate, agent and write steps |
| Confidence, retrieval quality, text length, past-case ids with similarity and category | retrieval, agent steps |
| Actions taken, status, template id | write steps, Action_Agent_Execution |
| Time of each step | every span |

Also: the response for a real sensitive case still carries `public_trace_link`. It points to the private trace,
so it opens only for people with access to the Langfuse project.

## Found while testing, NOT fixed (decision needed)
A routine case's trace is public. The agent runtime derives the same trace id from the reference number, so if
that case is later handled as sensitive, those agent spans are added to the already public trace.
Reproduced with the tracer classes. The agent runtime is off by default (`AGENTS_ENABLED=false`).

## Unchanged
Routine real cases still get a public trace that includes the reference number and taluka.

## Tests (SQLite, offline)
3,462 passed, 1 failed, 100 skipped. The failure is
`tests/test_rag_evidence.py::test_agents_get_the_same_pack_through_the_copilot`, already noted in v40.7; its file
passes when run alone.
New: `tests/test_v40_8_demo_trace.py`, and the new route in `tests/security/route_matrix.py`.

## Not tested
Live Langfuse (so not that a published link opens without signing in), PostgreSQL, Docker, browser, phone.
