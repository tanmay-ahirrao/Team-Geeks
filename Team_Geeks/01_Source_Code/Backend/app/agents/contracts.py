"""
app/agents/contracts.py  --  CONTRACT v1.0 (frozen at Day 0; after the freeze only ADDITIVE changes, agreed by the project lead).
Pure interfaces + data types. No database, no network, no model, no imports from the rest of the app.
Every track codes against this file and against fakes.py. The real implementations (Track A platform, Track I model layer)
are plugged in at start-up; nobody else imports them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any, Callable, Dict, List, Optional, Protocol, Sequence, Tuple

CONTRACT_VERSION = "1.0"


class Autonomy(IntEnum):
    L0_SUGGEST = 0        # the result is shown to staff; nothing is done
    L1_ACT_NOTIFY = 1     # the agent acts; staff can see it on the timeline and undo it
    L2_APPROVAL = 2       # queued as an ApprovalRequest; acts only after a human approves
    L3_FREE = 3           # reserved. NOT used in v1. No tool may declare it.


class ModelUnavailable(Exception):
    """The model could not be reached in time, or is not configured. Callers fall back to their no-model path."""


class ModelInvalidOutput(Exception):
    """The model answered, but not with JSON that matches the schema."""


@dataclass(frozen=True)
class CaseView:
    """The ONLY view of a complaint an agent receives. Built by the platform, never by the agent.
    sensitive=True  ->  text is None and facts are reduced to status/dates. An agent must never ask for more."""
    reference_no: str
    status: str
    priority: Optional[str]
    category_id: Optional[str]
    department_id: Optional[str]
    taluka: Optional[str]
    locality: Optional[str]
    language: str                       # "mr" | "hi" | "en"
    sensitive: bool
    created_at: str                     # ISO-8601, UTC
    due_date: Optional[str]
    text: Optional[str]                 # None when sensitive
    facts: Dict[str, Any] = field(default_factory=dict)
    # facts = reference_no, status, dates, assigned officer name: the ONLY values an agent may put into a citizen-facing message


@dataclass(frozen=True)
class AgentEvent:
    id: int
    type: str                           # see the event catalog (PRD appendix B)
    reference_no: Optional[str]
    payload: Dict[str, Any]
    created_at: str
    dedupe_key: str                     # the same key is accepted once; replays are ignored


@dataclass
class ToolResult:
    ok: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None         # short code, never provider text, never complaint text
    approval_id: Optional[int] = None   # set when the call was queued for approval (level L2)


@dataclass
class Budget:
    max_steps: int = 6
    max_model_calls: int = 3
    steps: int = 0
    model_calls: int = 0

    def take_step(self) -> bool:
        if self.steps >= self.max_steps:
            return False
        self.steps += 1
        return True

    def take_model_call(self) -> bool:
        if self.model_calls >= self.max_model_calls:
            return False
        self.model_calls += 1
        return True


class ModelClient(Protocol):
    def complete_json(self, *, system: str, user: Dict[str, Any], schema: Dict[str, Any],
                      max_tokens: int = 400, timeout: float = 8.0) -> Dict[str, Any]:
        """Returns a dict that validates against `schema`. Raises ModelUnavailable or ModelInvalidOutput. Never returns None."""


class EventBus(Protocol):
    def publish(self, type: str, reference_no: Optional[str], payload: Dict[str, Any], dedupe_key: str,
                available_at: Optional[datetime] = None) -> Optional[int]:
        """Returns the new event id, or None if dedupe_key was already used."""

    def claim(self, types: Sequence[str], limit: int = 10, now: Optional[datetime] = None) -> List[AgentEvent]: ...
    def complete(self, event_id: int) -> None: ...
    def fail(self, event_id: int, error: str, retry_in_s: int = 60) -> None: ...


class Tracer(Protocol):
    def span(self, name: str, input: Dict[str, Any], output: Dict[str, Any]) -> None:
        """Contract: input/output contain tool names, ids, scores, rule ids and counts. NEVER complaint text or personal data."""


@dataclass(frozen=True)
class ToolSpec:
    name: str                           # globally unique, snake_case, prefixed by the track: "cm_nudge_assignee"
    description: str                    # one line; shown to the model
    args_schema: Dict[str, Any]         # JSON Schema of the arguments
    level: Autonomy
    read_only: bool
    fn: Callable[["AgentContext", Dict[str, Any]], ToolResult]
    allowed_when_sensitive: bool = False  # default: a tool may NOT run on a sensitive case
    citizen_facing: bool = False        # True if args['text'] will reach a citizen. The platform then fact-checks the text:
                                        # every number (any digits, Latin or Devanagari), date and reference in it must appear in case.facts, and it must contain no
                                        # promise wording (tomorrow, within, guarantee ...), else ok=False 'fact_check_failed'


class ToolRegistry(Protocol):
    def register(self, spec: ToolSpec) -> None: ...
    def get(self, name: str) -> Optional[ToolSpec]: ...
    def names(self) -> List[str]: ...


class AgentContext(Protocol):
    case: Optional[CaseView]
    event: Optional[AgentEvent]
    model: ModelClient
    bus: EventBus
    trace: Tracer
    budget: Budget
    now: datetime
    actor: str                          # always "AI_AGENT:<agent name>" in audit rows
    db: Any                             # SQLAlchemy Session or None; for a track's OWN tables and tools only

    def call_tool(self, name: str, args: Dict[str, Any]) -> ToolResult:
        """The ONLY way an agent acts. The platform checks: tool exists, args valid, budget left, sensitivity,
        autonomy level (L2 -> approval queue), and writes the audit row. A refusal is a ToolResult(ok=False, error=<code>)."""


@dataclass
class AgentOutcome:
    status: str                         # "done" | "retry" | "skipped" | "escalated"
    summary: str                        # one line, no complaint text
    retry_in_s: int = 0


@dataclass(frozen=True)
class AgentDef:
    name: str                           # "case_manager"
    version: str                        # bump when prompts or logic change; recorded on every run
    subscribes: Tuple[str, ...]         # event types
    handler: Callable[[AgentContext, AgentEvent], AgentOutcome]
    tools: Tuple[ToolSpec, ...] = ()
    flag: str = ""                      # settings attribute that must be True, e.g. "AGENT_CASE_MANAGER_ENABLED"
