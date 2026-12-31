"""
Scripted Demo of Autonomous Workflow Engine (Feature E).
Creates sample grievances, fast-forwards time across the escalation ladder,
and prints reminders, escalations, outbox notifications, and approval items.

Usage:
    python -m scripts.demo_autonomy
"""
import uuid
from datetime import datetime, timezone, timedelta

from app.db.session import SessionLocal, init_db
from app.db.models import Grievance, Notification, ApprovalRequest, AuditLog
from app.services.autonomy import evaluate_ticket_ladder, propose_reroute
from app.services.notifications import flush_outbox


def main():
    init_db()
    db = SessionLocal()
    try:
        t0 = datetime.now(timezone.utc) - timedelta(days=10)
        ref_routine = f"GRV-DEMO-{uuid.uuid4().hex[:6].upper()}"
        ref_sens = f"GRV-DEMOSENS-{uuid.uuid4().hex[:6].upper()}"

        g_routine = Grievance(
            reference_no=ref_routine, citizen_id="demo_citizen",
            raw_text="Large pothole near Vazirabad bus stand",
            normalized_text="large pothole near vazirabad bus stand",
            language="Marathi", category_id="C001", department_id="D001",
            taluka="Nanded", locality="Vazirabad", priority="L3",
            status="IN_PROGRESS", created_at=t0, due_date=t0 + timedelta(days=5),
        )
        g_sens = Grievance(
            reference_no=ref_sens, citizen_id="demo_sens",
            raw_text="Harassment near college gate",
            normalized_text="harassment near college gate",
            language="English", category_id="C017", department_id="D017",
            taluka="Nanded", locality="Vazirabad", priority="L6",
            status="SENSITIVE_HOLD", identity_mask=True,
            created_at=t0, due_date=t0 + timedelta(days=2),
        )
        db.add_all([g_routine, g_sens])
        db.commit()

        print(f"Created demo tickets: {ref_routine} (routine), {ref_sens} (sensitive)")

        # Step 1: +3 days (50% SLA elapsed)
        r1 = evaluate_ticket_ladder(g_routine, db, now=t0 + timedelta(days=3))
        print("Day +3 routine ladder:", r1)

        # Step 2: +6 days (past 5-day SLA)
        r2 = evaluate_ticket_ladder(g_routine, db, now=t0 + timedelta(days=6))
        print("Day +6 routine ladder (breach):", r2)

        # Step 3: Sensitive fast-track
        rs = evaluate_ticket_ladder(g_sens, db, now=t0 + timedelta(days=1))
        print("Day +1 sensitive ladder:", rs)

        # Step 4: Mark routine resolved and fast-forward +8 days without citizen confirmation
        g_routine.status = "RESOLVED"
        g_routine.updated_at = t0 + timedelta(days=7)
        db.commit()
        r3 = evaluate_ticket_ladder(g_routine, db, now=t0 + timedelta(days=15))
        print("Day +15 unconfirmed resolution ladder (never auto-closed):", r3)
        db.refresh(g_routine)
        print("Final routine status:", g_routine.status)

        # Step 5: Propose wrong-dept reroute (queued for human approval)
        ap = propose_reroute(g_routine, "D004", "Drainage water also involved", "OFFICER:demo", db)
        print("Reroute proposal:", ap)

        # Step 6: Flush notification outbox
        ob = flush_outbox(db)
        print("Outbox flushed:", ob)

        notifs = db.query(Notification).filter(Notification.grievance_id == ref_routine).all()
        print(f"Notifications for {ref_routine}: {len(notifs)}")
        for n in notifs:
            print(f"  - [{n.status}] ({n.channel}) {n.message}")

        approvals = db.query(ApprovalRequest).filter(ApprovalRequest.grievance_id == ref_routine).all()
        print(f"Pending approvals for {ref_routine}: {len(approvals)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
