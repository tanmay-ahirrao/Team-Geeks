"""Shared, idempotent complaint-processing pipeline called by app/worker.py (and test helpers).

Runs normalization, safety checks, retrieval + classification, image analysis,
policy gate + action agent, secondary-department routing, token minting, and clustering.
Safe to re-run on the same grievance: produces no duplicate tokens, work orders,
notifications, status history rows, or cluster memberships.
"""
from __future__ import annotations

import logging

from datetime import datetime, timedelta, timezone
import json
import re
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Attachment, AuditLog, Category, Department, Grievance, StatusHistory, WorkOrder
from app.nlp.retrieval import retrieval_engine
from app.services import geo, learned_routes, location, prompt_injection, safety_model, similar as similar_service, tasks as task_service, two_department, urgency as urgency_levels
from app.services.classifier import classify_category, suggest_categories
from app.services.clustering import clustering_engine, detect_secondary_department
from app.services.image_analyzer import analyze_image
from app.services.normalizer import normalize_to_english, detect_script_info
from app.services.notifications import enqueue_notification
from app.services.orchestrator import orchestrator
from app.services.safety_guard import safety_guard, may_send_to_ai
from app.services.translation import TranslationError, norm_lang, translation_service
from app.services.sarvam import sarvam_client
from app.services.similar_core import read_handle
from app.services.token_service import compute_area_geohash, ensure_grievance_token


def _stored_analysis(analysis: dict) -> str:
    return json.dumps({k: v for k, v in analysis.items() if k != "gps"} | {"had_gps": bool(analysis.get("gps"))})


logger = logging.getLogger(__name__)


def _translate(text: str) -> Optional[str]:
    """English for a Marathi, Hindi or romanised complaint. None when not needed or unavailable."""
    info = detect_script_info(text)
    if info["script"] == "latin" and not info["romanised"]:
        return None
    lang = info["roman_language"] if info["romanised"] else info["language"]
    try:
        out = translation_service.translate(text[:3000], norm_lang(lang) or "hi", "en", client=sarvam_client)
    except TranslationError as e:
        logger.info("Translation skipped (%s); keyword matching only", e)
        return None
    return out["translated"] if out.get("verified") else None


