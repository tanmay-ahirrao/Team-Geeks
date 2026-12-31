"""Model doubles: scripted, recording, replay. All implement contracts.ModelClient.complete_json."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.agents.contracts import ModelInvalidOutput, ModelUnavailable

from .schema import errors


class ScriptError(BaseException):
    """BaseException on purpose: an agent's `except Exception` fallback must not hide a bad script or a replay miss."""


class ReplayMiss(ScriptError):
    pass


class ScriptExhausted(ScriptError):
    pass


def prompt_hash(system, user, schema) -> str:
    blob = json.dumps([system, user, schema], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class ScriptedModel:
    """Serves answers in order. {"__raise__": "unavailable"|"invalid"} raises instead."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.used = 0

    def complete_json(self, *, system, user, schema, max_tokens=400, timeout=8.0):
        if self.used >= len(self.answers):
            raise ScriptExhausted(f"agent made model call {self.used + 1}; script has {len(self.answers)}")
        answer = self.answers[self.used]
        self.used += 1
        kind = answer.get("__raise__") if isinstance(answer, dict) else None
        if kind == "unavailable":
            raise ModelUnavailable("scripted")
        if kind == "invalid" or errors(answer, schema):
            raise ModelInvalidOutput("scripted answer does not match schema")
        return json.loads(json.dumps(answer))


class UnavailableModel:
    def complete_json(self, **_):
        raise ModelUnavailable("model off")


class RecordingModel:
    """Wraps any ModelClient and appends hash -> answer to JSONL. Record on synthetic data only:
    an answer can echo its input."""

    def __init__(self, inner, path):
        self.inner, self.path = inner, Path(path)

    def complete_json(self, *, system, user, schema, max_tokens=400, timeout=8.0):
        answer = self.inner.complete_json(system=system, user=user, schema=schema,
                                          max_tokens=max_tokens, timeout=timeout)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"key": prompt_hash(system, user, schema), "answer": answer}, ensure_ascii=False) + "\n")
        return answer


class ReplayModel:
    def __init__(self, path):
        self.answers = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                self.answers[row["key"]] = row["answer"]

    def complete_json(self, *, system, user, schema, max_tokens=400, timeout=8.0):
        key = prompt_hash(system, user, schema)
        if key not in self.answers:
            raise ReplayMiss(f"no recorded answer for prompt {key[:12]}; re-record")
        return json.loads(json.dumps(self.answers[key]))
