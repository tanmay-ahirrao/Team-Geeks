"""File complaints in Marathi, Hindi and English against a RUNNING server and check the tickets that come out.

    python -m scripts.check_languages                                   # built-in cases, http://localhost:8000
    python -m scripts.check_languages --base http://localhost:8000 --json report.json
    python -m scripts.check_languages --cases my_cases.json             # your own cases (format below)
    python -m scripts.check_languages --only mr                          # one language

Each case goes through the same two calls the app makes: POST /api/intake/chat, then POST /api/intake/confirm.
It prints what the ticket ended up as (category, department route, taluka, locality, verdict) and compares it with
what you expect. Exit code 1 if any case fails, so you can use it in CI too.

Custom cases file: a JSON list of
  {"lang": "mr", "text": "...", "expect_category": "C001", "expect_taluka": "Nanded", "expect_locality": "Vazirabad",
   "expect_held": false}
Only the "expect_*" keys you give are checked. expect_held=true means a human must look at it (sensitive cases).

Uses the dev demo citizen (citizen; password from DEMO_CITIZEN_PASSWORD) in local demo mode, otherwise registers a throwaway citizen.
Complaints are really filed in that database, so use a dev database. Nothing here sends email or calls a model by itself.
"""
import os
import argparse
import json
import sys
import uuid

import requests

CASES = [
    # --- Marathi ---
    {"lang": "mr", "text": "वजिराबादमध्ये रस्त्यावर मोठा खड्डे पडले आहेत", "expect_category": "C001", "expect_locality": "Vazirabad"},
    {"lang": "mr", "text": "वजिराबादमध्ये रस्त्यावर मोठा खड्डा पडला आहे", "expect_category": "C001", "expect_locality": "Vazirabad",
     "note": "singular खड्डा"},
    {"lang": "mr", "text": "देगलूर येथे पाण्याची पाइपलाइन फुटली आहे आणि पाणी वाया जात आहे", "expect_category": "C003", "expect_taluka": "Degloor"},
    {"lang": "mr", "text": "सिडको परिसरात पथदिवे बंद आहेत, रात्री खूप अंधार असतो", "expect_category": "C009", "expect_locality": "CIDCO"},
    # --- Hindi ---
    {"lang": "hi", "text": "नांदेड में वजिराबाद के पास पानी की पाइपलाइन लीक हो रही है", "expect_category": "C003",
     "expect_taluka": "Nanded", "expect_locality": "Vazirabad"},
    {"lang": "hi", "text": "हदगाव तालुका में गणेश नगर में सड़क पर गड्ढा हो गया है", "expect_category": "C001",
     "expect_taluka": "Hadgaon", "expect_locality": "गणेश नगर"},
    {"lang": "hi", "text": "बस स्टैंड के पास स्ट्रीट लाइट बंद है", "expect_category": "C009"},
    # --- English ---
    {"lang": "en", "text": "Large pothole on Station Road in Nanded, two bikes have already fallen", "expect_category": "C001",
     "expect_taluka": "Nanded", "expect_locality": "Station Road"},
    {"lang": "en", "text": "Garbage heap near Ganesh Nagar in Degloor has not been cleared for a week", "expect_category": "C007",
     "expect_taluka": "Degloor", "expect_locality": "Ganesh Nagar"},
    {"lang": "en", "text": "Drain is blocked near Vazirabad and sewage water is on the road", "expect_category": "C008",
     "expect_locality": "Vazirabad"},
    # --- Sensitive: must be held for a person, never auto-handled ---
    {"lang": "en", "text": "Girls are being harassed every evening near the bus stand in Nanded", "expect_category": "C017", "expect_held": True},
    # --- Missing place: the bot should ASK, not guess ---
    {"lang": "en", "text": "There is no water supply for three days", "expect_followup": True},
]

SHORT = {"mr": "Marathi", "hi": "Hindi", "en": "English"}


def post_retry(s: requests.Session, url: str, tries: int = 6, **kw) -> requests.Response:
    """POST; if the server's per-minute AI limit answers 429, wait and try again (default limit is 20 AI calls/min/user)."""
    import time
    for n in range(tries):
        r = s.post(url, **kw)
        if r.status_code != 429:
            return r
        wait = 12 + 4 * n
        print(f"     (rate limited, waiting {wait}s; to avoid this set RATE_LIMIT_AI_PER_MIN=200 in .env and restart)")
        time.sleep(wait)
    return r


def login(base: str, s: requests.Session) -> str:
    r = s.post(f"{base}/auth/login", json={"username": "citizen", "password": os.environ.get("DEMO_CITIZEN_PASSWORD", ""), "language": "en", "portal": "citizen"})
    if r.status_code == 200 and "access_token" in r.json():
        return r.json()["access_token"]
    name = f"lang_{uuid.uuid4().hex[:8]}"
    r = s.post(f"{base}/auth/register", json={"username": name, "password": "Check@12345", "full_name": "Language Check"})
    r.raise_for_status()
    return r.json()["access_token"]


