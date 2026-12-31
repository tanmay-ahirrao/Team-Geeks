"""Browser checks for the consent box, star rating, staff Quality tab, access reason prompt and category correction.
    python scripts/ui_check_quality.py http://127.0.0.1:8765      (server must be running)
"""
import os
import json, sys, uuid, pathlib, requests
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765").rstrip("/")
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"; (OUT / "screenshots").mkdir(parents=True, exist_ok=True)
R = {}
IGN = ("fonts.googleapis", "fonts.gstatic", "ERR_NAME_NOT_RESOLVED", "cdn.jsdelivr", "unpkg", "openstreetmap", "tile")


def api(method, path, tok=None, **kw):
    h = {"Authorization": f"Bearer {tok}"} if tok else {}
    return requests.request(method, BASE + "/api" + path, headers=h, **kw)


def login(u, p):
    return api("POST", "/auth/login", json={"username": u, "password": p, "portal": "admin" if u == "admin" else "citizen" if u == "citizen" else "junior"}).json()["access_token"]


ADMIN = login("admin", os.environ.get("DEMO_ADMIN_PASSWORD", ""))
reg = api("POST", "/auth/register", json={"username": f"q_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "Q"}).json()
CIT = reg["access_token"]


def file_case(tok, text, loc="Station Road"):
    r = api("POST", "/grievances/submit", tok, data={"description": text, "taluka": "Nanded", "locality": loc, "language": "English",
                                                      "idempotency_key": uuid.uuid4().hex, "consent": "true"})
    r.raise_for_status(); return r.json()["reference_no"]


REF = file_case(CIT, "Streetlight broken pole lamp bulb dark near Vazirabad main road")
SENS_REF = file_case(api("POST", "/auth/register", json={"username": f"q_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "S"}).json()["access_token"],
                     "Boys tease the girls near the bus stand every evening and pass obscene comments", "Bus Stand")
api("PATCH", f"/grievances/{REF}/status", ADMIN, json={"status": "RESOLVED", "note": "done"}).raise_for_status()

with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ---------------------------------------------------------------- citizen: consent + rating
    ctx = b.new_context(viewport={"width": 390, "height": 844}); errs = []
    ctx.add_init_script(f"localStorage.setItem('ss_lang','en');localStorage.setItem('ss_tok','{CIT}')")
    p = ctx.new_page()
    p.on("console", lambda m: errs.append(m.text) if m.type == "error" and not any(i in m.text for i in IGN) else None)
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(BASE + "/"); p.wait_for_selector("#stCard .chip"); p.wait_for_timeout(800)
    p.click("#bQF"); p.wait_for_selector("#qf.on"); p.wait_for_timeout(300)
    p.fill("#qd", "Garbage has not been collected on Station Road for a week"); p.fill("#ql", "Station Road")
    before = len(api("GET", "/my/grievances?limit=100", CIT).json()["items"])
    p.click("#qs"); p.wait_for_timeout(600)
    no_consent_msg = p.inner_text("#qfE")
    filed_without = len(api("GET", "/my/grievances?limit=100", CIT).json()["items"]) - before
    p.check("#qc"); p.click("#qs"); p.wait_for_timeout(2500)
    filed_with = len(api("GET", "/my/grievances?limit=100", CIT).json()["items"]) - before
    consents = len(api("GET", "/my/data-export", CIT).json()["consents"])
    p.screenshot(path=str(OUT / "screenshots/quality-citizen-consent.png"))
    p.reload(); p.wait_for_selector("#stCard .chip"); p.wait_for_timeout(700)
    p.click("#nav button:nth-of-type(2)"); p.wait_for_timeout(900)
    p.evaluate("document.querySelector('#lst > *')") 
    # open the resolved case (first card in list is the newest; select the resolved one by ref text)
    items = p.query_selector_all("#lst > *")
    for it in items:
        if REF in it.inner_text(): it.click(); break
    p.wait_for_timeout(800)
    stars = p.query_selector_all("#disp [data-r]")
    labels = [s.get_attribute("aria-label") for s in stars]
    p.screenshot(path=str(OUT / "screenshots/quality-citizen-rating.png"))
    if len(stars) == 5:
        p.click("#disp [data-r='4']"); p.wait_for_timeout(1500)
    thanks = "saved" in p.inner_text("#disp").lower()
    rating_api = api("GET", f"/grievances/{REF}", CIT).json().get("my_rating")
    R["citizen"] = {"consent_blocks_filing_when_unticked": bool(no_consent_msg) and filed_without == 0,
                    "consent_message": no_consent_msg, "filed_when_ticked": filed_with == 1, "consent_rows_saved": consents >= 2,
                    "five_star_buttons": len(stars) == 5, "star_labels": labels, "rating_saved_via_ui": thanks and rating_api == {"stars": 4},
                    "console_errors": errs[:5]}
    ctx.close()
    # ---------------------------------------------------------------- staff: quality tab, reason prompt, correction
    ctx = b.new_context(viewport={"width": 1280, "height": 800}); errs2 = []
    p = ctx.new_page()
    p.on("pageerror", lambda e: errs2.append(str(e)))
    prompts = []
    def on_dialog(d):
        prompts.append(d.message); d.accept("Reviewing the complaint file") if d.type == "prompt" else d.accept()
    p.on("dialog", on_dialog)
    p.goto(BASE + "/admin"); p.wait_for_selector("#inUser")
    p.fill("#inUser", "admin"); p.fill("#inPass", os.environ.get("DEMO_ADMIN_PASSWORD", "")); p.click("#signBtn"); p.wait_for_selector("#mainTabs .nav-link", timeout=15000)
    p.click("#tab-quality"); p.wait_for_selector("text=Where officers disagree with the AI", timeout=10000); p.wait_for_timeout(500)
    p.screenshot(path=str(OUT / "screenshots/quality-staff-tab.png"))
    tab_text = p.inner_text("#mainPane")
    # confidential case with the reason enforced by the server
    p.click("#tab-queue"); p.wait_for_selector("#qSearch"); p.fill("#qSearch", SENS_REF); p.wait_for_timeout(1200)
    p.click(f".queue-item:has-text('{SENS_REF}')"); p.wait_for_selector("#detailPanel >> text=Wrong Category", timeout=10000); p.wait_for_timeout(500)
    log = api("GET", f"/admin/sensitive-access?ref={SENS_REF}", ADMIN).json()
    p.screenshot(path=str(OUT / "screenshots/quality-staff-case.png"))
    # category correction through the UI on the ordinary case
    p.fill("#qSearch", REF); p.wait_for_timeout(1200); p.click(f".queue-item:has-text('{REF}')"); p.wait_for_selector("#detailPanel >> text=Wrong Category")
    p.click("#detailPanel >> text=Wrong Category"); p.wait_for_selector("#ccSel")
    cur = api("GET", f"/grievances/{REF}", ADMIN).json()["category"]["category_id"]
    opts = p.eval_on_selector_all("#ccSel option", "els => els.map(e => e.value)")
    pick = next(o for o in opts if o != cur)
    p.select_option("#ccSel", pick); p.fill("#ccWhy", "ui test"); p.click("#ccGo"); p.wait_for_timeout(1500)
    ov = api("GET", "/analytics/overrides?days=30", ADMIN).json()
    after = api("GET", f"/grievances/{REF}", ADMIN).json()["category"]["category_id"]
    R["staff"] = {"quality_tab_renders": all(k in tab_text for k in ("Where officers disagree", "Citizen satisfaction", "access log")),
                  "reason_prompt_shown_for_confidential_case": any("confidential" in m.lower() for m in prompts),
                  "reason_logged": bool(log) and log[0]["reason"] == "Reviewing the complaint file" and log[0]["staff"] == "admin",
                  "category_correction_recorded_case_unchanged": ov["corrections"] >= 1 and after == cur,
                  "console_errors": errs2[:5]}
    b.close()
(OUT / "ui_check_quality_results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps(R, indent=1, ensure_ascii=False))
