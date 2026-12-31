"""
Langfuse Observability & Public Trace Manager with PII Redaction Layer (Langfuse v5 SDK).
Satisfies PRD R30 & R31:
- Trace per grievance with spans: Intake -> Retrieval -> Policy -> Action
- Public trace URL for non-sensitive, non-identity-masked cases only
- PII Redaction Layer: Strips phone numbers, emails, Aadhaar IDs, names, and raw complaint text
  before shipping spans.
"""
import hashlib
import logging
import os
import re
import threading
from typing import Any, Dict, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

# PII Redaction regex patterns
PHONE_PATTERN = re.compile(r"(\+?91[\-\s]?)?[6-9]\d{9}")
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
AADHAAR_PATTERN = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")

_SENSITIVE_SPAN_KEYS = {
    "raw_text",
    "complaint_text",
    "description",
    "citizen_name",
    "full_name",
    "complainant_name",
    "phone",
    "mobile",
    "phone_number",
}


_SCRUB_AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
# \d also matches Devanagari digits; a mobile number may be written with spaces or hyphens
_SCRUB_PHONE = re.compile(r"(?<!\d)(?:\+?(?:91|९१)[\s-]?|[0०])?[6-9६-९](?:[\s-]?\d){9}(?!\d)")


def scrub_text(text: str) -> str:
    """Remove email addresses, ID numbers and mobile numbers before text is stored or sent to a model."""
    text = EMAIL_PATTERN.sub("[removed]", text)
    return _SCRUB_PHONE.sub("[removed]", _SCRUB_AADHAAR.sub("[removed]", text))


def redact_pii(data: Any, is_identity_masked: bool = False) -> Any:
    """Recursively redacts personally identifiable information from trace payloads."""
    if isinstance(data, str):
        text = PHONE_PATTERN.sub("[REDACTED_PHONE]", data)
        text = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
        text = AADHAAR_PATTERN.sub("[REDACTED_ID]", text)
        if is_identity_masked:
            # If identity hiding is active, mask any complainant-related identity tokens
            text = re.sub(r"citizen_[a-zA-Z0-9_]+", "ANONYMOUS_PROTECTED", text)
        return text
    elif isinstance(data, dict):
        return {k: redact_pii(v, is_identity_masked) for k, v in data.items()}
    elif isinstance(data, list):
        return [redact_pii(item, is_identity_masked) for item in data]
    return data


def _sanitize_span_payload(data: Any, is_identity_masked: bool = False) -> Any:
    """Redact PII and strip raw complaint text, names, and phone keys before sending spans."""
    cleaned = redact_pii(data, is_identity_masked=is_identity_masked)
    if isinstance(cleaned, dict):
        out = {}
        for k, v in cleaned.items():
            if str(k).lower() in _SENSITIVE_SPAN_KEYS:
                out[k] = "[REDACTED]"
            else:
                out[k] = _sanitize_span_payload(v, is_identity_masked=is_identity_masked)
        return out
    if isinstance(cleaned, list):
        return [_sanitize_span_payload(item, is_identity_masked=is_identity_masked) for item in cleaned]
    return cleaned


def _deterministic_trace_id(seed: str) -> str:
    return hashlib.sha256((seed or "").encode("utf-8")).hexdigest()[:32]


def _setting(name: str, default: str = "") -> str:
    """The environment first, then .env (read by app.core.config; it does not put values into os.environ)."""
    # names that Settings does not declare are kept in lower case
    return os.getenv(name) or str(getattr(settings, name, None) or getattr(settings, name.lower(), None) or "") or default


