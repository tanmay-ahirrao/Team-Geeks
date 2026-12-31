"""Browser check of the email-code screens. Needs a server started with:
   EMAIL_BACKEND=console STAFF_EMAIL_2FA=required ADMIN_EMAIL=boss@example.org  (stdout/stderr redirected to $OTP_LOG)
   python scripts/ui_check_otp.py http://127.0.0.1:8781
The console backend prints the code to the server log; this script reads it from there, like a developer would."""
import json, os, pathlib, re, sys, time, uuid, requests
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8781").rstrip("/")
LOG = os.environ.get("OTP_LOG", "/tmp/otp_server.log")
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"; (OUT / "screenshots").mkdir(parents=True, exist_ok=True)
R = {}


def code_from_log(to, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        hits = re.findall(r"To=" + re.escape(to) + r" Code=(\d{6})", open(LOG, encoding="utf-8", errors="ignore").read())
        if hits:
            return hits[-1]
        time.sleep(0.3)
    raise RuntimeError("no code in log for " + to)


with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ------------------------------------------------------------ staff: password, then emailed code
    ctx = b.new_context(viewport={"width": 1280, "height": 800}); errs = []
    p = ctx.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(BASE + "/admin"); p.wait_for_selector("#inUser")
    p.fill("#inUser", "admin"); p.fill("#inPass", os.environ.get("DEMO_ADMIN_PASSWORD", "")); p.click("#signBtn")
    p.wait_for_selector("#mfaBox:not(.d-none)", timeout=8000)
    help_text = p.inner_text("#mfaHelp"); fields_hidden = not p.is_visible("#inPass")
    p.screenshot(path=str(OUT / "screenshots/otp-staff-code-step.png"))
    good = code_from_log("boss@example.org"); wrong = "000000" if good != "000000" else "111111"
    p.fill("#inCode", wrong); p.click("text=Verify and sign in"); p.wait_for_selector("#authErr:not(.d-none)")
    wrong_msg = p.inner_text("#authErr"); still_locked_out = not p.is_visible("#mainTabs")
    p.fill("#inCode", good); p.keyboard.press("Enter"); p.wait_for_selector("#mainTabs .nav-link", timeout=10000)
    R["staff"] = {"code_step_shown_with_masked_email": "b***@example.org" in help_text, "password_fields_hidden": fields_hidden,
                  "wrong_code_message": wrong_msg, "no_access_after_wrong_code": still_locked_out,
                  "right_code_signs_in": p.is_visible("#mainTabs"), "console_errors": errs[:5]}
    ctx.close()
    # ------------------------------------------------------------ citizen: verify an email in Marathi
    r = requests.post(BASE + "/api/auth/register", json={"username": f"em_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "E"}).json()
    ctx = b.new_context(viewport={"width": 390, "height": 844}); errs = []
    ctx.add_init_script(f"localStorage.setItem('ss_lang','mr');localStorage.setItem('ss_tok','{r['access_token']}')")
    p = ctx.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(BASE + "/"); p.wait_for_selector("#stCard .chip"); p.click("#nav button:nth-of-type(4)"); p.wait_for_selector("#emB"); p.wait_for_timeout(500)
    row_before = p.inner_text("#emRow"); p.click("#emB"); p.fill("#emIn", "not-an-email"); p.click("#emGo"); p.wait_for_selector("#emE:not(:empty)")
    bad_msg = p.inner_text("#emE")
    mail = f"citizen{uuid.uuid4().hex[:6]}@example.com"
    p.fill("#emIn", mail); p.click("#emGo"); p.wait_for_selector("#emCd")
    p.screenshot(path=str(OUT / "screenshots/otp-citizen-code-step.png"))
    good = code_from_log(mail); wrong = "000000" if good != "000000" else "111111"
    p.fill("#emCd", wrong); p.click("#emGo"); p.wait_for_function("document.getElementById('emE') && document.getElementById('emE').textContent.length > 0")
    wrong_msg = p.inner_text("#emE")
    p.fill("#emCd", good); p.click("#emGo"); p.wait_for_function("document.getElementById('emRow').innerText.includes('***')", timeout=8000)
    after = p.inner_text("#emRow") + " " + p.inner_text("#emBox")
    srv = requests.get(BASE + "/api/me/email", headers={"Authorization": "Bearer " + r["access_token"]}).json()
    p.screenshot(path=str(OUT / "screenshots/otp-citizen-verified.png"))
    R["citizen"] = {"label_is_marathi": "ईमेल" in row_before, "bad_email_message_marathi": any("\u0900" <= c <= "\u097f" for c in bad_msg),
                    "wrong_code_message_marathi": any("\u0900" <= c <= "\u097f" for c in wrong_msg),
                    "verified_row_shows_masked_email_and_tick": "पडताळले" in after, "server_says_verified": srv["verified"] is True,
                    "console_errors": errs[:5]}
    b.close()
(OUT / "ui_check_otp_results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps(R, indent=1, ensure_ascii=False))
