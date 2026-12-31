"""End-to-end audit tests for every path handling sensitive complaints (including cases flagged later by an officer)."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.core.security import create_token, hash_password
from app.db.models import Category, Grievance, User, WorkOrder
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import auto_resolve, autonomy, clustering, e5_safety
from app.services.grievance_processor import process_complaint
from app.services.intake_agent import intake_agent
from app.services.policy_gate import evaluate_policy_gate
from app.services.safety_guard import case_may_use_ai, may_send_to_ai
from app.services.webhook import deliver_one


def _user_hdr(role: str, prefix: str):
    init_db()
    with SessionLocal() as db:
        uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
        u = User(username=uname, password_hash=hash_password("Pass1234!"), full_name=prefix, role=role, is_active=True)
        db.add(u)
        db.commit()
        return {"Authorization": f"Bearer {create_token(u)}"}, f"citizen_{u.id}"


def test_sensitive_typed_voice_tts_translate_never_reach_external_ai(monkeypatch):
    cit_hdr, _ = _user_hdr("CITIZEN", "aud_c")
    calls = []
    monkeypatch.setattr("app.services.sarvam.sarvam_client.chat_completion", lambda *a, **k: calls.append("chat") or "{}")
    monkeypatch.setattr("app.services.sarvam.sarvam_client.chat_completion_strict", lambda *a, **k: calls.append("strict") or "{}")
    monkeypatch.setattr("app.services.translation.translation_service.translate", lambda *a, **k: calls.append("translate") or {})
    monkeypatch.setattr("app.services.tts.synthesize", lambda *a, **k: calls.append("tts") or b"WAV")

    sens_text = "A man is stalking and harassing girls outside the college gate"
    with TestClient(app) as client:
        # 1. Typed chat
        r_chat = client.post("/api/intake/chat", headers=cit_hdr, json={"message": sens_text, "conversation_history": [], "language": "en"})
        assert r_chat.status_code == 200
        # 2. Voice transcript -> intake_agent.process_turn skips Sarvam
        intake_agent.process_turn([], sens_text, db=SessionLocal())
        # 3. Standalone translate
        r_tr = client.post("/api/translate", headers=cit_hdr, json={"text": sens_text, "target": "en"})
        assert r_tr.status_code == 403
        # 4. TTS
        r_tts = client.post("/api/tts", headers=cit_hdr, json={"text": sens_text, "language": "en"})
        assert r_tts.status_code == 503
        # 5. Enhance
        r_enh = client.post("/api/intake/enhance", headers=cit_hdr, json={"text": sens_text, "language": "en"})
        assert r_enh.status_code == 200 and r_enh.json()["enhanced"] is None

    assert calls == []


def test_officer_flagging_sensitive_later_locks_case_across_all_paths(monkeypatch):
    cit_hdr, cid = _user_hdr("CITIZEN", "aud_c2")
    adm_hdr, _ = _user_hdr("ADMIN", "aud_a")
    calls = []
    monkeypatch.setattr("app.services.translation.translation_service.translate", lambda *a, **k: calls.append("translate") or {})
    monkeypatch.setattr("app.services.auto_resolve.flags.AUTO_RESOLVE_INFO_ENABLED", True)

    with TestClient(app) as client:
        # Routine complaint initially
        r = client.post(
            "/api/grievances/submit",
            headers=cit_hdr,
            data={"description": "Which department handles water supply?", "taluka": "Nanded", "locality": "Vazirabad", "consent": "true"},
        )
        assert r.status_code == 200
        ref = r.json()["reference_no"]

        # Officer flags it to sensitive category C017 later
        rc = client.post(
            f"/api/grievances/{ref}/correct-category",
            headers=adm_hdr,
            json={"category_id": "C017", "reason": "Citizen actually described stalking"},
        )
        assert rc.status_code == 200
        assert rc.json()["case_changed"] is True

        # Machine translation of the case is now blocked (403)
        rt = client.post(f"/api/grievances/{ref}/translate", headers=adm_hdr, json={"target": "en"})
        assert rt.status_code == 403
        assert calls == []

        with SessionLocal() as db:
            g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
            assert g.status == "SENSITIVE_HOLD"
            assert g.identity_mask is True
            assert g.policy_verdict == "SENSITIVE_HOLD"
            assert g.raw_text == "Which department handles water supply?"  # original citizen words never cleared
            assert case_may_use_ai(g) is False
            from app.db.models import OfficerCorrection
            corr = db.query(OfficerCorrection).filter(OfficerCorrection.reference_no == ref).first()
            assert corr is not None and corr.text_snapshot is None

            # Auto-resolve & duplicate grouping refuse it
            cat = db.get(Category, "C017")
            dec = evaluate_policy_gate(cat, 0.99, "STRONG", complaint_text=g.raw_text)
            assert dec.verdict == "SENSITIVE_HOLD"
            ar = auto_resolve.decide(g, cat, dec, db, sensitive=False)
            assert ar.approved is False
            assert clustering.clustering_engine.ranked_matches(g, db) == []

            # Autonomy never auto-closes
            actions = autonomy.evaluate_ticket_ladder(g, db)
            assert all(a.get("tool") not in ("auto_close", "CITIZEN_SATISFIED") for a in actions)


def test_webhook_never_sends_text_or_pii_for_sensitive_case(monkeypatch):
    sent = []

    class _Resp:
        status_code = 200

    monkeypatch.setattr("app.services.webhook.settings.WEBHOOK_URL", "https://webhook.example.org/hook")
    monkeypatch.setattr("app.services.webhook.requests.post", lambda url, json=None, **kw: sent.append(json) or _Resp())

    init_db()
    with SessionLocal() as db:
        ref = f"GRV-WH-{uuid.uuid4().hex[:8].upper()}"
        secret_text = "Confidential assault near school gate by Ramesh"
        g = Grievance(
            reference_no=ref, citizen_id="citizen_1", raw_text=secret_text,
            taluka="Nanded", locality="Vazirabad", language="English",
            category_id="C017", department_id="D017", status="SENSITIVE_HOLD",
            priority="L6", urgency_level="L6", identity_mask=True, policy_verdict="SENSITIVE_HOLD",
        )
        db.add(g)
        db.flush()
        wo = WorkOrder(
            grievance_id=ref, department_id="D017", assignee="Officer",
            mock_webhook_id="HOOK-D017", payload="{}", status="DISPATCHED",
        )
        db.add(wo)
        db.flush()
        from app.db.models import WebhookDelivery
        wd = db.query(WebhookDelivery).filter(WebhookDelivery.work_order_id == wo.id).first()
        if wd is None:
            wd = WebhookDelivery(work_order_id=wo.id, key=f"wo-{wo.id}-{ref}", status="pending")
            db.add(wd)
        db.commit()

        st = deliver_one(db, work_order_ids=[wo.id])
        assert st == "delivered"
        assert len(sent) == 1
        payload_str = str(sent[0])
        assert "Confidential" not in payload_str and "Ramesh" not in payload_str and "Vazirabad" not in payload_str


def test_officer_flagging_sensitive_unlinks_shared_incident_token():
    cit_hdr1, _ = _user_hdr("CITIZEN", "aud_u1")
    cit_hdr2, _ = _user_hdr("CITIZEN", "aud_u2")
    adm_hdr, _ = _user_hdr("ADMIN", "aud_ua")
    with TestClient(app) as client:
        r1 = client.post("/api/grievances/submit", headers=cit_hdr1, data={"description": "Large pothole on main road", "taluka": "Nanded", "locality": "Vazirabad", "consent": "true"})
        r2 = client.post("/api/grievances/submit", headers=cit_hdr2, data={"description": "Large pothole on main road", "taluka": "Nanded", "locality": "Vazirabad", "consent": "true"})
        ref1, ref2 = r1.json()["reference_no"], r2.json()["reference_no"]

        from app.db.models import Incident, IncidentMember
        with SessionLocal() as db:
            g1 = db.query(Grievance).filter(Grievance.reference_no == ref1).one()
            g2 = db.query(Grievance).filter(Grievance.reference_no == ref2).one()
            shared_tok = "PWD-SHARED-TEST-1"
            g1.incident_token = shared_tok
            g2.incident_token = shared_tok
            inc = Incident(root_grievance_id=ref1, category_id="C001", taluka="Nanded", locality="Vazirabad", incident_token=shared_tok, report_count=2, status="CONFIRMED")
            db.add(inc)
            db.flush()
            db.add_all([
                IncidentMember(incident_id=inc.id, grievance_id=ref1, similarity=1.0, status="CONFIRMED"),
                IncidentMember(incident_id=inc.id, grievance_id=ref2, similarity=0.95, status="CONFIRMED"),
            ])
            db.commit()

        rc = client.post(f"/api/grievances/{ref2}/correct-category", headers=adm_hdr, json={"category_id": "C017", "reason": "Actually harassment"})
        assert rc.status_code == 200
        with SessionLocal() as db:
            g2_after = db.query(Grievance).filter(Grievance.reference_no == ref2).one()
            assert g2_after.incident_token != "PWD-SHARED-TEST-1"
            mem2 = db.query(IncidentMember).filter(IncidentMember.grievance_id == ref2).one()
            assert mem2.status == "REJECTED"
            assert g2_after.raw_text == "Large pothole on main road"
