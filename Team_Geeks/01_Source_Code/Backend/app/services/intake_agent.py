"""
Conversational Intake Agent.
Implements Module 01 (Intake & Citizen Dialog):
- Multi-turn conversation across Marathi, Hindi, English, and code-mixed inputs.
- Validates input (screens out gibberish/mashing).
- Extracts problem description, taluka (16 official Nanded talukas), and locality.
- Generates normalized English text for cross-lingual RAG retrieval.
- Intercepts sensitive concerns immediately (women safety, child protection, live wire, threat).
- Asks targeted follow-up question in the citizen's native language.
- Produces a structured draft requiring citizen confirmation before ticket creation.
"""
import uuid
import json
import re
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.services import sentiment
from app.services import chat_guard, safety_model, urgency
from app.services import urgency as urgency_levels
from app.services.sarvam import sarvam_client, IntakeDraft
from app.services.safety_guard import safety_guard, may_send_to_ai
from app.services.normalizer import normalize_to_english
from app.services.classifier import classify_category
from app.core.observability import redact_pii
from app.db.models import Grievance, StatusHistory, AuditLog, Category

logger = logging.getLogger(__name__)

# Basic sanity gate (from Shikayat Sarathi validation logic)
def is_valid_input(text: str) -> tuple[bool, str]:
    cleaned = text.strip()
    if len(cleaned) < 5:
        return False, "Please provide a little more detail about your issue."
    alpha_chars = sum(1 for c in cleaned if c.isalpha())
    if alpha_chars < 3:
        return False, "Please describe the problem using words rather than just numbers or symbols."
    return True, ""


def build_confirmation_reply(language, description, locality, taluka, urgency) -> str:
    """The 'please review and confirm' message, in the citizen's language."""
    loc = f"{locality or ''}, {taluka or ''}"
    level = urgency_levels.label(urgency)
    if language == "Marathi":
        return f"तुमची तक्रार नोंदवण्यासाठी तयार आहे. कृपया तपशील तपासा आणि खात्री करा:\n- समस्या: {description}\n- ठिकाण: {loc}\n- निकड: {level}"
    if language == "Hindi":
        return f"आपकी शिकायत दर्ज करने के लिए तैयार है। कृपया विवरण की पुष्टि करें:\n- समस्या: {description}\n- स्थान: {loc}\n- प्राथमिकता: {level}"
    return f"Your grievance draft is ready. Please review and confirm:\n- Issue: {description}\n- Location: {loc}\n- Urgency: {level}"


def _screen(original: str, english):
    """Keyword guard on the citizen text and its translation. The translation can only add caution."""
    res = safety_guard.inspect(original)
    if not res.is_sensitive and english:
        other = safety_guard.inspect(english)
        if other.is_sensitive or (other.identity_mask and not res.identity_mask):
            return other
    return res


def _parse_draft(raw: str) -> IntakeDraft:
    """Read the first JSON object in the reply, even with words or code fences around it."""
    data, _ = json.JSONDecoder().raw_decode(raw, raw.index("{"))
    data = {k: v for k, v in data.items() if v is not None}
    try:
        conf = max(0.0, min(1.0, float(data.get("category_confidence", 0.55))))
    except (TypeError, ValueError):
        conf = 0.55
    data["category_confidence"] = round(conf, 3)
    return IntakeDraft(**data)


