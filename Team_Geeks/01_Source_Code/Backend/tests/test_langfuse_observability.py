"""Tests for Langfuse v5 GrievanceTracer (with fake Langfuse client) and PII/raw-text safety."""
import hashlib
import re
from types import SimpleNamespace

from app.core.observability import GrievanceTracer, tracer as global_tracer
from app.db.models import Grievance
from app.db.session import SessionLocal, init_db
from app.services.orchestrator import orchestrator


class _FakeSpan:
    def __init__(self, span_id, trace_context, name, as_type, input, output, metadata):
        self.id = span_id
        self.trace_context = trace_context
        self.name = name
        self.as_type = as_type
        self.input = input
        self.output = output
        self.metadata = metadata
        self.ended = False
        self.made_public = False

    def set_trace_as_public(self):
        self.made_public = True
        return self

    def end(self):
        self.ended = True
        return self


class _FakeLangfuseClient:
    def __init__(self):
        self.observations = []
        self.flushed = 0
        self.trace_url_calls = []

    def create_trace_id(self, *, seed=None):
        return hashlib.sha256((seed or "").encode("utf-8")).hexdigest()[:32]

    def start_observation(self, *, trace_context=None, name="", as_type="span", input=None, output=None, metadata=None):
        span_id = f"span-{len(self.observations) + 1:04d}"
        span = _FakeSpan(span_id, trace_context, name, as_type, input, output, metadata)
        self.observations.append(span)
        return span

    def flush(self):
        self.flushed += 1

    def get_trace_url(self, *, trace_id=None):
        self.trace_url_calls.append(trace_id)
        return f"https://cloud.langfuse.com/project/p1/traces/{trace_id}"


def test_disabled_tracer_returns_none_and_never_fabricates_url():
    t = GrievanceTracer()
    t.client = None
    tid = t.create_trace("GRV-2026-9001", "citizen_1", is_identity_masked=False)
    assert re.fullmatch(r"[0-9a-f]{32}", tid)
    t.log_span(tid, "Step", {"raw_text": "secret complaint"}, {"ok": True})
    link = t.get_public_trace_link(tid)
    assert link is None


def test_enabled_tracer_v5_call_shapes_and_public_flag():
    fake = _FakeLangfuseClient()
    t = GrievanceTracer()
    t.client = fake

    tid = t.create_trace("GRV-2026-9002", "citizen_42", is_identity_masked=False)
    assert re.fullmatch(r"[0-9a-f]{32}", tid)
    assert len(fake.observations) == 1
    root = fake.observations[0]
    assert root.trace_context == {"trace_id": tid}
    assert root.as_type == "span"

    t.log_span(
        tid,
        "Retrieval",
        {"raw_text": "Pothole outside house", "phone": "9876543210", "citizen_name": "Ramesh"},
        {"status": "ok"},
    )
    assert len(fake.observations) == 2
    child = fake.observations[1]
    assert child.trace_context == {"trace_id": tid, "parent_span_id": root.id}
    assert child.as_type == "span"
    assert child.ended is True
    assert "Pothole outside house" not in str(child.input)
    assert "9876543210" not in str(child.input)
    assert "Ramesh" not in str(child.input)

    link = t.get_public_trace_link(tid)
    assert root.made_public is True
    assert root.ended is True
    assert fake.flushed == 1
    assert fake.trace_url_calls == [tid]
    assert link == f"https://cloud.langfuse.com/project/p1/traces/{tid}"


def test_sensitive_trace_is_never_made_public_and_no_raw_text_in_orchestrator(monkeypatch):
    fake = _FakeLangfuseClient()
    monkeypatch.setattr(global_tracer, "client", fake)

    init_db()
    db = SessionLocal()
    try:
        raw = "Boys tease the girls near bus stand every evening; call 9822334455"
        g = Grievance(
            reference_no="GRV-2026-SENS99",
            citizen_id="citizen_999",
            raw_text=raw,
            normalized_text=raw,
            category_id="C017",
            department_id="D017",
            taluka="Degloor",
            locality="Bus Stand",
            priority="CRITICAL",
            status="RECEIVED",
            identity_mask=False,
        )
        db.add(g)
        db.flush()

        res = orchestrator.process_grievance(g, db, llm_confidence=0.90)
        root = fake.observations[0]
        assert root.made_public is False
        assert root.ended is True
        assert fake.flushed == 1
        for obs in fake.observations:
            blob = f"{obs.input} {obs.output} {obs.metadata}"
            assert "Boys tease the girls" not in blob
            assert "9822334455" not in blob
            assert "citizen_999" not in blob
        assert res["public_trace_link"] == f"https://cloud.langfuse.com/project/p1/traces/{root.trace_context['trace_id']}"
    finally:
        db.rollback()
        db.close()


def test_tracer_failure_returns_none_gracefully():
    class _BrokenClient(_FakeLangfuseClient):
        def get_trace_url(self, *, trace_id=None):
            raise RuntimeError("langfuse down")

    t = GrievanceTracer()
    t.client = _BrokenClient()
    tid = t.create_trace("GRV-2026-9003", "citizen_1")
    assert t.get_public_trace_link(tid) is None
