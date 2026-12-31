"""
Predictive SLA Intelligence & Bottleneck Monitor (Module 05).
Implements PRD R18, R19, R20 (Feature D):
- Computes real historical turnaround (resolution_date - submission_date) for Resolved/Closed cases.
- Uses empirical conditional survival + calibrated LogisticRegression (when sufficient history exists)
  to predict total days, breach probability, confidence, and plain-language contributing factors.
- Factors in live department backlog + historical in-progress counts + priority.
- Department bottleneck analytics using real turnaround and breach rates.
"""
import logging
import statistics
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.services import tasks as task_service, urgency
from app.core.config import settings
from app.db.models import Grievance, GrievanceTask, Category, Department, HistoryGrievance, SLAAlert, AuditLog, Notification
from app.services.notifications import ConsoleProvider

logger = logging.getLogger(__name__)

RESOLVED_STATUSES = {"resolved", "closed"}
HIST_OPEN_STATUSES = {"in progress", "submitted", "open", "triaged"}


def _parse_date(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


class SLAPredictor:
    def __init__(self):
        self._lr_model: Optional[LogisticRegression] = None
        self._cached_hist_count: int = -1

    def _load_turnaround_stats(self, db: Session) -> Dict[str, Any]:
        """Loads real turnaround durations from HistoryGrievance (resolution_date - submission_date)."""
        rows = db.query(HistoryGrievance).all()
        by_cat: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        by_dept: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        hist_open_by_dept: Dict[str, int] = defaultdict(int)
        all_days: List[int] = []
        resolved_rows: List[Tuple[HistoryGrievance, int]] = []

        for r in rows:
            st = (r.status or "").strip().lower()
            if st in HIST_OPEN_STATUSES:
                hist_open_by_dept[r.department_id] += 1
            if st in RESOLVED_STATUSES:
                sd = _parse_date(r.submission_date)
                rd = _parse_date(r.resolution_date)
                if sd and rd:
                    days = max(0, (rd - sd).days)
                    sla = int(r.sla_days or 7)
                    by_cat[r.category_id].append((days, sla))
                    by_dept[r.department_id].append((days, sla))
                    all_days.append(days)
                    resolved_rows.append((r, days))

        return {
            "total_rows": len(rows),
            "by_cat": by_cat,
            "by_dept": by_dept,
            "hist_open_by_dept": hist_open_by_dept,
            "all_days": all_days,
            "resolved_rows": resolved_rows,
        }

    def _ensure_model(self, stats: Dict[str, Any]) -> Optional[LogisticRegression]:
        """Trains/caches a lightweight LogisticRegression on resolved history if >= 30 rows exist."""
        n = stats["total_rows"]
        if self._lr_model is not None and self._cached_hist_count == n:
            return self._lr_model
        resolved_rows = stats["resolved_rows"]
        if len(resolved_rows) < 30:
            return None

        by_cat = stats["by_cat"]
        all_days = stats["all_days"] or [7]
        hist_open = stats["hist_open_by_dept"]

        X, y = [], []
        for r, days in resolved_rows:
            sla = int(r.sla_days or 7)
            elapsed = float(min(days, max(1, sla // 2)))
            cat_samples = [d for d, _ in by_cat.get(r.category_id, [])] or all_days
            cat_med = statistics.median(cat_samples)
            cat_p80 = float(np.percentile(cat_samples, 80))
            cat_br = sum(1 for d in cat_samples if d > sla) / len(cat_samples)
            dept_open = hist_open.get(r.department_id, 0)
            prio = urgency.sla_bucket(r.priority)
            X.append([sla, elapsed, elapsed / max(sla, 1), prio, dept_open, cat_med, cat_p80, cat_br])
            y.append(int(days > sla))

        if len(set(y)) < 2:
            return None

        lr = LogisticRegression(max_iter=1000)
        lr.fit(np.array(X, dtype=float), y)
        self._lr_model = lr
        self._cached_hist_count = n
        return lr

    def predict_case_delay(self, grievance: Grievance, db: Session) -> Dict[str, Any]:
        """
        Predicts total turnaround days, breach probability, confidence, and plain-language factors.
        """
        cat = db.query(Category).filter(Category.category_id == grievance.category_id).first()
        sla_days = cat.sla_days if cat else 7

        created_time = (
            grievance.created_at.replace(tzinfo=timezone.utc)
            if grievance.created_at and grievance.created_at.tzinfo is None
            else (grievance.created_at or datetime.now(timezone.utc))
        )
        now = datetime.now(timezone.utc)
        elapsed_days = max(0.0, (now - created_time).total_seconds() / 86400.0)

        stats = self._load_turnaround_stats(db)
        cat_pairs = stats["by_cat"].get(grievance.category_id, [])
        cat_days = [d for d, _ in cat_pairs] or stats["all_days"] or [sla_days]

        # Conditional empirical survival: cases that lasted at least elapsed_days
        cond_days = [d for d in cat_days if d >= elapsed_days]
        if len(cond_days) < 3:
            cond_days = cat_days

        cat_med = float(statistics.median(cat_days))
        cat_p80 = float(np.percentile(cat_days, 80))
        cat_breach_rate = sum(1 for d in cat_days if d > sla_days) / len(cat_days)
        cond_breach_prob = (sum(1 for d in cond_days if d > sla_days) + 1.0) / (len(cond_days) + 2.0)
        predicted_total = max(float(statistics.median(cond_days)), elapsed_days)

        # Backlog: live open tickets + historical open count
        trows = task_service.get_tasks(db, grievance.reference_no) if task_service.enabled() else []
        eff_dept = (trows[0].department_id if trows and trows[0].department_id else grievance.department_id)
        if task_service.enabled():
            live_open = (
                db.query(func.count(GrievanceTask.id))
                .filter(
                    GrievanceTask.department_id == eff_dept,
                    GrievanceTask.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"]),
                )
                .scalar()
                or 0
            )
        else:
            live_open = (
                db.query(func.count(Grievance.id))
                .filter(
                    Grievance.department_id == eff_dept,
                    Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"]),
                )
                .scalar()
                or 0
            )
        hist_open = stats["hist_open_by_dept"].get(eff_dept or "", 0)
        prio_str = (grievance.priority or "MEDIUM").upper()
        prio_ord = urgency.sla_bucket(prio_str)

        lr = self._ensure_model(stats)
        if lr is not None and len(cat_pairs) >= 5:
            feat = np.array([[
                sla_days,
                elapsed_days,
                elapsed_days / max(sla_days, 1),
                prio_ord,
                hist_open + live_open,
                cat_med,
                cat_p80,
                cat_breach_rate,
            ]], dtype=float)
            lr_prob = float(lr.predict_proba(feat)[0, 1])
            # Blend LR with conditional survival when elapsed_days is large
            breach_prob = 0.65 * lr_prob + 0.35 * cond_breach_prob
        else:
            # Pure empirical survival + backlog adjustment
            backlog_adj = min(live_open * 0.02, 0.15)
            breach_prob = min(cond_breach_prob + backlog_adj, 0.98)

        # If already past SLA, breach probability is near-certain
        if elapsed_days > sla_days:
            breach_prob = max(breach_prob, 0.92)

        breach_prob = round(min(max(breach_prob, 0.02), 0.99), 3)
        confidence = round(min(0.45 + 0.02 * len(cat_pairs), 0.92), 2)

        factors: List[str] = []
        if cat_pairs:
            factors.append(f"Category median turnaround {cat_med:.1f}d vs {sla_days}d SLA ({len(cat_pairs)} past cases)")
        else:
            factors.append(f"No category history; using {sla_days}d SLA baseline")
        if live_open > 0:
            factors.append(f"Dept {eff_dept or 'N/A'} has {live_open} live open tickets")
        if hist_open > 0:
            factors.append(f"Historical dept backlog: {hist_open} unresolved cases")
        if elapsed_days >= sla_days * 0.5:
            factors.append(f"{elapsed_days:.1f}d elapsed ({min(int(elapsed_days / max(sla_days, 1) * 100), 999)}% of SLA)")
        if urgency.sla_bucket(prio_str) >= 2:
            factors.append(f"Priority {prio_str} (historical breach rate higher on tight SLAs)")

        return {
            "predicted_total_days": round(predicted_total, 1),
            "breach_probability": breach_prob,
            "confidence": confidence,
            "factors": factors[:4],
            "sla_days": sla_days,
            "elapsed_days": round(elapsed_days, 2),
            "dept_open_count": live_open,
        }

    def evaluate_case_sla(self, grievance: Grievance, db: Session) -> Optional[SLAAlert]:
        """
        Calculates predicted breach probability for an open grievance.
        Raises an SLAAlert before deadline if probability >= SLA_ALERT_THRESHOLD.
        """
        if grievance.status in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED"):
            return None

        pred = self.predict_case_delay(grievance, db)
        breach_prob = pred["breach_probability"]

        if breach_prob >= settings.SLA_ALERT_THRESHOLD:
            existing_alert = (
                db.query(SLAAlert)
                .filter(SLAAlert.grievance_id == grievance.reference_no, SLAAlert.status == "ACTIVE")
                .first()
            )
            if not existing_alert:
                created_time = (
                    grievance.created_at.replace(tzinfo=timezone.utc)
                    if grievance.created_at and grievance.created_at.tzinfo is None
                    else (grievance.created_at or datetime.now(timezone.utc))
                )
                eff_due = task_service.effective_due_date(
                    task_service.get_tasks(db, grievance.reference_no), grievance.due_date
                ) if task_service.enabled() else grievance.due_date
                due_dt = eff_due or (created_time + timedelta(days=pred["sla_days"]))
                if due_dt.tzinfo is not None:
                    due_dt = due_dt.astimezone(timezone.utc).replace(tzinfo=None)
                reason = f"Predicted {pred['predicted_total_days']}d total vs {pred['sla_days']}d SLA. " + "; ".join(pred["factors"])
                alert = SLAAlert(
                    grievance_id=grievance.reference_no,
                    breach_probability=breach_prob,
                    reason=reason,
                    due_date=due_dt,
                    status="ACTIVE",
                )
                db.add(alert)
                db.add(AuditLog(
                    actor="AI_SLA_MONITOR",
                    tool_action="raise_sla_alert",
                    affected_record=grievance.reference_no,
                    confidence=breach_prob,
                    policy_rule="RULE_PREEMPTIVE_SLA_BREACH",
                    summary=f"Pre-emptive SLA alert raised for {grievance.reference_no} (Breach Prob: {breach_prob*100:.0f}%)",
                ))
                db.commit()
                self._alert_supervisor(grievance, alert, db)
                return alert
            self._alert_supervisor(grievance, existing_alert, db)    # e.g. re-routed to another department
        return None

    def _alert_supervisor(self, grievance: Grievance, alert: SLAAlert, db: Session) -> None:
        """One SIMULATED email per case and department to the directory's demo address. It is written as SENT, so the
        outbox never passes it to SMTP. Reference and figures only; nothing for confidential cases, because a shared
        department inbox would reveal that one exists."""
        from app.services.clustering import is_sensitive_case
        dept = db.get(Department, grievance.department_id) if grievance.department_id else None
        if (dept is None or not dept.contact_email_demo or grievance.identity_mask
                or grievance.status == "SENSITIVE_HOLD" or is_sensitive_case(grievance, db)):
            return
        key = f"sla_supervisor:{grievance.reference_no}:{dept.department_id}"
        if db.query(Notification.id).filter(Notification.idempotency_key == key).first():
            return
        message = (f"SLA risk: case {grievance.reference_no} ({dept.department_name}) has a "
                   f"{alert.breach_probability * 100:.0f}% predicted chance of missing its due date "
                   f"{alert.due_date:%Y-%m-%d}. Please review it in the staff portal.")
        ConsoleProvider().send(dept.contact_email_demo, f"SLA risk: {grievance.reference_no}", message)
        db.add(Notification(grievance_id=grievance.reference_no, channel="EMAIL_SIMULATED",
                            recipient=dept.contact_email_demo, message=message, status="SENT",
                            idempotency_key=key, attempts=1))
        try:
            db.commit()
        except IntegrityError:          # the scheduler and a manual scan raced: the other one sent it
            db.rollback()

    def get_department_bottlenecks(self, db: Session) -> List[Dict[str, Any]]:
        """Aggregates department bottlenecks and real historical SLA performance insights."""
        departments = db.query(Department).all()
        stats = self._load_turnaround_stats(db)
        insights = []

        for dept in departments:
            total_cases = db.query(func.count(Grievance.id)).filter(Grievance.department_id == dept.department_id).scalar() or 0
            open_cases = db.query(func.count(Grievance.id)).filter(
                Grievance.department_id == dept.department_id,
                Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"]),
            ).scalar() or 0

            alerts_count = (
                db.query(func.count(SLAAlert.id))
                .join(Grievance, SLAAlert.grievance_id == Grievance.reference_no)
                .filter(Grievance.department_id == dept.department_id, SLAAlert.status == "ACTIVE")
                .scalar()
                or 0
            )

            hotspots = (
                db.query(Grievance.taluka, Grievance.locality, func.count(Grievance.id).label("count"))
                .filter(Grievance.department_id == dept.department_id)
                .group_by(Grievance.taluka, Grievance.locality)
                .having(func.count(Grievance.id) >= 2)
                .all()
            )

            dept_pairs = stats["by_dept"].get(dept.department_id, [])
            avg_turn = round(statistics.mean(d for d, _ in dept_pairs), 1) if dept_pairs else None
            med_turn = round(statistics.median(d for d, _ in dept_pairs), 1) if dept_pairs else None
            hist_breach = round(sum(1 for d, s in dept_pairs if d > s) / len(dept_pairs), 3) if dept_pairs else None

            insights.append({
                "department_id": dept.department_id,
                "department_name": dept.department_name,
                "total_tickets": total_cases,
                "active_backlog": open_cases,
                "historical_in_progress": stats["hist_open_by_dept"].get(dept.department_id, 0),
                "avg_turnaround_days": avg_turn,
                "median_turnaround_days": med_turn,
                "historical_breach_rate": hist_breach,
                "active_sla_alerts": alerts_count,
                "risk_level": "CRITICAL" if alerts_count >= 2 or open_cases > 5 else ("ELEVATED" if open_cases > 2 else "NORMAL"),
                "recurring_hotspots": [
                    {"taluka": h[0], "locality": h[1], "count": h[2]}
                    for h in hotspots
                ],
            })

        return sorted(insights, key=lambda x: (x["active_sla_alerts"], x["active_backlog"]), reverse=True)


sla_predictor = SLAPredictor()
