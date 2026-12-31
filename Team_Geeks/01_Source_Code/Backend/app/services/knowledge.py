"""Civic knowledge assistant: "which department handles X?", "how do I report Y?".

Answers come ONLY from the configured category master and department directory (no model, no
guessing). If nothing matches well it says so and the UI points to filing a complaint / official
information. It never files anything: filing is a separate, explicit citizen action.
"""
import math
import re
from typing import Any, Dict, List

STOP = set("""a an the is are was were be been do does did can could should would will shall may might i me my we our you your it its this that
these those of to in on at for from by with about and or but not no if as so than then there here which who whom whose what when where why how
department departments office officer handles handle handled handling responsible report reporting reported complaint complaints complain
file filing register apply need needed information info details detail required require please tell know want kind type issue problem
problems get give who's whats what's kon kaun""".split())
MIN_SCORE = 1.5
_WORD = re.compile(r"[a-z0-9]+")


_SYN = {"garbage": "waste", "trash": "waste", "rubbish": "waste", "dustbin": "waste", "leak": "leakage", "leaking": "leakage",
        "lamp": "light", "streetlight": "light", "lighting": "light", "drain": "drainage", "sewage": "drainage", "gutter": "drainage",
        "hole": "pothole", "cracked": "damaged", "broken": "damaged", "electricity": "power", "electric": "power", "current": "power"}


def _stem(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    return _SYN.get(w, w)


def tokens(text: str) -> List[str]:
    return [_stem(w) for w in _WORD.findall((text or "").lower()) if w not in STOP and len(w) > 1]


def answer(question_en: str, categories: List[Dict[str, Any]], departments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """categories: {category_id, category, subcategory, responsible_department_id, sla_days, sensitive}
    departments: {department_id, department_name, service_scope}. Returns {'matched': bool, 'items': [...]}."""
    dmap = {d["department_id"]: d for d in departments}
    docs = []
    for c in categories:
        d = dmap.get(c["responsible_department_id"], {})
        docs.append((c, set(tokens(f"{c['category']} {c['subcategory']} {d.get('department_name', '')} {d.get('service_scope', '')}"))))
    n = max(1, len(docs))
    df: Dict[str, int] = {}
    for _, ts in docs:
        for t in ts:
            df[t] = df.get(t, 0) + 1
    q = set(tokens(question_en))
    scored = []
    for c, ts in docs:
        s = sum(math.log(n / df[t]) for t in q & ts)
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    if not scored or scored[0][0] < MIN_SCORE:
        return {"matched": False, "items": []}
    top = scored[0][0]
    items, seen = [], set()
    for s, c in scored:
        did = c["responsible_department_id"]
        if s < 0.8 * top or did in seen or len(items) >= 2:
            continue
        seen.add(did)
        d = dmap.get(did, {})
        items.append({"category": c["category"], "subcategory": c["subcategory"], "department": d.get("department_name") or c.get("responsible_department", ""),
                      "scope": d.get("service_scope", ""), "sla_days": c.get("sla_days"), "sensitive": bool(c.get("sensitive")),
                      "score": round(s, 2)})
    return {"matched": True, "items": items}