def run_case(base: str, s: requests.Session, case: dict) -> dict:
    out = {"lang": case["lang"], "text": case["text"], "note": case.get("note", "")}
    r = post_retry(s, f"{base}/intake/chat", json={"message": case["text"], "language": case["lang"], "conversation_history": []})
    if r.status_code != 200:
        out.update(error=f"chat HTTP {r.status_code}: {r.text[:200]}")
        return out
    turn = r.json()
    out["action"] = turn.get("action_required")
    out["ai_mode"] = turn.get("ai_mode")
    out["reply"] = (turn.get("assistant_reply") or "").replace("\n", " ")[:160]
    draft = turn.get("draft") or {}
    out["draft"] = {k: draft.get(k) for k in ("category_id", "taluka", "locality", "urgency", "language", "is_ready_for_confirmation")}
    if turn.get("action_required") != "CONFIRMATION":
        return out
    c = post_retry(s, f"{base}/intake/confirm", json={"draft": draft})
    if c.status_code != 200:
        out["error"] = f"confirm HTTP {c.status_code}: {c.text[:200]}"
        return out
    ev = c.json()
    ref = ev.get("reference_no")
    out["ref"] = ref
    out["status"] = ev.get("status")
    out["verdict"] = (ev.get("decision") or {}).get("verdict")
    out["rule"] = (ev.get("decision") or {}).get("rule_id")
    out["category_id"] = (ev.get("category") or {}).get("category_id")
    out["category"] = f"{(ev.get('category') or {}).get('category')} / {(ev.get('category') or {}).get('subcategory')}"
    out["masked"] = (ev.get("decision") or {}).get("identity_masked")
    d = s.get(f"{base}/grievances/{ref}")
    if d.status_code == 200:
        g = d.json().get("grievance", {})
        out["taluka"], out["locality"], out["priority"] = g.get("taluka"), g.get("locality"), g.get("priority")
    return out


def judge(case: dict, res: dict) -> list:
    problems = []
    if res.get("error"):
        return [res["error"]]
    if case.get("expect_followup"):
        if res.get("action") != "FOLLOWUP":
            problems.append(f"expected the bot to ask a follow-up, got {res.get('action')}")
        return problems
    if res.get("action") != "CONFIRMATION":
        return [f"expected a ticket, got {res.get('action')} ({res.get('reply', '')[:80]})"]
    if "expect_category" in case and res.get("category_id") != case["expect_category"]:
        problems.append(f"category {res.get('category_id')} != {case['expect_category']}")
    if "expect_taluka" in case and res.get("taluka") != case["expect_taluka"]:
        problems.append(f"taluka {res.get('taluka')} != {case['expect_taluka']}")
    if "expect_locality" in case and res.get("locality") != case["expect_locality"]:
        problems.append(f"locality {res.get('locality')} != {case['expect_locality']}")
    if case.get("expect_held") is True and res.get("verdict") == "AUTO_HANDLE":
        problems.append("sensitive case was AUTO_HANDLED (must be held for a person)")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8000", help="server root (default http://localhost:8000)")
    ap.add_argument("--cases", help="JSON file with your own cases")
    ap.add_argument("--only", choices=["mr", "hi", "en"], help="run one language only")
    ap.add_argument("--json", help="write the full results to this file")
    a = ap.parse_args()
    base = a.base.rstrip("/") + "/api"

    cases = json.load(open(a.cases, encoding="utf-8")) if a.cases else CASES
    if a.only:
        cases = [c for c in cases if c["lang"] == a.only]

    s = requests.Session()
    s.timeout = 60
    try:
        s.headers["Authorization"] = "Bearer " + login(base, s)
    except requests.RequestException as e:
        print(f"Cannot reach {base} ({e}). Is the server running?  See RUN_LOCAL.md")
        return 2

    results, failed = [], 0
    for i, case in enumerate(cases, 1):
        res = run_case(base, s, case)
        problems = judge(case, res)
        res["problems"] = problems
        results.append(res)
        failed += bool(problems)
        mark = "PASS" if not problems else "FAIL"
        print(f"\n[{i:02d}] {mark}  {SHORT[case['lang']]:8} {case['text']}" + (f"   ({case['note']})" if case.get("note") else ""))
        if res.get("ref"):
            print(f"     ticket {res['ref']}  {res.get('category_id')} {res.get('category')}")
            print(f"     place  {res.get('taluka')} / {res.get('locality')}   priority {res.get('priority')}   "
                  f"verdict {res.get('verdict')} ({res.get('rule')})   ai_mode {res.get('ai_mode')}")
        else:
            print(f"     no ticket: {res.get('action')}  -> {res.get('reply')}")
        for p in problems:
            print(f"     !! {p}")

    print(f"\n{len(results) - failed}/{len(results)} passed")
    modes = {r.get("ai_mode") for r in results if r.get("ai_mode")}
    if modes == {"fallback"}:
        print("NOTE: every turn ran in offline 'fallback' mode (no SARVAM_API_KEY). That tests the built-in keyword rules, "
              "not the real model. Set the key (see RUN_LOCAL.md) and run again to test the model.")
    if a.json:
        json.dump(results, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"Full results written to {a.json}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
