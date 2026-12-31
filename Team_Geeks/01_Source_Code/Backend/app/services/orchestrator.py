"""
End-to-End Grievance Orchestrator with Observability Spans.
Connects:
Intake -> Case Memory RAG -> Confidence Fusion -> Deterministic Policy Gate -> Action Agent -> Langfuse Trace
"""
import logging
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from dataclasses import replace
from app.db.models import AuditLog, Grievance
from app.services.safety_guard import safety_guard
from app.services.action_agent import action_agent
from app.services import auto_resolve, demo_trace
from app.core.observability import tracer
from app.services.agent_loop import run_triage, ModelBudget

logger = logging.getLogger(__name__)

def calculate_fused_confidence(
    llm_conf: float,
    top_similarity: float,
    neighbor_agreement: float
) -> float:
    """
    Combines LLM classification confidence with retrieval signals:
    fused = 0.40 * llm_conf + 0.30 * neighbor_agreement + 0.20 * top_similarity + 0.10 (base)
    """
    fused = (0.40 * llm_conf) + (0.30 * neighbor_agreement) + (0.20 * top_similarity) + 0.10
    return round(min(max(fused, 0.0), 1.0), 3)


class GrievanceOrchestrator:
    def process_grievance(
        self,
        grievance: Grievance,
        db: Session,
        llm_confidence: float = 0.55,
        planner_fn=None,
        planner_mode: Optional[str] = None,
        budget=None,
    ) -> Dict[str, Any]:
        """
        Runs the full intelligent pipeline for a confirmed grievance with full tracing.
        Guarantees multilingual RAG support and zero sensitive leakage.
        """
        # 0. Safety interceptor pre-check runs BEFORE the trace is opened, so a sensitive complaint's trace is
        #    created already private and never records the citizen's pseudonymous id.
        guard_res = safety_guard.inspect(grievance.raw_text)
        flagged = getattr(grievance, "model_sensitive_category", None)
        if flagged and not guard_res.is_sensitive:
            guard_res = replace(guard_res, is_sensitive=True, sensitive_category_id=flagged, identity_mask=True,
                                detected_concept="Model safety screen",
                                reason="The model screen found possible danger to a person.",
                                escalation_rule="RULE_01_SENSITIVE_CATEGORY_HOLD")
        if guard_res.is_sensitive:
            grievance.identity_mask = True
        trace_id = tracer.create_trace(
            reference_no=grievance.reference_no,
            citizen_id=grievance.citizen_id,
            is_identity_masked=bool(grievance.identity_mask),
            is_sensitive=bool(guard_res.is_sensitive),
        )

        tracer.log_span(
            trace_id=trace_id,
            name="Intake",
            input_data={"reference_no": grievance.reference_no},
            output_data={"taluka": grievance.taluka, "category_id": grievance.category_id, "translated": bool(grievance.normalized_text)},
            is_identity_masked=bool(grievance.identity_mask),
        )

        # 1-4. Guarded agent loop: retrieval -> (optional refine) -> duplicate check -> policy gate -> finish.
        #      The model only proposes tool calls; code validates, guards and executes them (see agent_loop.py).
        #      Sensitive-looking complaints never go to the planning model at all.
        search_query = grievance.normalized_text or grievance.raw_text
        triage_budget = budget or ModelBudget()   # one budget per complaint, shared by triage and write phases
        triage = run_triage(
            grievance=grievance, db=db, trace_id=trace_id, llm_confidence=llm_confidence,
            guard_res=guard_res, query=search_query,
            planner_fn=planner_fn, planner_mode=planner_mode, budget=triage_budget,
            allow_model=not guard_res.is_sensitive,
        )
        st = triage.state
        search_results = st.results or {}
        neighbors = search_results.get("neighbors", [])
        retrieval_quality = search_results.get("retrieval_quality", "WEAK")
        category = st.category
        fused_confidence = st.fused
        decision = st.decision

        # 4b. May this be answered without an officer? Decided in code; the reason is traced either way.
        #     A case answered earlier is never processed again, so a retry cannot undo a citizen's dispute.
        answered_before = auto_resolve.already_answered(db, grievance.reference_no)
        if answered_before:
            auto = auto_resolve.AutoResolveDecision(True, "already_answered", "Answered on an earlier run.")
        else:
            auto = auto_resolve.decide(grievance, category, decision, db, sensitive=bool(guard_res.is_sensitive))
        tracer.log_span(
            trace_id=trace_id,
            name="Auto_Resolve_Decision",
            input_data={"reference_no": grievance.reference_no,
                        "category_id": category.category_id if category else None,
                        "confidence": decision.confidence},
            output_data={"approved": auto.approved, "code": auto.code, "why": auto.reason},
            is_identity_masked=bool(decision.identity_mask or guard_res.is_sensitive),
        )

        # 5. Real-World Action Execution
        if answered_before:
            action_result = {"actions_taken": []}
        elif auto.approved:
            action_result = action_agent.resolve_information_request(grievance, category, decision, auto, db)
        else:
            action_result = action_agent.execute_workflow(
                grievance=grievance,
                category=category,
                decision=decision,
                db=db,
                trace_id=trace_id,
                planner_fn=planner_fn,
                planner_mode=planner_mode,
                budget=triage_budget,
                allow_model=not guard_res.is_sensitive,
            )

        tracer.log_span(
            trace_id=trace_id,
            name="Action_Agent_Execution",
            input_data={"verdict": decision.verdict, "status": grievance.status},
            output_data={"actions_executed": action_result["actions_taken"]},
            is_identity_masked=decision.identity_mask
        )

        # Public trace link for judging and audit
        # Sensitive / identity-masked cases stay private; only routine cases get a public link.
        public_trace_link = tracer.get_public_trace_link(
            trace_id,
            is_sensitive=(decision.verdict == "SENSITIVE_HOLD"),
            is_identity_masked=bool(decision.identity_mask),
        )

        # Keep the public link: the queue path has no HTTP response to return it in
        if public_trace_link and decision.verdict != "SENSITIVE_HOLD" and not decision.identity_mask:
            if not db.query(AuditLog).filter(AuditLog.affected_record == grievance.reference_no, AuditLog.tool_action == "trace_link").first():
                db.add(AuditLog(actor="OBSERVABILITY", tool_action="trace_link",
                                affected_record=grievance.reference_no, summary=public_trace_link))

        # v40.8: synthetic demo cases only (checked inside). Kept for an admin to publish; never breaks processing.
        try:
            write_steps = (action_result.get("write_phase") or {}).get("steps") or []
            demo_trace.record(db, grievance, {
                "rules": [decision.rule_id],
                "decision": {"verdict": decision.verdict, "category_id": category.category_id if category else None,
                             "identity_masked": decision.identity_mask, "can_auto_resolve": decision.can_auto_resolve},
                "auto_resolve": {"approved": auto.approved, "code": auto.code},
                "confidence": fused_confidence, "retrieval_quality": retrieval_quality,
                "retrieved_case_ids": [n["grievance_id"] for n in neighbors[:3]],
                "steps": [dict(s, phase="triage") for s in st.steps] + [dict(s, phase="write") for s in write_steps],
            })
        except Exception as e:
            logger.warning("demo trace record failed (%s)", type(e).__name__)

        # 6. Build Explainability & Evidence Packet
        evidence_packet = {
            "reference_no": grievance.reference_no,
            "status": grievance.status,
            "public_trace_link": public_trace_link,
            "category": {
                "category_id": category.category_id if category else None,
                "category": category.category if category else None,
                "subcategory": category.subcategory if category else None,
                "sla_days": category.sla_days if category else None,
                "sensitive_flag": category.sensitive if category else False,
                "identity_hiding_flag": category.identity_hiding if category else False,
            },
            "decision": {
                "verdict": decision.verdict,
                "rule_id": decision.rule_id,
                "rule_reason": decision.reason,
                "fused_confidence": fused_confidence,
                "can_auto_resolve": decision.can_auto_resolve,
                "identity_masked": decision.identity_mask
            },
            "retrieval_evidence": {
                "retrieval_quality": retrieval_quality,
                "suggested_resolution_note": search_results.get("suggested_resolution_note"),
                "similar_precedents": [
                    {
                        "grievance_id": n["grievance_id"],
                        "similarity": n["similarity"],
                        "subcategory": n["subcategory"],
                        "locality": "PROTECTED" if n["sensitive"] else n["locality"],
                        "resolution_summary": "[Confidential precedent - officer view only]" if n["sensitive"] else n["resolution_text"],
                        "citizen_feedback": n["citizen_feedback"],
                        "resolution_quality": n.get("resolution_quality", "NEUTRAL"),
                        "days_to_resolve": n.get("days_to_resolve"),
                        "sensitive": n["sensitive"]
                    }
                    for n in neighbors[:3]
                ]
            },
            "auto_resolve": {"approved": auto.approved, "code": auto.code, "reason": auto.reason},
            "actions_executed": action_result["actions_taken"],
            "agent": dict(triage.summary(), write_phase=action_result.get("write_phase"),
                          model_calls_total=triage_budget.used),
        }

        return evidence_packet

orchestrator = GrievanceOrchestrator()
