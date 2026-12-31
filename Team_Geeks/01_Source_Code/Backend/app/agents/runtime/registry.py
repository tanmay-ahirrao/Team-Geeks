"""ToolRegistry: global tool names, L3 forbidden, plus the set of shared read-only tools any agent may call (R6)."""
from __future__ import annotations

import re
import threading
from typing import Dict, List, Optional, Set

from app.agents.contracts import Autonomy, ToolSpec

_NAME = re.compile(r"[a-z][a-z0-9_]{2,53}")     # <= 54 chars so 'agent:<name>' fits ApprovalRequest.action_type (60)


class RuntimeRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolSpec] = {}
        self._shared: Set[str] = set()
        self._lock = threading.Lock()

    def register(self, spec: ToolSpec) -> None:
        if spec.level == Autonomy.L3_FREE or int(spec.level) > int(Autonomy.L2_APPROVAL):
            raise ValueError("L3 is reserved and forbidden in v1")
        if not _NAME.fullmatch(spec.name or ""):
            raise ValueError("tool names are snake_case, 3 to 54 characters")
        if spec.level == Autonomy.L2_APPROVAL and spec.read_only:
            raise ValueError("a read-only tool cannot be L2")
        with self._lock:
            existing = self._tools.get(spec.name)
            if existing is not None:
                if existing is spec:
                    return                       # registering the same spec again (a reload) is harmless
                raise ValueError("duplicate tool name")
            self._tools[spec.name] = spec

    def register_shared(self, spec: ToolSpec) -> None:
        """A read-only tool every agent may call (not part of the Protocol; the platform uses it for its own read tools)."""
        if not spec.read_only or spec.level != Autonomy.L0_SUGGEST:
            raise ValueError("shared tools must be read-only")
        self.register(spec)
        self._shared.add(spec.name)

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name) if isinstance(name, str) else None

    def names(self) -> List[str]:
        return sorted(self._tools)

    @property
    def shared_names(self) -> Set[str]:
        return set(self._shared)
