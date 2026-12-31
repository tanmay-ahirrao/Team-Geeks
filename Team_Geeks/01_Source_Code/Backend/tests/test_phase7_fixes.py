"""Phase 7 tests: Category Master sensitive/identity_hiding flags, officer queue sentiment, and public trace isolation."""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.observability import GrievanceTracer
from app.core.security import create_token, hash_password
from app.db.models import Category, Grievance, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import auto_resolve, safety_model
from app.services.policy_gate import evaluate_policy_gate
from app.services.safety_guard import safety_guard

ROOT = Path(__file__).resolve().parent.parent


def test_new_sensitive_category_honored_without_hardcoded_ids(monkeypatch):
    init_db()
    with SessionLocal() as db:
        cid = "C999"
        cat = db.get(Category, cid)
        if cat is not None:
            db.delete(cat)
            db.commit()
        cat = Category(
            category_id=cid,
            category="Special Protection",
            subcategory="Witness protection / retaliation threat",
            responsible_department_id="D016",
            responsible_department="Police / Public Safety",
            default_assignee="Safety Officer",
            sla_days=1,
            sensitive=True,
            identity_hiding=True,
            default_priority="L6",
            auto_resolution_allowed=False,
            policy_note="Dynamic Category Master sensitive category test",
        )
        db.add(cat)
        db.commit()

        try:
            # 1. policy_gate reads Category.sensitive / identity_hiding
            dec = evaluate_policy_gate(cat, fused_confidence=0.95, retrieval_quality="STRONG", complaint_text="Routine status query")
            assert dec.verdict == "SENSITIVE_HOLD"
            assert dec.identity_mask is True
            assert dec.can_auto_resolve is False

            # 2. safety_guard reads Category Master flags from DB
            guard_res = safety_guard.inspect("Routine status query", proposed_category_id=cid, db=db)
            assert guard_res.is_sensitive is True
            assert guard_res.identity_mask is True
            assert guard_res.sensitive_category_id == cid

            # 3. auto_resolve refuses sensitive category from Category Master even when auto-resolve is enabled
            monkeypatch.setattr("app.services.auto_resolve.flags.AUTO_RESOLVE_INFO_ENABLED", True)
            g = Grievance(
                reference_no=f"GRV-P7-{uuid.uuid4().hex[:6].upper()}",
                citizen_id="citizen_1",
                raw_text="Which department handles this?",
                taluka="Nanded",
                locality="Market",
                language="English",
                status="RECEIVED",
            )
            ar = auto_resolve.decide(g, cat, dec, db, sensitive=False)
            assert ar.approved is False
            assert ar.code == "sensitive"

            # 4. safety_model accepts dynamic sensitive category from DB
            monkeypatch.setattr("app.services.safety_model.settings.SAFETY_MODEL_CHECK", True)
            monkeypatch.setattr("app.services.safety_model.sarvam_client.api_key", "test-key")
            monkeypatch.setattr(
                "app.services.safety_model.sarvam_client.chat_completion_strict",
                lambda *a, **k: '{"category": "C999", "priority": "HIGH"}',
            )
            mc = safety_model.check("Someone is threatening a witness", db=db)
            assert mc is not None and mc["category_id"] == "C999" and mc["priority"] == "CRITICAL"
        finally:
            db.delete(cat)
            db.commit()


def test_sentiment_exposed_and_rendered_in_officer_queue():
    init_db()
    with TestClient(app) as client:
        with SessionLocal() as db:
            admin = db.query(User).filter(User.username == "p7_admin").first()
            if not admin:
                admin = User(username="p7_admin", password_hash=hash_password("Pass1234!"), full_name="Admin", role="ADMIN", is_active=True)
                db.add(admin)
                db.commit()
            hdr = {"Authorization": f"Bearer {create_token(admin)}"}

            r_norm = f"GRV-P7N-{uuid.uuid4().hex[:6].upper()}"
            r_sens = f"GRV-P7S-{uuid.uuid4().hex[:6].upper()}"
            db.add(Grievance(
                reference_no=r_norm, citizen_id="c1", raw_text="Very bad road, angry residents",
                taluka="Nanded", locality="Vazirabad", language="English", status="TRIAGED",
                priority="L3", urgency_level="L3", sentiment="NEGATIVE",
            ))
            db.add(Grievance(
                reference_no=r_sens, citizen_id="c1", raw_text="Harassment case",
                taluka="Nanded", locality="Vazirabad", language="English", status="SENSITIVE_HOLD",
                priority="L6", urgency_level="L6", identity_mask=True, policy_verdict="SENSITIVE_HOLD", sentiment="NEGATIVE",
            ))
            db.commit()

        q = client.get("/api/grievances?sort=newest&limit=50", headers=hdr)
        assert q.status_code == 200
        by_ref = {it["reference_no"]: it for it in q.json()["items"]}
        assert by_ref[r_norm]["sentiment"] == "NEGATIVE"
        assert by_ref[r_sens]["sentiment"] is None

    staff_js = (ROOT / "app" / "static" / "staff_app.js").read_text(encoding="utf-8")
    assert "g.sentiment" in staff_js


