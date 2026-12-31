# v40.9 = v40.8 + PRD Track 9 (tests that fail depending on order)

Only test files changed. No app code, no `app/static/`, no migration, no new package.
No retry or skip was added and no assertion was changed.

## NOT RUN
The full suite and the two tests themselves were not run: fastapi and SQLAlchemy were not installed and
package installs were off. The causes below come from reading the code. Run the commands at the end.

## `test_agents_get_the_same_pack_through_the_copilot`
Cause: agent tests call `ports.reset()` in teardown. The app wires the ports once, when it is imported, so
every later test in the same process saw the copilot unwired (its route answers 404).
Fix: `tests/agents/conftest.py` saves all six tracks' ports before each agent test and restores them after.

## `test_insight_metrics_values`
Cause: it measured every non-sensitive case in Umri. `test_geo_features` leaves five resolved Umri cases
(12 hours each), so if that file ran first the average was about 1.08 days instead of 4.
Fix: the test measures only its own cases, plus a second one in Mukhed to show the taluka filter still works.

## Checked
- With the real copilot ports module: unwired after a reset without the new fixture, wired with it.
- Both edited files compile.

## Not tested
The two tests, the full suite, 10 runs each, PostgreSQL.

## To verify
    for i in $(seq 10); do python -m pytest "tests/agents/wiring/test_wiring.py::test_insight_metrics_values" \
      "tests/test_rag_evidence.py::test_agents_get_the_same_pack_through_the_copilot" -q || break; done
    # each one alone
    python -m pytest "tests/agents/wiring/test_wiring.py::test_insight_metrics_values" -q
    python -m pytest "tests/test_rag_evidence.py::test_agents_get_the_same_pack_through_the_copilot" -q
    # the orders that failed
    python -m pytest tests/agents tests/test_rag_evidence.py -q
    python -m pytest tests/test_geo_features.py tests/agents/wiring -q
    # full suite, twice
    python -m pytest tests -q && python -m pytest tests -q
