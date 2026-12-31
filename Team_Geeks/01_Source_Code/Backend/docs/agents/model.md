# Track I: Model layer

**What it does.** `app/agents/model/client.py`: `SarvamModelClient.complete_json(...)` returns a dict that validates against the
schema or raises `ModelUnavailable` (no key, circuit open, rate limited, timeout, network/HTTP error) or `ModelInvalidOutput`
(answered, but not schema-valid even after one repair retry). JSON-only prompting (complaint text only inside the `data`
field), per-call token cap, total time budget across both attempts, a client-side rate limiter that refuses instead of
sleeping, and a circuit breaker (5 consecutive failures open it for 60 s; one trial call when half-open). No key means
`ModelUnavailable` at once, with no HTTP call. Logs hold error class names and counters only.

**Wiring.** The platform never imports this package: `app/agents/loader.py` finds `model/client.py::make_model_client` and injects one
shared client (so the breaker keeps its state). Missing or broken means every agent runs in its no-model mode.
`AGENTS_MODE=fixed` forces that; `/api/agents/runtime/health` shows breaker state and counters (never the key).

**Flags / settings.** `AGENTS_MODE` (`auto|live|fixed`), `AGENTS_MODEL_TIMEOUT_S`, `AGENTS_MODEL_MAX_TOKENS`,
`AGENTS_MODEL_BREAKER_FAILURES`, `AGENTS_MODEL_BREAKER_SECONDS`, `AGENTS_MODEL_RATE_PER_MIN`. Key: `SARVAM_API_KEY` as in v21.

**Measure the real model.**
```
SARVAM_API_KEY=... python scripts/check_agent_model.py          # writes docs/agents/model_report.json
python scripts/check_agent_model.py --dry-run                   # stub plumbing check, writes nothing
```
60 probes (20 each Marathi / Hindi / English, 6 injection probes each). Reports valid-JSON rate, schema-valid rate (first try
and after repair), p50/p95 latency and injection refusal. Proposed target, to be measured: at least 95% schema-valid per language.

**Status of evidence.**
* **Not measured live.** No key was available when this was built, so `docs/agents/model_report.json` does not exist and no
  live number is claimed. The project lead must run the script and read the report before any demo use.
* The acceptance tests (invalid -> repair -> valid, timeout, five failures open the breaker and the next call fails in under
  50 ms, no key is immediate, logs hold no key or prompt) use **mocked HTTP**.
* The request body mirrors the existing `chat_completion_strict` call (endpoint, header, `reasoning_effort: null`); the first live run is
  the real check that Sarvam accepts it for JSON answers.
* Probe texts are author-written. The optional local (Ollama) client was **not** built.
