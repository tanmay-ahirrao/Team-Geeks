"""JSON-Schema subset used to validate model answers, plus a tolerant JSON extractor. Errors name a path and a rule, never a
value (R7). The validator is deliberately a copy of runtime/argcheck.py: tracks do not import each other (M1)."""
from __future__ import annotations

import re
from typing import Any, Dict, List


def _is_type(v: Any, t: str) -> bool:
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "null":
        return v is None
    return True


def schema_errors(schema: Dict[str, Any], value: Any, path: str = "$", _depth: int = 0) -> List[str]:
    errs: List[str] = []
    if not isinstance(schema, dict) or _depth > 12:
        return errs
    if "anyOf" in schema:
        if not any(not schema_errors(s, value, path, _depth + 1) for s in schema["anyOf"]):
            errs.append(f"{path}:anyOf")
        return errs
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_is_type(value, x) for x in types):
            return [f"{path}:type"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}:enum")
    if "const" in schema and value != schema["const"]:
        errs.append(f"{path}:const")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errs.append(f"{path}:minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errs.append(f"{path}:maxLength")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{path}:pattern")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{path}:minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{path}:maximum")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                errs.append(f"{path}.{req}:required")
        if schema.get("additionalProperties") is False:
            for k in value:
                if k not in props:
                    errs.append(f"{path}.{k}:additional")
        for k, sub in props.items():
            if k in value:
                errs.extend(schema_errors(sub, value[k], f"{path}.{k}", _depth + 1))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{path}:minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{path}:maxItems")
        if "items" in schema:
            for i, item in enumerate(value[:200]):
                errs.extend(schema_errors(schema["items"], item, f"{path}[{i}]", _depth + 1))
    return errs


import json


def extract_json(text: str):
    """The first JSON object in a model reply (handles ```json fences and chatter around it). None if there is none."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t).strip()
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", t):
        try:
            obj, _ = dec.raw_decode(t[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None
