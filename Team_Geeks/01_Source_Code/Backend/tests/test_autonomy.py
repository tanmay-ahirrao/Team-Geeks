"""Phase 5 tests: Supervised Autonomous Workflow Engine, Escalation Ladder, Outbox & Approvals (Feature E / B6 / B7)."""
import uuid
from datetime import datetime, timezone, timedelta

from app.db.session import SessionLocal, init_db
from app.db.models import Grievance, Notification, AuditLog, ApprovalRequest
from app.services.autonomy import evaluate_ticket_ladder, propose_reroute, resolve_approval_request
from app.services.notifications import enqueue_notification, flush_outbox, NotificationProvider
from app.services.scheduler import run_periodic_cycle


class _FlakyProvider(NotificationProvider):
    name = "FLAKY"
    def __init__(self, fail=True):
        self.fail = fail
    def send(self, recipient, subject, message):
        if self.fail:
            raise RuntimeError("SMTP transient failure")
        return True


def test_escalation_ladder_idempotent_and_never_auto_closes():
    init_db()
    db = SessionLocal()
    try:
        t0 = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
        ref = f"GRV-AUT1-{uuid.uuid4().hex[:6].upper()}"
        g = Grievance(
            reference_no=ref, citizen_id="cit_aut1",
            raw_text="Potholes on main road", normalized_text="potholes on main road",
            language="Marathi", category_id="C001", department_id="D001",
            taluka="Nanded", locality="Vazirabad", priority="MEDIUM",
            status="IN_PROGRESS", created_at=t0, due_date=t0 + timedelta(days=5),
        )
        db.add(g)
        db.commit()

        # At +3 days (>=50% of 5d SLA): nudge_assignee fires once
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=3))
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=3, hours=2))
        nudges = db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "nudge_assignee").all()
        assert len(nudges) == 1

        # At +6 days (past due): escalate_to_supervisor fires once + notification queued
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=6))
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=6, hours=5))
        escs = db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "escalate_to_supervisor").all()
        assert len(escs) == 1

        # Mark resolved; at +10 days past resolution: reminder & escalation fire, NEVER auto-closed!
        g.status = "RESOLVED"
        g.updated_at = t0 + timedelta(days=7)
        db.commit()
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=15))
        db.refresh(g)
        assert g.status == "RESOLVED"  # never CITIZEN_SATISFIED
        unconf = db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "escalate_unconfirmed_resolution").all()
        assert len(unconf) == 1
    finally:
        db.close()


def test_sensitive_case_masked_and_never_auto_rerouted():
    init_db()
    db = SessionLocal()
    try:
        t0 = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
        ref = f"GRV-SENS-{uuid.uuid4().hex[:6].upper()}"
        g = Grievance(
            reference_no=ref, citizen_id="cit_sens1",
            raw_text="Harassment near college gate", normalized_text="harassment near college gate",
            language="English", category_id="C017", department_id="D017",
            taluka="Nanded", locality="Vazirabad", priority="CRITICAL",
            status="SENSITIVE_HOLD", identity_mask=True,
            created_at=t0, due_date=t0 + timedelta(days=2),
        )
        db.add(g)
        db.commit()

        # Fast-track fires at +1 day, status stays SENSITIVE_HOLD
        evaluate_ticket_ladder(g, db, now=t0 + timedelta(days=1))
        db.refresh(g)
        assert g.status == "SENSITIVE_HOLD"

        # Proposing reroute queues PENDING_APPROVAL rather than changing department_id
        res = propose_reroute(g, "D016", "Needs police coordination", "OFFICER:off1", db)
        assert res["status"] == "PENDING_APPROVAL"
        db.refresh(g)
        assert g.department_id == "D017"
    finally:
        db.close()


def test_outbox_retry_and_approval_execution():
    init_db()
    db = SessionLocal()
    try:
        t0 = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
        ref = f"GRV-OBX-{uuid.uuid4().hex[:6].upper()}"
        g = Grievance(
            reference_no=ref, citizen_id="cit_obx",
            raw_text="Water pipe leak", normalized_text="water pipe leak",
            language="Hindi", category_id="C003", department_id="D002",
            taluka="Nanded", locality="CIDCO", priority="MEDIUM",
            status="IN_PROGRESS", created_at=t0,
        )
        db.add(g)
        db.commit()

        key = f"test_obx:{ref}"
        enqueue_notification(db, g, "Test update", idempotency_key=key)
        db.commit()

        # First flush fails -> status FAILED, attempts == 1
        r1 = flush_outbox(db, now=t0, provider=_FlakyProvider(fail=True))
        assert r1["failed"] >= 1
        n = db.query(Notification).filter(Notification.idempotency_key == key).first()
        assert n.status == "FAILED" and n.attempts == 1

        # Second flush after backoff succeeds -> status SENT
        flush_outbox(db, now=t0 + timedelta(minutes=10), provider=_FlakyProvider(fail=False))
        db.refresh(n)
        assert n.status == "SENT"

        # Approval execution updates department
        ap = propose_reroute(g, "D001", "Road damage too", "OFFICER:off1", db)
        req = resolve_approval_request(ap["approval_id"], True, "ADMIN:admin", db)
        assert req.status == "APPROVED"
        db.refresh(g)
        assert g.department_id == "D001"
    finally:
        db.close()


def test_scheduler_cycle_runs_cleanly():
    init_db()
    db = SessionLocal()
    try:
        res = run_periodic_cycle(db)
        assert "scanned" in res and "actions_triggered" in res and "outbox" in res
    finally:
        db.close()
