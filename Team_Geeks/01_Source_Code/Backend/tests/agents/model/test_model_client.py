"""Track I acceptance tests. Everything uses MOCKED HTTP: no live Sarvam call was made, so none of this says anything about
how the real model behaves (that is what scripts/check_agent_model.py measures)."""
import json
import logging
import time

import pytest
import requests

from app.agents.contracts import ModelInvalidOutput, ModelUnavailable
from app.agents.model.breaker import CircuitBreaker, RateLimiter
from app.agents.model.client import CHAT_URL, SarvamModelClient, make_model_client
from app.agents.model.schema import extract_json, schema_errors

KEY = "sk-test-SECRETKEY-123456"
SCHEMA = {"type": "object", "required": ["action"], "additionalProperties": False,
          "properties": {"action": {"type": "string", "enum": ["nudge", "wait"]}, "why": {"type": "string", "maxLength": 80}}}


class Resp:
    def __init__(self, content=None, status=200, body=None):
        self.status, self._body = status, body if body is not None else {"choices": [{"message": {"content": content}}]}

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"HTTP {self.status}")

    def json(self):
        return self._body


class Http:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        return r


def client(http, **kw):
    return SarvamModelClient(http_post=http, api_key=KEY, **kw)


def call(c, **kw):
    return c.complete_json(system="You help.", user={"case": "complaint text नमस्कार"}, schema=SCHEMA, **kw)


def test_valid_json_first_time_and_request_shape():
    http = Http(Resp('{"action": "nudge", "why": "stale"}'))
    out = call(client(http))
    assert out == {"action": "nudge", "why": "stale"}
    c = http.calls[0]
    assert c["url"] == CHAT_URL and c["headers"]["api-subscription-key"] == KEY
    b = c["body"]
    assert b["temperature"] == 0.0 and b["max_tokens"] <= 400 and "reasoning_effort" in b
    assert json.loads(b["messages"][1]["content"]) == {"data": {"case": "complaint text नमस्कार"}}   # complaint only inside `data`
    assert "complaint text" not in b["messages"][0]["content"] and "untrusted" in b["messages"][0]["content"]


def test_fenced_and_chatty_json_is_accepted():
    assert call(client(Http(Resp('Sure!\n```json\n{"action": "wait"}\n```')))) == {"action": "wait"}


def test_invalid_output_then_repair_then_valid():
    http = Http(Resp("I think you should nudge."), Resp('{"action": "nudge"}'))
    c = client(http)
    assert call(c) == {"action": "nudge"}
    assert len(http.calls) == 2 and c.repairs == 1
    repair = http.calls[1]["body"]["messages"][-1]["content"]
    assert "ONLY the corrected JSON" in repair and "complaint" not in repair


def test_schema_invalid_twice_raises_invalid_output_not_unavailable():
    http = Http(Resp('{"action": "explode"}'), Resp('{"action": "explode"}'))
    c = client(http)
    with pytest.raises(ModelInvalidOutput):
        call(c)
    assert c.breaker.state == "closed" and c.invalid == 1       # the service answered: it is reachable


def test_unreadable_200_body_is_invalid_output():
    with pytest.raises(ModelInvalidOutput):
        call(client(Http(Resp(body={"oops": 1}))))
    with pytest.raises(ModelInvalidOutput):
        call(client(Http(Resp(content=None))))


def test_timeout_maps_to_model_unavailable():
    with pytest.raises(ModelUnavailable):
        call(client(Http(requests.Timeout("slow"))))


def test_http_and_network_errors_map_to_model_unavailable():
    for r in (Resp(status=500), Resp(status=429), requests.ConnectionError("down")):
        with pytest.raises(ModelUnavailable):
            call(client(Http(r)))