class GrievanceTracer:
    def __init__(self):
        self.public_key = _setting("LANGFUSE_PUBLIC_KEY")
        self.secret_key = _setting("LANGFUSE_SECRET_KEY")
        self.host = _setting("LANGFUSE_HOST", "https://cloud.langfuse.com")
        self.client = None
        self._lock = threading.Lock()
        self._traces: Dict[str, Dict[str, Any]] = {}
        self._public_traces: set[str] = set()

        if self.public_key and self.secret_key:
            try:
                from langfuse import Langfuse
                self.client = Langfuse(
                    public_key=self.public_key,
                    secret_key=self.secret_key,
                    host=self.host,
                )
                logger.info("Langfuse client initialized successfully.")
            except Exception as e:
                logger.warning("Failed to initialize Langfuse SDK: %s. Tracing disabled.", e)

    @property
    def is_enabled(self) -> bool:
        return self.client is not None

    def create_trace(
        self,
        reference_no: str,
        citizen_id: str,
        is_identity_masked: bool = False,
        is_sensitive: bool = False,
    ) -> str:
        """Creates a 32-hex trace ID and root observation for the grievance run."""
        private = bool(is_identity_masked or is_sensitive)
        # A routine trace becomes public, so the account id is never sent: it can identify the citizen.
        masked_citizen = "ANONYMOUS_PROTECTED" if private else "CITIZEN"

        if self.is_enabled:
            try:
                # Sensitive/masked cases must never reuse a deterministic reference_no trace_id
                # so they cannot collide with or append spans onto an earlier public trace.
                trace_id = self.client.create_trace_id(seed=None if private else reference_no)
                if not private:
                    with self._lock:
                        if trace_id in self._public_traces:
                            trace_id = self.client.create_trace_id(seed=None)
                root = self.client.start_observation(
                    trace_context={"trace_id": trace_id},
                    name=f"Grievance_Redressal_{reference_no}",
                    as_type="span",
                    input={"reference_no": reference_no, "user_id": masked_citizen},
                    metadata={
                        "reference_no": reference_no,
                        "system": "HackFusion 4.0 Agent",
                        "sensitive": bool(is_sensitive),
                        "identity_masked": bool(is_identity_masked),
                    },
                )
                with self._lock:
                    self._traces[trace_id] = {
                        "root": root,
                        "is_sensitive": bool(is_sensitive),
                        "is_identity_masked": bool(is_identity_masked),
                    }
                return trace_id
            except Exception as e:
                logger.warning("Langfuse trace creation failed: %s", e)

        return _deterministic_trace_id(reference_no)

    def log_span(
        self,
        trace_id: str,
        name: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        is_identity_masked: bool = False,
        is_sensitive: bool = False,
    ):
        """Logs a child span under the trace root observation with PII and raw-text sanitization."""
        private = bool(is_identity_masked or is_sensitive)
        clean_input = _sanitize_span_payload(input_data, private)
        clean_output = _sanitize_span_payload(output_data, private)
        clean_metadata = _sanitize_span_payload(metadata or {}, private)

        if not self.is_enabled:
            return

        with self._lock:
            if private and trace_id in self._public_traces:
                logger.info("Skipping sensitive span on already-public trace %s", trace_id)
                return
            state = self._traces.get(trace_id)
            if state is not None:
                if is_identity_masked:
                    state["is_identity_masked"] = True
                if is_sensitive:
                    state["is_sensitive"] = True
                root = state.get("root")
            else:
                root = None

        trace_context = (
            {"trace_id": trace_id, "parent_span_id": root.id}
            if root is not None
            else {"trace_id": trace_id}
        )
        try:
            span = self.client.start_observation(
                trace_context=trace_context,
                name=name,
                as_type="span",
                input=clean_input,
                output=clean_output,
                metadata=clean_metadata,
            )
            span.end()
        except Exception as e:
            logger.warning("Langfuse span logging failed: %s", e)

    def end_trace(
        self,
        trace_id: str,
        is_sensitive: bool = False,
        is_identity_masked: bool = False,
        make_public: bool = False,
    ) -> Optional[str]:
        """Ends the root span, optionally marks non-sensitive traces public, flushes, and returns URL if enabled."""
        with self._lock:
            state = self._traces.pop(trace_id, None)

        if not self.is_enabled:
            return None

        private = bool(
            is_sensitive
            or is_identity_masked
            or (state and (state.get("is_sensitive") or state.get("is_identity_masked")))
        )
        root = state.get("root") if state else None
        try:
            if root is not None:
                if make_public and not private:
                    with self._lock:
                        self._public_traces.add(trace_id)
                    root.set_trace_as_public()
                root.end()
            self.client.flush()
            return self.client.get_trace_url(trace_id=trace_id) or None
        except Exception as e:
            logger.warning("Langfuse trace finish/URL lookup failed: %s", e)
            return None

    def publish_sanitised(self, payload: Dict[str, Any]) -> Optional[str]:
        """Sends an already sanitised synthetic demo decision as a NEW public trace and returns its URL.
        The id is random (not derived from a reference number), so it cannot be joined to the private trace."""
        if not self.is_enabled:
            return None
        try:
            trace_id = self.client.create_trace_id()
            root = self.client.start_observation(
                trace_context={"trace_id": trace_id}, name="Synthetic_Demo_Decision_Trace", as_type="span",
                input={"synthetic_demo": True},
                output={"decision": payload["decision"], "confidence": payload["confidence"]})
            ctx = {"trace_id": trace_id, "parent_span_id": root.id}
            for name, output in (("Rules", {"rules": payload["rules"]}),
                                 ("Retrieved_Cases", {"retrieval_quality": payload["retrieval_quality"],
                                                      "case_ids": payload["retrieved_case_ids"]}),
                                 ("Agent_Steps", {"steps": payload["steps"]})):
                self.client.start_observation(trace_context=ctx, name=name, as_type="span", output=output).end()
            root.set_trace_as_public()
            root.end()
            self.client.flush()
            return self.client.get_trace_url(trace_id=trace_id) or None
        except Exception as e:
            logger.warning("Langfuse demo trace publish failed (%s)", type(e).__name__)
            return None

    def get_public_trace_link(
        self,
        trace_id: str,
        is_sensitive: bool = False,
        is_identity_masked: bool = False,
    ) -> Optional[str]:
        """Finalizes the trace and returns the Langfuse trace URL, or None when disabled/failed."""
        if not self.is_enabled:
            with self._lock:
                self._traces.pop(trace_id, None)
            logger.debug("Langfuse is not configured; no trace link for %s", trace_id)
            return None
        return self.end_trace(
            trace_id,
            is_sensitive=is_sensitive,
            is_identity_masked=is_identity_masked,
            make_public=True,
        )


tracer = GrievanceTracer()