def test_public_trace_never_picks_up_later_sensitive_spans():
    events = []

    class _FakeObs:
        def __init__(self, trace_id, name):
            self.id = f"obs-{len(events)}"
            self.trace_id = trace_id
            self.name = name

        def set_trace_as_public(self):
            events.append(("public", self.trace_id, self.name))

        def end(self):
            events.append(("end", self.trace_id, self.name))

    class _FakeLangfuse:
        def __init__(self):
            self._n = 0

        def create_trace_id(self, seed=None):
            if seed is not None:
                return f"det-{seed}"
            self._n += 1
            return f"rand-{self._n}"

        def start_observation(self, trace_context, name, as_type="span", **kwargs):
            tid = trace_context["trace_id"]
            events.append(("span", tid, name, kwargs.get("metadata")))
            return _FakeObs(tid, name)

        def flush(self):
            pass

        def get_trace_url(self, trace_id):
            return f"https://langfuse.local/trace/{trace_id}"

    tr = GrievanceTracer()
    tr.client = _FakeLangfuse()

    # 1. Routine case trace is finalized & marked public
    t_pub = tr.create_trace("GRV-2026-PUB1", "citizen_1", is_identity_masked=False, is_sensitive=False)
    url = tr.get_public_trace_link(t_pub, is_sensitive=False, is_identity_masked=False)
    assert url == f"https://langfuse.local/trace/{t_pub}"

    # 2. A later sensitive span targeting the already-public trace_id MUST be dropped
    before_len = len(events)
    tr.log_span(t_pub, "Later_Sensitive_Step", {"secret": "x"}, {"out": "y"}, is_sensitive=True)
    assert len(events) == before_len

    # 3. A later sensitive trace for the same reference_no MUST get a fresh random trace_id, never t_pub
    t_sens = tr.create_trace("GRV-2026-PUB1", "citizen_1", is_identity_masked=True, is_sensitive=True)
    assert t_sens != t_pub
    tr.end_trace(t_sens, is_sensitive=True, is_identity_masked=True, make_public=True)
    assert all(ev[1] != t_sens for ev in events if ev[0] == "public")


def test_missing_category_master_or_unknown_category_fails_closed(monkeypatch):
    from app.services import category_flags
    # 1. Unknown category -> policy_gate holds for human review
    dec_unknown = evaluate_policy_gate(None, fused_confidence=0.99, retrieval_quality="STRONG", complaint_text="Pothole on road")
    assert dec_unknown.verdict == "HUMAN_REVIEW"
    assert dec_unknown.can_auto_resolve is False

    # 2. Category Master cannot be loaded (empty CSV + no DB) -> safety_guard & policy_gate hold for officer, never safe
    monkeypatch.setattr(category_flags, "_csv_flags", lambda: {})
    guard_res = safety_guard.inspect("Pothole on road", proposed_category_id="C001", db=None)
    assert guard_res.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION"

    fake_cat = Category(
        category_id="C001", category="Roads", subcategory="Potholes",
        responsible_department_id="D001", responsible_department="PWD",
        default_assignee="Officer", sla_days=7,
        sensitive=False, identity_hiding=False, default_priority="L3", auto_resolution_allowed=True,
    )
    dec_unloaded = evaluate_policy_gate(fake_cat, fused_confidence=0.99, retrieval_quality="STRONG", complaint_text="Pothole on road")
    assert dec_unloaded.verdict == "HUMAN_REVIEW"
    assert dec_unloaded.can_auto_resolve is False