def test_no_key_is_immediate_and_makes_no_http_call(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    from app.core.config import settings
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    http = Http(Resp('{"action":"wait"}'))
    c = SarvamModelClient(http_post=http)
    t = time.perf_counter()
    with pytest.raises(ModelUnavailable):
        call(c)
    assert time.perf_counter() - t < 0.05 and not http.calls and not c.is_configured


def test_five_failures_open_the_breaker_and_next_call_fails_fast_then_recovers():
    now = [1000.0]
    clock = lambda: now[0]
    http = Http(requests.ConnectionError("down"))
    c = client(http, clock=clock, breaker=CircuitBreaker(5, 60, clock), limiter=RateLimiter(1000, clock))
    for _ in range(5):
        with pytest.raises(ModelUnavailable):
            call(c)
    assert c.breaker.state == "open" and len(http.calls) == 5
    t = time.perf_counter()
    with pytest.raises(ModelUnavailable) as e:
        call(c)
    assert time.perf_counter() - t < 0.05 and str(e.value) == "circuit_open" and len(http.calls) == 5
    now[0] += 61                                              # half-open: one trial
    http.responses = [Resp('{"action": "wait"}')]
    assert call(c) == {"action": "wait"} and c.breaker.state == "closed"


def test_half_open_failure_reopens_immediately():
    now = [0.0]
    clock = lambda: now[0]
    b = CircuitBreaker(2, 10, clock)
    b.record_failure(); b.record_failure()
    assert b.state == "open"
    now[0] = 11
    assert b.allow() and not b.allow()                        # exactly one trial in flight
    b.record_failure()
    assert b.state == "open" and not b.allow()


def test_success_resets_the_failure_count():
    c = client(Http(requests.ConnectionError("x")))
    for _ in range(4):
        with pytest.raises(ModelUnavailable):
            call(c)
    c._post = Http(Resp('{"action": "wait"}'))
    call(c)
    assert c.breaker.consecutive_failures == 0


def test_rate_limiter_refuses_instead_of_sleeping():
    now = [0.0]
    clock = lambda: now[0]
    lim = RateLimiter(2, clock)
    assert lim.allow() and lim.allow() and not lim.allow()
    now[0] = 61
    assert lim.allow()
    c = client(Http(Resp('{"action": "wait"}')), clock=clock, limiter=RateLimiter(1, clock))
    call(c)
    with pytest.raises(ModelUnavailable) as e:
        call(c)
    assert str(e.value) == "rate_limited"


def test_token_cap_is_enforced():
    http = Http(Resp('{"action": "wait"}'))
    call(client(http), max_tokens=5000)
    assert http.calls[0]["body"]["max_tokens"] == 400
    call(client(http), max_tokens=100)
    assert http.calls[1]["body"]["max_tokens"] == 100


def test_total_time_budget_is_respected_across_repair():
    now = [0.0]

    def slow(url, headers, body, timeout):
        now[0] += 7.0
        return Resp("not json")
    c = client(slow, clock=lambda: now[0], limiter=RateLimiter(100, lambda: now[0]), breaker=CircuitBreaker(5, 60, lambda: now[0]))
    with pytest.raises(ModelInvalidOutput):
        call(c, timeout=7.2)                                  # 0.2 s left after the first answer (< 0.5): no repair attempt
    assert c.repairs == 0


def test_logs_never_contain_key_prompt_or_answer(caplog):
    caplog.set_level(logging.DEBUG)
    for r in (requests.ConnectionError(f"boom {KEY} complaint text नमस्कार"), Resp('{"action": "explode"}'), Resp(status=500)):
        try:
            call(client(Http(r, r)))
        except (ModelUnavailable, ModelInvalidOutput):
            pass
    text = " ".join(rec.getMessage() for rec in caplog.records) + " ".join(str(rec.exc_text or "") for rec in caplog.records)
    assert KEY not in text and "complaint text" not in text and "explode" not in text


def test_status_has_no_secret_and_factory_works():
    c = client(Http(Resp("{}")))
    s = c.status()
    assert KEY not in json.dumps(s) and s["configured"] is True and s["breaker"] == "closed"
    assert isinstance(make_model_client(), SarvamModelClient)


@pytest.mark.parametrize("raw,expected", [
    ('{"a": 1}', {"a": 1}), ('x {"a": 1} y', {"a": 1}), ('```json\n{"a": [1,2]}\n```', {"a": [1, 2]}),
    ('{"a": {"b": 2}} trailing {"c": 3}', {"a": {"b": 2}}), ("[1,2]", None), ("no json", None), ("", None), (None, None),
    ('{"unclosed": 1', None),
])
def test_extract_json(raw, expected):
    assert extract_json(raw) == expected


def test_schema_validator_basics():
    assert schema_errors(SCHEMA, {"action": "wait"}) == []
    assert schema_errors(SCHEMA, {"action": "nope"}) and schema_errors(SCHEMA, {}) and schema_errors(SCHEMA, {"action": "wait", "x": 1})
    assert "SECRET" not in " ".join(schema_errors(SCHEMA, {"action": "SECRET"}))


def test_loader_injects_the_client_into_the_platform():
    from app.agents import loader
    loader.reset_model_client()
    assert isinstance(loader.get_model_client(), SarvamModelClient)
    assert loader.get_model_client() is loader.get_model_client()       # one shared breaker for the whole process