class IntakeAgent:
    def __init__(self, sarvam=sarvam_client):
        self.sarvam = sarvam

    def process_turn(
        self,
        conversation_history: list[Dict[str, str]],
        current_message: str,
        db: Session
    ) -> Dict[str, Any]:
        """
        Processes a turn of citizen conversation.
        Returns:
            draft: IntakeDraft
            assistant_reply: text to show the citizen
            action_required: "CONFIRMATION" | "FOLLOWUP" | "ERROR"
        """
        valid, err_msg = is_valid_input(current_message)
        if not valid:
            return {
                "draft": None,
                "assistant_reply": err_msg,
                "action_required": "ERROR"
            }

        # Build compact official category list for the LLM
        cats = db.query(Category).order_by(Category.category_id).all()
        cat_guide = "; ".join(f"{c.category_id}:{c.subcategory}" for c in cats)

        # Build prompt for Sarvam LLM
        system_instruction = (
            "You are an empathetic, efficient Grievance Intake Officer for Nanded District administration. "
            "Your task is to convert citizen complaints (in Marathi, Hindi, English, or mixed) into a structured draft.\n"
            f"Official Categories (pick exact category_id): {cat_guide}\n"
            "Requirements:\n"
            "1. Extract the core problem description, taluka (in Nanded district), and locality.\n"
            "2. Produce normalized_english: a literal English translation of the complaint. Keep every negation and number, keep place names as written, add no facts, copy the text if it is already English.\n"
            "3. Pick the exact category_id from Official Categories above (use C028 if truly unclear).\n"
            "4. If location or issue clarity is missing, ask ONE specific, polite follow-up question in the citizen's exact language.\n"
            "5. If all basic details are present, set is_ready_for_confirmation=True.\n"
            "Return pure JSON matching the schema: "
            '{"category_id": str|null, "category_name": str|null, "category_confidence": float (0.0-1.0), '
            '"category_alternatives": [{"category_id": str, "score": float}], "is_multi_issue": bool, '
            '"description": str, "normalized_english": str|null, '
            '"taluka": str|null, "locality": str|null, "urgency": "LOW"|"MEDIUM"|"HIGH"|"CRITICAL", '
            '"missing_details": [str], "followup_question": str|null, "language": str, "is_ready_for_confirmation": bool}'
        )

        scrubbed_message = redact_pii(current_message)
        messages = [{"role": "system", "content": system_instruction}]
        for turn in conversation_history:
            if turn.get("role") == "user" and chat_guard.small_talk(str(turn.get("content", ""))):
                continue      # "hello" or "yes" must not become the complaint
            messages.append({"role": turn.get("role", "user"), "content": redact_pii(str(turn.get("content", "")))})
        messages.append({"role": "user", "content": scrubbed_message})

        # Checked BEFORE any model call: sensitive wording anywhere in the chat stays on this server
        sensitive_talk = not may_send_to_ai(*[m["content"] for m in messages if m["role"] == "user"])
        raw_output = (
            self.sarvam._mock_chat_completion(messages) if sensitive_talk
            else self.sarvam.chat_completion(messages, max_tokens=1200))
        ai_mode = getattr(self.sarvam, "last_ai_mode", "fallback")

        try:
            draft = _parse_draft(raw_output)
        except Exception as e:
            logger.warning("Unusable model reply (%s); using the offline extractor", type(e).__name__)
            ai_mode = "fallback"
            # The offline extractor reads the whole conversation, so an earlier place or problem is not forgotten
            draft = _parse_draft(self.sarvam._mock_chat_completion(messages))

        if not draft.normalized_english:
            draft.normalized_english = normalize_to_english(draft.description)

        # Safety check on the original description and on the English translation
        guard_res = _screen(draft.description, draft.normalized_english)
        if guard_res.is_sensitive:
            draft.category_id = guard_res.sensitive_category_id
            # Sensitive emergencies do not delay triage for missing details
            draft.is_ready_for_confirmation = True

        # Validate category_id against official Category Master; re-classify if missing/invalid
        if not draft.category_id or not db.get(Category, draft.category_id):
            cls = classify_category(draft.description, db, normalized_english=draft.normalized_english)
            draft.category_id = cls["category_id"]
            draft.category_confidence = min(draft.category_confidence, cls["confidence"])
            if not draft.category_alternatives:
                draft.category_alternatives = cls["alternatives"]

        # Server-computed: whatever the chat model said about urgency is ignored
        draft.urgency = urgency.preview(db.get(Category, draft.category_id), guard_res)

        if draft.is_multi_issue and not guard_res.is_sensitive:
            draft.is_ready_for_confirmation = False
            if draft.language == "Marathi":
                reply = "तुमच्या तक्रारीत एकापेक्षा जास्त समस्या दिसत आहेत. कृपया कोणती मुख्य समस्या आधी नोंदवायची ते सांगा (दुसरी तक्रार आपण स्वतंत्रपणे नोंदवू शकता)."
            elif draft.language == "Hindi":
                reply = "आपकी शिकायत में एक से अधिक समस्याएं हैं। कृपया बताएं कि पहले कौन-सी मुख्य समस्या दर्ज करनी है (दूसरी शिकायत आप अलग से दर्ज कर सकते हैं)।"
            else:
                reply = "Your message mentions multiple separate issues. Which issue would you like to file first? (You can file the other one separately right after.)"
            return {
                "draft": draft.model_dump(),
                "assistant_reply": reply,
                "action_required": "FOLLOWUP",
                "ai_mode": ai_mode,
            }

        if draft.is_ready_for_confirmation:
            reply = build_confirmation_reply(draft.language, draft.description, draft.locality, draft.taluka, draft.urgency)
            action = "CONFIRMATION"
        else:
            reply = draft.followup_question or "Please provide more details regarding your location."
            action = "FOLLOWUP"

        return {
            "draft": draft.model_dump(),
            "assistant_reply": reply,
            "action_required": action,
            "ai_mode": ai_mode,
        }

    def confirm_and_submit(
        self,
        draft_data: Dict[str, Any],
        citizen_id: str,
        db: Session,
        model_check=...,
        defer_classification: bool = False,
        ref_no: Optional[str] = None,
    ) -> Grievance:
        """
        Citizen confirms the draft. Persists the grievance with a unique reference number,
        records initial status history, and logs the intake audit event.
        When defer_classification=True (async queue path), skips AI/ML models and only
        runs the cheap keyword safety/urgency check.
        """
        ref_no = ref_no or f"GRV-2026-{uuid.uuid4().hex[:10].upper()}"
        raw_text = draft_data["description"]
        norm_text = raw_text if defer_classification else (draft_data.get("normalized_english") or normalize_to_english(raw_text))

        # Cheap keyword-only safety/urgency check (never loads any model)
        guard_res = _screen(raw_text, draft_data.get("normalized_english"))
        # the summary may leave something out, so the citizen's own words are screened too (they only add caution)
        if not guard_res.is_sensitive and draft_data.get("original"):
            own = _screen(draft_data["original"], None)
            if own.is_sensitive or (own.identity_mask and not guard_res.identity_mask):
                guard_res = own
        if defer_classification:
            is_sens = bool(guard_res.is_sensitive)
            prio = urgency.safety_floor(guard_res) or ("L6" if is_sens else "L3")
            grievance = Grievance(
                reference_no=ref_no,
                citizen_id=citizen_id,
                raw_text=raw_text,
                normalized_text=None,
                language=draft_data.get("language", "English"),
                # A hold keeps its category, so the worker (which reads only the original text) cannot lose it
                category_id=guard_res.sensitive_category_id if is_sens else None,
                department_id=None,
                taluka=draft_data.get("taluka") or "Unknown",
                locality=draft_data.get("locality") or "Unknown",
                identity_mask=bool(guard_res.identity_mask or is_sens),
                sentiment=sentiment.detect(draft_data.get("original"), raw_text),   # display only
                priority=prio,
                urgency_level=prio,
                status="SENSITIVE_HOLD" if is_sens else "RECEIVED",
                policy_verdict="SENSITIVE_HOLD" if is_sens else None,
                policy_rule="RULE_SENSITIVE_HOLD" if is_sens else None,
                needs_review=True if is_sens else False,
                review_reason="SENSITIVE_KEYWORD_SUBMIT" if is_sens else None,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
            db.add(grievance)
            db.flush()
            db.add(StatusHistory(
                grievance_id=ref_no,
                from_status=None,
                to_status=grievance.status,
                actor="CITIZEN_CONFIRMED",
                note="Grievance received, waiting for processing.",
            ))
            db.add(AuditLog(
                actor="API_SUBMIT",
                agent_name="SubmitQueue",
                tool_action="queue_submission",
                affected_record=ref_no,
                confidence=1.0,
                policy_rule="RULE_SENSITIVE_HOLD" if is_sens else "RULE_QUEUED_SUBMISSION",
                summary=f"Grievance queued for background processing ({grievance.status}).",
            ))
            return grievance

        cat_id = draft_data.get("category_id")
        if not isinstance(cat_id, str) or not re.fullmatch(r"C\d{3}", cat_id):
            cat_id = None
        if guard_res.is_sensitive and guard_res.sensitive_category_id:
            cat_id = guard_res.sensitive_category_id
        # Model screen (skipped when the keywords already hold it). It can only add caution.
        identity_mask = guard_res.identity_mask
        flagged = None
        screen = None
        if not guard_res.is_sensitive:
            if model_check is ...:
                allowed = may_send_to_ai(raw_text, draft_data.get("normalized_english"))
                model_check = safety_model.check(raw_text) if allowed else None
            if model_check:
                screen = model_check
                if model_check["category_id"]:
                    flagged = cat_id = model_check["category_id"]
                    identity_mask = True
        if not cat_id or not db.get(Category, cat_id):
            cat_id = classify_category(raw_text, db, normalized_english=norm_text)["category_id"]

        # What officers taught us about complaints like this one (not for safety-sensitive cases)
        learn_dec = None
        if not guard_res.is_sensitive and not flagged:
            from app.services import learned_routes
            try:
                conf0 = float(draft_data.get("category_confidence", 0.55))
            except (TypeError, ValueError):
                conf0 = 0.55
            learn_dec = learned_routes.apply(db, raw_text, cat_id, conf0, english=norm_text)
            proposed_cat = cat_id
            if learn_dec.routed_by == "learned" or learn_dec.trial:
                draft_data["category_confidence"] = learn_dec.confidence       # read back by the confirm endpoint
                cat_id = learn_dec.category_id

        grievance = Grievance(
            reference_no=ref_no,
            citizen_id=citizen_id,
            raw_text=raw_text,
            normalized_text=norm_text,
            language=draft_data.get("language", "English"),
            category_id=cat_id,
            taluka=draft_data.get("taluka") or "Unknown",
            locality=draft_data.get("locality") or "Unknown",
            identity_mask=identity_mask,
            sentiment=sentiment.detect(draft_data.get("original"), raw_text),   # display only
            status="RECEIVED",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
            updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        urgency.assess_submission(db, grievance, db.get(Category, cat_id), guard_res, screen)
        db.add(grievance)
        db.flush()
        grievance.model_sensitive_category = flagged      # read by the orchestrator in this request
        if learn_dec is not None and (learn_dec.routed_by == "learned" or learn_dec.trial):
            from app.services import learned_routes
            learned_routes.record_audit(db, ref_no, learn_dec.info(), learn_dec.routed_by, learn_dec.confidence, proposed_cat)
        if flagged:
            db.add(AuditLog(actor="AI_SAFETY_MODEL", agent_name="SafetyModel", model_name=sarvam_client.chat_model,
                            tool_action="model_safety_hold", affected_record=ref_no,
                            summary=f"Model screen held this under {flagged}; keywords had not."))

        # Status History entry
        history_entry = StatusHistory(
            grievance_id=ref_no,
            from_status=None,
            to_status="RECEIVED",
            actor="CITIZEN_CONFIRMED",
            note="Citizen confirmed structured draft. Grievance registered in system."
        )
        db.add(history_entry)

        # Audit Log entry
        audit = AuditLog(
            actor="AI_INTAKE_AGENT",
            agent_name="IntakeAgent",
            model_name=sarvam_client.chat_model,
            tool_action="confirm_and_submit",
            affected_record=ref_no,
            confidence=1.0,
            policy_rule="RULE_INTAKE_CONFIRMATION",
            summary=f"New grievance submitted by citizen with confirmed location: {grievance.locality}, {grievance.taluka}."
        )
        db.add(audit)
        db.commit()
        db.refresh(grievance)
        return grievance

intake_agent = IntakeAgent()