def process_complaint(
    db: Session,
    grievance: Grievance,
    *,
    category_id: Optional[str] = None,
    is_recurring: bool = False,
    join_handle: Optional[str] = None,
    raw_photo_bytes: Optional[bytes] = None,
) -> Dict[str, Any]:
    """Process one submitted grievance end-to-end. Safe to run twice on the same ticket."""
    ref_no = grievance.reference_no
    was_sensitive_hold = grievance.status == "SENSITIVE_HOLD"
    raw_text = grievance.raw_text or ""
    prompt_injection.log_if_detected(db, raw_text, reference_no=ref_no, source="intake")
    guard_res = safety_guard.inspect(raw_text)
    # Sensitive or identity-hidden text never leaves this server
    ai_allowed = not (was_sensitive_hold or grievance.identity_mask) and may_send_to_ai(raw_text)
    norm_en = grievance.normalized_text
    if not norm_en:
        # A held complaint is not sent out to be translated
        english = _translate(raw_text) if ai_allowed else None
        norm_en = normalize_to_english(english or raw_text)
        if english:
            other = safety_guard.inspect(english)
            if other.is_sensitive:        # the translation can only add caution
                guard_res = other
    grievance.normalized_text = norm_en
    chosen_cat = (
        category_id
        if (category_id and re.fullmatch(r"C\d{3}", category_id) and db.get(Category, category_id))
        else grievance.category_id
    )
    llm_conf = 0.80 if chosen_cat else 0.70
    routed_by_model = False
    learn_info = learn_proposed = None
    if not chosen_cat:
        ret = retrieval_engine.search(norm_en, db, top_k=5, taluka_filter=grievance.taluka, locality_filter=grievance.locality)
        ret_vote = ret.get("top_category_vote")
        ret_sim = float(ret["neighbors"][0]["similarity"]) if ret.get("neighbors") else 0.0
        cls = classify_category(
            raw_text,
            db,
            normalized_english=norm_en,
            retrieval_vote=ret_vote,
            retrieval_sim=ret_sim,
            use_model=ai_allowed and may_send_to_ai(norm_en),
            use_learning=True,
        )
        chosen_cat = cls["category_id"]
        llm_conf = cls["confidence"]
        routed_by_model = cls.get("routed_by") == "model"
        learn_info, learn_proposed = cls.get("learning"), cls.get("proposed_category_id")

    if guard_res.is_sensitive and guard_res.sensitive_category_id:
        chosen_cat = guard_res.sensitive_category_id

    identity_mask = bool(grievance.identity_mask or guard_res.identity_mask or was_sensitive_hold)
    flagged = None
    screen = None
    if ai_allowed and may_send_to_ai(norm_en) and not guard_res.is_sensitive:
        screen = safety_model.check(raw_text)
        if screen and screen.get("category_id"):
            flagged = chosen_cat = screen["category_id"]
            identity_mask = True

    learn_dec = None
    if not guard_res.is_sensitive and not flagged and not was_sensitive_hold:
        learn_dec = learned_routes.apply(db, raw_text, chosen_cat, llm_conf, english=norm_en)
        proposed_cat = chosen_cat
        if learn_dec.routed_by == "learned" or learn_dec.trial:
            llm_conf = learn_dec.confidence
            chosen_cat = learn_dec.category_id

    grievance.category_id = chosen_cat
    grievance.identity_mask = identity_mask
    urgency_levels.assess_submission(db, grievance, db.get(Category, chosen_cat), guard_res, screen)
    db.flush()
    # The orchestrator reads only the original text, so tell it about a hold found at intake or in the translation:
    # no automatic handling, no planning model and no public trace for such a case
    held = was_sensitive_hold or guard_res.is_sensitive
    if guard_res.identity_mask:
        grievance.identity_mask = True      # the planning model and public trace are switched off for such a case
    grievance.model_sensitive_category = flagged or (chosen_cat if held else None)

    if learn_dec is not None and (learn_dec.routed_by == "learned" or learn_dec.trial):
        if not db.query(AuditLog).filter(AuditLog.affected_record == ref_no, AuditLog.tool_action == "route_by_learning").first():
            learned_routes.record_audit(db, ref_no, learn_dec.info(), learn_dec.routed_by, learn_dec.confidence, proposed_cat)
    if learn_info:
        if not db.query(AuditLog).filter(AuditLog.affected_record == ref_no, AuditLog.tool_action == "route_by_learning").first():
            learned_routes.record_audit(db, ref_no, learn_info, "learned" if learn_info["applied"] else None, llm_conf, learn_proposed or chosen_cat)
    if routed_by_model:
        if not db.query(AuditLog).filter(AuditLog.affected_record == ref_no, AuditLog.tool_action == "route_by_model").first():
            db.add(AuditLog(
                actor="AI_ROUTING",
                tool_action="route_by_model",
                affected_record=ref_no,
                confidence=llm_conf,
                policy_rule="RULE_ROUTE_MODEL_PROPOSAL",
                summary=f"Keywords had no strong signal; the language model proposed {chosen_cat}. Officer review required.",
            ))
    if flagged:
        if not db.query(AuditLog).filter(AuditLog.affected_record == ref_no, AuditLog.tool_action == "model_safety_hold").first():
            db.add(AuditLog(
                actor="AI_SAFETY_MODEL",
                agent_name="SafetyModel",
                model_name=sarvam_client.chat_model,
                tool_action="model_safety_hold",
                affected_record=ref_no,
                summary=f"Model screen held this under {flagged}; keywords had not.",
            ))

    photo_analysis: Optional[Dict[str, Any]] = None
    att = db.query(Attachment).filter(Attachment.grievance_id == ref_no, Attachment.kind == "CITIZEN").first()
    if att is not None and (raw_photo_bytes or att.data):
        if att.analysis_json:
            try:
                photo_analysis = json.loads(att.analysis_json)
            except ValueError:
                photo_analysis = None
        if photo_analysis is None:
            photo_analysis = analyze_image(raw_photo_bytes or att.data)
            att.phash = photo_analysis.get("phash")
            att.analysis_json = _stored_analysis(photo_analysis)
            photo_gps = photo_analysis.get("gps")
            if grievance.latitude is not None and grievance.longitude is not None:
                location.check_photo(grievance, photo_gps)
            elif (
                photo_gps
                and geo.valid_coords(photo_gps.get("lat"), photo_gps.get("lon"))
                and geo.in_district(float(photo_gps["lat"]), float(photo_gps["lon"]))
            ):
                plat, plon = float(photo_gps["lat"]), float(photo_gps["lon"])
                psrc = "PHOTO_EXIF"
                if grievance.identity_mask:
                    plat, plon = geo.coarsen(plat, plon)
                    psrc = psrc + "_COARSE"
                grievance.latitude, grievance.longitude, grievance.location_source = plat, plon, psrc
                grievance.geohash = compute_area_geohash(grievance.taluka, grievance.locality, lat=plat, lon=plon)
        if photo_analysis.get("hard") or not photo_analysis.get("ok", True):
            reason = (photo_analysis.get("reasons") or ["Photo is unusable"])[0]
            enqueue_notification(
                db,
                grievance,
                f"Your complaint {ref_no} is being processed, but the attached photo could not be used ({reason}). Please upload a clearer photo.",
                idempotency_key=f"photo-retake:{ref_no}:{att.id}",
                channel="IN_APP",
                recipient=grievance.citizen_id,
            )
            if not db.query(StatusHistory).filter(
                StatusHistory.grievance_id == ref_no,
                StatusHistory.actor == "WORKER_IMAGE_CHECK",
            ).first():
                db.add(StatusHistory(
                    grievance_id=ref_no,
                    from_status=grievance.status,
                    to_status=grievance.status,
                    actor="WORKER_IMAGE_CHECK",
                    note=f"Photo unusable ({reason}); citizen asked to upload a clearer photo.",
                ))
        db.flush()

    evidence_packet = orchestrator.process_grievance(grievance=grievance, db=db, llm_confidence=llm_conf)

    # Enforce SENSITIVE_HOLD invariant: never downgrade, unmask, auto-resolve, or auto-close.
    if was_sensitive_hold or guard_res.is_sensitive or flagged:
        grievance.status = "SENSITIVE_HOLD"
        grievance.identity_mask = True
        grievance.needs_review = True
        if grievance.policy_verdict not in ("SENSITIVE_HOLD",):
            grievance.policy_verdict = "SENSITIVE_HOLD"

    ask_senior = []          # second departments the detector is not sure about (PRD v6 T8.8)
    if task_service.multi_category_enabled():
        multi_cats = suggest_categories(raw_text, db, normalized_english=norm_en, primary_category_id=chosen_cat)
        multi_cats, ask_senior = two_department.detected_categories(db, grievance, multi_cats, raw_text, norm_en)
        base_created = grievance.created_at or datetime.now(timezone.utc).replace(tzinfo=None)
        if base_created.tzinfo is not None:
            base_created = base_created.astimezone(timezone.utc).replace(tzinfo=None)
        for cid in multi_cats:
            cat_obj = db.get(Category, cid)
            if not cat_obj:
                continue
            if settings.POLICY_APPLY_ENABLED:
                from app.services import policy_apply
                rule = policy_apply.resolve_rule(db, cid, grievance.taluka)
                t_dept = rule["department_id"]
                t_due = base_created + timedelta(days=int(rule["sla_days"] or 7))
                t_assignee = rule["duty_officer"]
            else:
                t_dept = cat_obj.responsible_department_id
                t_due = base_created + timedelta(days=int(cat_obj.sla_days or 7))
                t_assignee = None
            task_service.create_or_ensure_task(
                db,
                reference_no=ref_no,
                category_id=cid,
                department_id=t_dept,
                status=grievance.status or "RECEIVED",
                due_date=t_due,
                assignee=t_assignee,
                actor="INTAKE_MULTI",
                reason="multi-category intake rule",
            )
        any_sens, any_mask, all_auto = task_service.category_protection_flags(db, ref_no)
        if any_mask:
            grievance.identity_mask = True
        if any_sens:
            grievance.status = "SENSITIVE_HOLD"
            grievance.identity_mask = True
            grievance.needs_review = True
            grievance.policy_verdict = "SENSITIVE_HOLD"
        if not all_auto and grievance.status in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED"):
            grievance.status = "TRIAGED"
            grievance.needs_review = True
            grievance.policy_verdict = "HUMAN_REVIEW"
        task_service.sync_complaint_due_date(db, grievance)

    if settings.POLICY_APPLY_ENABLED and chosen_cat:
        from app.services import policy_apply
        rule = policy_apply.resolve_rule(db, chosen_cat, grievance.taluka)
        base_created = grievance.created_at or datetime.now(timezone.utc).replace(tzinfo=None)
        if base_created.tzinfo is not None:
            base_created = base_created.astimezone(timezone.utc).replace(tzinfo=None)
        if rule["department_id"]:
            grievance.department_id = rule["department_id"]
        if rule["duty_officer"] and not grievance.assigned_to:
            grievance.assigned_to = rule["duty_officer"]
        if rule["human_review"]:
            grievance.needs_review = True
            if grievance.policy_verdict == "AUTO_HANDLE":
                grievance.policy_verdict = "HUMAN_REVIEW"
        if not task_service.multi_category_enabled():
            grievance.due_date = base_created + timedelta(days=int(rule["sla_days"] or 7))
            db.flush()
            for t in task_service.get_tasks(db, ref_no):
                task_service.update_task_fields(
                    db, t, actor="POLICY_APPLY", reason="local/active policy at intake",
                    department_id=grievance.department_id,
                    assignee=grievance.assigned_to,
                    due_date=grievance.due_date,
                )

    location.protect(db, grievance)
    grievance.location_needs_review = location.needs_review(grievance)
    pre_priority = grievance.priority

    sec_dept = detect_secondary_department(norm_en, grievance.department_id)
    if task_service.enabled():
        # a second department counts only once it has a task; otherwise the senior is asked
        db.flush()
        have = [t.department_id for t in task_service.active_tasks(db, ref_no)
                if t.department_id and t.department_id != grievance.department_id]
        if not have:
            for cid, dept in ask_senior + [(None, sec_dept)]:
                if two_department.suggest(db, grievance, dept, cid):
                    break
        sec_dept = have[0] if have else None
    if sec_dept:
        grievance.secondary_department_id = sec_dept
        if not db.query(WorkOrder).filter(WorkOrder.grievance_id == ref_no, WorkOrder.department_id == sec_dept).first():
            sec_d = db.get(Department, sec_dept)
            db.add(WorkOrder(
                grievance_id=ref_no,
                department_id=sec_dept,
                assignee="Nodal Officer",
                mock_webhook_id=sec_d.mock_webhook_id if sec_d else f"MOCK-WEBHOOK-{sec_dept}",
                payload=json.dumps({"work_order_id": f"WO-SEC-{ref_no}", "department": sec_dept, "note": "Mixed-department co-routing"}),
                status="DISPATCHED",
            ))

    rec_eval = clustering_engine.verify_recurrence_claim(grievance, db) if is_recurring else None
    ensure_grievance_token(grievance, db)

    joined = False
    if join_handle and not grievance.identity_mask:
        uid = int(grievance.citizen_id.split("_", 1)[1]) if grievance.citizen_id.startswith("citizen_") else 0
        try:
            jt = similar_service.precheck_join(db, uid, grievance.citizen_id, join_handle)
            sc = (read_handle(settings.SECRET_KEY, join_handle, uid) or {}).get("score", 0.0)
            suggested_incident = similar_service.join_incident(db, grievance, jt, sc, grievance.citizen_id)
            joined = suggested_incident is not None
        except similar_service.JoinError:
            suggested_incident = clustering_engine.check_and_cluster(grievance=grievance, db=db)
    else:
        suggested_incident = clustering_engine.check_and_cluster(grievance=grievance, db=db)

    if suggested_incident and not suggested_incident.geohash:
        suggested_incident.geohash = grievance.geohash

    db.commit()

    evidence_packet["geohash"] = grievance.geohash
    evidence_packet["incident_token"] = grievance.incident_token
    evidence_packet["secondary_department_id"] = grievance.secondary_department_id
    evidence_packet["priority"] = grievance.priority
    evidence_packet["urgency_escalated"] = grievance.priority != pre_priority
    if rec_eval is not None:
        evidence_packet["recurrence_evaluation"] = {k: rec_eval[k] for k in ("verified", "raised", "matching_past_count")}
    if photo_analysis is not None:
        evidence_packet["photo_analysis"] = photo_analysis
    if suggested_incident:
        evidence_packet["duplicate_grouping"] = {
            "incident_id": suggested_incident.id,
            "status": suggested_incident.status,
            "report_count": suggested_incident.report_count,
            "incident_token": suggested_incident.incident_token,
            "urgency_escalated_to": grievance.priority,
            "joined": joined,
            "note": "Possible match with an earlier report. Not linked until an officer confirms.",
        }
    return evidence_packet
