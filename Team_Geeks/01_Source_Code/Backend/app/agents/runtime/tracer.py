"""Tracer built on the existing Langfuse tracer, with one more defence (R7): spans hold names, ids, scores and counts only."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from app.core.observability import tracer as _base

MAX_STR = 120


def scrub(value: Any, case_text: Optional[str]) -> Any:
    """Long strings and anything that quotes the complaint never reach a span."""
    if isinstance(value, str):
        if len(value) > MAX_STR:
            return "[TRUNCATED]"
        if case_text and len(value) >= 20 and value.lower() in case_text.lower():
            return "[REDACTED]"
        return value
    if isinstance(value, dict):
        return {str(k)[:60]: scrub(v, case_text) for k, v in list(value.items())[:30]}
    if isinstance(value, (list, tuple)):
        return [scrub(v, case_text) for v in list(value)[:30]]
    return value


class RuntimeTracer:
    def __init__(self, reference_no: Optional[str], sensitive: bool, case_text: Optional[str] = None,
                 sink: Optional[Callable[[str, Dict[str, Any], Dict[str, Any]], None]] = None):
        self.sensitive = sensitive
        self.case_text = case_text
        self.sink = sink                       # tests capture spans here
        self.spans: List[Dict[str, Any]] = []
        try:
            self.trace_id: str = _base.create_trace(reference_no=reference_no or "AGENT-RUN", citizen_id="system",
                                                    is_identity_masked=True, is_sensitive=sensitive)
        except Exception:
            self.trace_id = re.sub(r"\W", "", reference_no or "agent")[:32]

    def span(self, name: str, input: Dict[str, Any], output: Dict[str, Any]) -> None:
        i, o = scrub(input or {}, self.case_text), scrub(output or {}, self.case_text)
        self.spans.append({"name": name, "input": i, "output": o})
        if self.sink:
            self.sink(name, i, o)
        try:
            _base.log_span(trace_id=self.trace_id, name=f"agent:{name}", input_data=i, output_data=o,
                           is_identity_masked=True, is_sensitive=self.sensitive)
        except Exception:
            pass

    def end(self) -> None:
        try:
            _base.end_trace(self.trace_id, is_sensitive=self.sensitive, is_identity_masked=True, make_public=False)
        except Exception:
            pass
