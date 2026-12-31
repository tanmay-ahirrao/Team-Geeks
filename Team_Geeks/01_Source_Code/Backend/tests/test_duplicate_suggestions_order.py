"""Tests for pattern-classifier duplicate suggestion ordering (E5_DUP_ORDER_ENABLED)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import Base, Category, Department, Grievance, Incident, IncidentMember, WorkOrder
from app.nlp import e5
from app.services import e5_duplicates
from app.services.clustering import clustering_engine


def _temp_db(tmp_path: Path):
    eng = create_engine(f"sqlite:///{tmp_path / 'dup_order.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng)
    db = Session()
    db.add(Department(
        department_id="D001",
        department_name="Public Works",
        service_scope="Roads & Civic Works",
        jurisdiction_type="District",
        jurisdiction_mapping="Nanded",
        contact_email_demo="pwd-demo@nanded.gov.in",
        contact_channel="PORTAL",
        mock_webhook_id="WH-D001",
        is_real_contact=False,
    ))
    db.add(Category(
        category_id="C001", category="Roads", subcategory="Potholes",
        responsible_department_id="D001", default_assignee="PWD Officer", sla_days=3,
        default_priority="L2", sensitive=False, identity_hiding=False, auto_resolution_allowed=True,
    ))
    db.add(Category(
        category_id="C017", category="Women Safety", subcategory="Harassment",
        responsible_department_id="D001", default_assignee="Safety Officer", sla_days=1,
        default_priority="L5", sensitive=True, identity_hiding=True, auto_resolution_allowed=False,
    ))
    db.commit()
    return db


def _make_g(db, *, ref: str, text: str, norm: str, citizen: str, priority: str = "L2",
            cat: str = "C001", status: str = "TRIAGED", token: str = None, sensitive: bool = False):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    g = Grievance(
        reference_no=ref,
        citizen_id=citizen,
        raw_text=text,
        normalized_text=norm,
        category_id=cat,
        department_id="D001",
        priority=priority,
        urgency_level=priority,
        status="SENSITIVE_HOLD" if sensitive else status,
        identity_mask=sensitive,
        taluka="Nanded",
        locality="Shivaji Nagar",
        incident_token=token or f"PWD-20261229-{uuid.uuid4().hex[:6].upper()}",
        created_at=now - timedelta(hours=1),
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return g


def test_e5_dup_order_defaults_to_off():
    from app.core.config import Settings
    assert Settings.model_fields["E5_DUP_ORDER_ENABLED"].default is False


def test_suggest_approve_reject_tokens_and_priority_in_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "E5_DUP_ORDER_ENABLED", True)
    monkeypatch.setattr(settings, "E5_DUP_ENABLED", False)
    db = _temp_db(tmp_path)
    try:
        base = _make_g(
            db, ref="GRV-BASE-1", citizen="c1",
            text="No water in the lanes behind Hanuman temple since Monday",
            norm="no water in lanes behind hanuman temple since monday",
            token="WSD-20261229-BASE01",
        )
        # Candidate 1: true cross-lingual duplicate
        c_true = _make_g(
            db, ref="GRV-TRUE-2", citizen="c2",
            text="hanuman mandir ke piche wali gali me nal sukha pada h somvar se",
            norm="hanuman temple behind lane tap dry since monday water",
            token="WSD-20261229-TRUE02",
        )
        # Candidate 2: another water issue in same locality to test rejection
        c_rej = _make_g(
            db, ref="GRV-REJ-3", citizen="c3",
            text="The taps near the ration shop behind Hanuman temple lane have no water",
            norm="taps near ration shop behind hanuman temple lane no water",
            token="WSD-20261229-REJ003",
        )
        # Sensitive case in same locality: must stay excluded
        _make_g(
            db, ref="GRV-SENS-4", citizen="c4",
            text="Woman harassed behind Hanuman temple lane near water tap",
            norm="woman harassed behind hanuman temple lane near water tap",
            cat="C017", priority="L5", sensitive=True, token="SEC-20261229-SENS04",
        )

        # 1. Suggest: nothing joins a token without officer approval; sensitive excluded
        sugs, ordered_by = clustering_engine.top_suggestions(base, db, limit=3)
        sug_refs = [c.reference_no for c, _ in sugs]
        assert "GRV-SENS-4" not in sug_refs
        assert "GRV-TRUE-2" in sug_refs
        assert "GRV-REJ-3" in sug_refs

        # Tokens & priorities remain separate after suggesting
        db.refresh(base)
        db.refresh(c_true)
        assert base.incident_token == "WSD-20261229-BASE01"
        assert c_true.incident_token == "WSD-20261229-TRUE02"
        assert base.priority == "L2"
        assert c_true.priority == "L2"

        # 2. Reject c_rej: tokens stay separate, priority stays L2, and c_rej is never re-suggested
        rej_res = clustering_engine.decide_suggestion(base, c_rej, approve=False, officer_name="officer1", db=db)
        assert rej_res["ok"] is True
        assert rej_res["status"] == "REJECTED"
        db.refresh(base)
        db.refresh(c_rej)
        assert base.incident_token != c_rej.incident_token
        assert base.priority == "L2"
        assert c_rej.priority == "L2"
        after_rej, _ = clustering_engine.top_suggestions(base, db, limit=3)
        assert "GRV-REJ-3" not in [c.reference_no for c, _ in after_rej]

        # 3. Approve c_true: tokens join and priority rises
        app_res = clustering_engine.decide_suggestion(c_true, base, approve=True, officer_name="officer1", db=db)
        assert app_res["ok"] is True
        assert app_res["status"] == "CONFIRMED"
        db.refresh(base)
        db.refresh(c_true)
        assert c_true.incident_token == base.incident_token
        assert base.priority == "L3"
        assert c_true.priority == "L3"
        assert db.query(WorkOrder).filter(WorkOrder.grievance_id == base.reference_no).count() == 1
    finally:
        db.close()


def test_top3_no_e5_cutoff_and_fallback_when_e5_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "E5_DUP_ORDER_ENABLED", True)
    monkeypatch.setattr(settings, "E5_DUP_ENABLED", False)
    db = _temp_db(tmp_path)
    try:
        q = _make_g(
            db, ref="GRV-Q-1", citizen="c0",
            text="Main water pipe burst near tank",
            norm="main water pipe burst near tank",
        )
        for i in range(1, 5):
            _make_g(
                db, ref=f"GRV-C-{i}", citizen=f"c{i}",
                text=f"Main water pipe burst near tank lane {i}",
                norm=f"main water pipe burst near tank lane {i}",
            )

        # Force low e5 pattern scores (e.g., 0.05..0.20) to verify NO e5 cut-off drops candidates
        orig_ps = e5_duplicates.pattern_scores
        monkeypatch.setattr(e5_duplicates, "pattern_scores", lambda _a, bs: [0.05 * (idx + 1) for idx in range(len(bs))])
        sugs, ordered_by = clustering_engine.top_suggestions(q, db, limit=3)
        assert ordered_by == "e5_pattern"
        assert len(sugs) == 3
        assert [c.reference_no for c, _ in sugs] == ["GRV-C-4", "GRV-C-3", "GRV-C-2"]

        # When e5 fails (returns None), falls back to current matching's order
        monkeypatch.setattr(e5_duplicates, "pattern_scores", orig_ps)
        monkeypatch.setattr(e5, "encode", lambda *a, **kw: None)
        sugs_fb, ordered_fb = clustering_engine.top_suggestions(q, db, limit=3)
        assert ordered_fb == "current"
        assert len(sugs_fb) == 3
    finally:
        db.close()


def test_intake_confirm_keeps_tokens_separate_until_approval_and_same_citizen_does_not_inflate(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setattr(settings, "E5_DUP_ORDER_ENABLED", True)
    monkeypatch.setattr(settings, "E5_DUP_ENABLED", False)
    loc = f"OrderLoc_{uuid.uuid4().hex[:6]}"
    texts = [
        f"Deep pothole on main road near {loc} causing accidents",
        f"main road near {loc} par bada gaddha hai, bike gir rahi hai",
        f"Big pothole on the main road at {loc} since Monday",
    ]
    with TestClient(app) as client:
        # 3 distinct citizens file via POST /api/intake/confirm
        refs = []
        tokens_before = []
        for idx, text in enumerate(texts):
            reg = client.post("/api/auth/register", json={
                "username": f"ord_c{idx}_{uuid.uuid4().hex[:6]}",
                "password": "Passw0rd!9",
                "full_name": f"Citizen {idx}",
            })
            assert reg.status_code == 200, reg.text
            hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            res = client.post("/api/intake/confirm", json={
                "draft": {"description": text, "taluka": "Nanded", "locality": loc, "language": "en"}
            }, headers=hdr)
            assert res.status_code in (200, 201), res.text
            body = res.json()
            refs.append(body["reference_no"])
            tokens_before.append(body["incident_token"])

        # All 3 tokens must differ before any officer approval
        assert len(set(tokens_before)) == 3, tokens_before

        adm = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'admin', 'password': 'Admin@12345', 'portal': 'admin'}).json()['access_token']}"}
        sugs_resp = client.get(f"/api/grievances/{refs[0]}/duplicate-suggestions", headers=adm)
        assert sugs_resp.status_code == 200, sugs_resp.text
        sdata = sugs_resp.json()
        # the E5 ranker is optional (requirements-e5.txt plus model files); without it the app keeps its current order
        from app.services import e5_duplicates
        has_e5 = e5_duplicates._load_pattern_lr() is not None and e5_duplicates.e5.encode(["x"], prefix="query") is not None
        assert sdata["ordered_by"] == ("e5_pattern" if has_e5 else "current")
        assert 1 <= len(sdata["suggestions"]) <= 3
        sug_refs = [s["reference_no"] for s in sdata["suggestions"]]
        assert refs[1] in sug_refs and refs[2] in sug_refs

        # With setting off, same box uses current order
        monkeypatch.setattr(settings, "E5_DUP_ORDER_ENABLED", False)
        off_resp = client.get(f"/api/grievances/{refs[0]}/duplicate-suggestions", headers=adm).json()
        assert off_resp["ordered_by"] == "current"
        monkeypatch.setattr(settings, "E5_DUP_ORDER_ENABLED", True)

        # Reject refs[2] -> token & priority unchanged, not suggested again
        p0_before = client.get(f"/api/grievances/{refs[0]}", headers=adm).json()["grievance"]["priority"]
        p2_before = client.get(f"/api/grievances/{refs[2]}", headers=adm).json()["grievance"]["priority"]
        rej = client.post(
            f"/api/grievances/{refs[0]}/duplicate-suggestions/decide",
            json={"other_ref": refs[2], "approve": False},
            headers=adm,
        )
        assert rej.status_code == 200, rej.text
        assert rej.json()["status"] == "REJECTED"
        g0_after_rej = client.get(f"/api/grievances/{refs[0]}", headers=adm).json()["grievance"]
        g2_after_rej = client.get(f"/api/grievances/{refs[2]}", headers=adm).json()["grievance"]
        assert g0_after_rej["incident_token"] == tokens_before[0]
        assert g2_after_rej["incident_token"] == tokens_before[2]
        assert g0_after_rej["priority"] == p0_before
        assert g2_after_rej["priority"] == p2_before
        after_rej_sugs = client.get(f"/api/grievances/{refs[0]}/duplicate-suggestions", headers=adm).json()["suggestions"]
        assert refs[2] not in [s["reference_no"] for s in after_rej_sugs]

        # Approve refs[1] -> shares token and recalculates priority from distinct citizens
        app_res = client.post(
            f"/api/grievances/{refs[0]}/duplicate-suggestions/decide",
            json={"other_ref": refs[1], "approve": True},
            headers=adm,
        )
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["status"] == "CONFIRMED"
        g0_app = client.get(f"/api/grievances/{refs[0]}", headers=adm).json()["grievance"]
        g1_app = client.get(f"/api/grievances/{refs[1]}", headers=adm).json()["grievance"]
        assert g0_app["incident_token"] == g1_app["incident_token"]
        assert int(g0_app["priority"][1]) > int(p0_before[1])

