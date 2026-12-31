"""Officer location map check in a headless browser. Starts its own server and database.

    python scripts/ui_check_officer_map.py        # needs: pip install playwright requests && playwright install chromium

Checks the flow on the staff page: pin, accuracy, source, review flag, directions, on-site correction with a note
and history, and a protected case. It says nothing about real-world accuracy.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
DB = f"{tempfile.mkdtemp()}/om.db"
SHOTS = Path(os.environ.get("SHOTS", tempfile.mkdtemp()))
LAT, LON = 19.15387, 77.30591
ADMIN_PW = "Admin-Test-Pass-1"
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def post(path, token=None, **kw):
    r = requests.post(BASE + "/api" + path, headers={"Authorization": f"Bearer {token}"} if token else {}, **kw)
    assert r.status_code == 200, (path, r.status_code, r.text[:300])
    return r.json()


def citizen_case(text, **data):
    token = post("/auth/register", json={"username": f"om_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "O"})["access_token"]
    form = {"description": text, "taluka": "Nanded", "locality": f"L{uuid.uuid4().hex[:5]}", **{k: str(v) for k, v in data.items()}}
    return post("/grievances/submit", token, data=form)["reference_no"]


def row(ref):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    g = dict(con.execute("select * from grievances where reference_no=?", (ref,)).fetchone())
    h = [dict(r) for r in con.execute("select * from location_history where grievance_id=? order by id", (ref,))]
    con.close()
    return g, h


def staff_page(browser, token):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
    ctx.route(lambda url: not url.startswith(BASE), lambda r: r.fulfill(status=200, body=""))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(f"sessionStorage.setItem('gr_staff_token_junior','{token}')")
    page.goto(BASE + "/junior")
    page.wait_for_function("ME && document.querySelector('#detailPanel')", timeout=20000)
    return ctx, page, errors


def run(browser):
    admin = post("/auth/login", json={"username": "admin", "password": ADMIN_PW, "portal": "admin"})["access_token"]
    senior_id = post("/admin/users", admin, json={"username": "ui_senior_" + str(int(time.time())), "password": "Senior#Pass-12", "role": "SENIOR"})["id"]
    ref = citizen_case("Large pothole on the road near the market", category_id="C001", latitude=LAT, longitude=LON,
                       accuracy=45, location_source="GPS", location_confirmed="true", landmark="Next to the water tank",
                       asset_number="PL-77", device_latitude=LAT, device_longitude=LON, device_accuracy=45)
    g, _ = row(ref)
    officer = f"off_{uuid.uuid4().hex[:6]}"
    post("/admin/users", admin, json={"username": officer, "password": "Officer#Pass-12", "role": "JUNIOR", "reports_to": senior_id,
                                      "department_id": g["department_id"], "full_name": "Field Officer"})
    token = post("/auth/login", json={"username": officer, "password": "Officer#Pass-12", "portal": "junior"})["access_token"]

    ctx, p, err = staff_page(browser, token)
    p.evaluate(f"loadDetail('{ref}')")
    p.wait_for_selector("#locCard .leaflet-marker-icon", timeout=15000)
    p.wait_for_timeout(500)
    text = p.inner_text("#locCard")
    check("shows needs-review with the reason", "Location needs review" in text and "45 m is worse than 30 m" in text, text[:300])
    check("shows source, accuracy and landmark", "GPS reading" in text and "±45 m" in text and "Next to the water tank" in text, text[:400])
    check("asset number is marked unverified", "PL-77" in text and "not verified" in text, text)
    href = p.get_attribute("#locCard a:has-text('Directions')", "href")
    check("directions link goes to the pin", f"destination={LAT:.6f},{LON:.6f}" in (href or ""), href)
    p.screenshot(path=str(SHOTS / "officer_map.png"))

    p.click("#locMove")
    p.click("#locSave")
    check("a note is required before saving", g["latitude"] == row(ref)[0]["latitude"] and len(row(ref)[1]) == 2 and "Checked by" not in p.inner_text("#locCard"))
    box = p.locator("#locMap").bounding_box()
    p.mouse.click(box["x"] + box["width"] / 2 + 60, box["y"] + box["height"] / 2 - 30)
    p.fill("#locNote", "Pothole is at the school gate, not the tank")
    p.click("#locSave")
    p.wait_for_function("document.querySelector('#locCard').innerText.includes('Checked by')", timeout=10000)
    g2, h2 = row(ref)
    check("correction saved, original kept", g2["original_latitude"] == g["latitude"] and g2["latitude"] != g["latitude"]
          and g2["original_accuracy_m"] == 45 and g2["location_source"] == "OFFICER_PIN", g2)
    check("history has the original rows and the correction",
          [r["kind"] for r in h2] == ["DEVICE_FIX", "CONFIRMED_PIN", "OFFICER_CORRECTION"] and h2[2]["note"].startswith("Pothole"), h2)
    text = p.inner_text("#locCard")
    check("panel now shows the officer pin and the original", "Pin placed by an officer" in text and "original pin" in text, text[:500])
    check("review flag cleared after the correction", "Location needs review" not in text)
    p.screenshot(path=str(SHOTS / "officer_map_corrected.png"))

    p.click("#locOk")
    p.fill("#locNote", "Went back and checked again")
    p.click("#locSave")
    p.wait_for_function("document.querySelector('#locCard').textContent.includes('History (4)')", timeout=10000)
    check("confirm as is adds history and keeps the pin", row(ref)[0]["latitude"] == g2["latitude"] and len(row(ref)[1]) == 4)
    check("no page errors (officer)", not err, err)
    ctx.close()

    sref = citizen_case("A man is harassing and threatening my daughter every night", latitude=LAT, longitude=LON,
                        accuracy=6, location_source="GPS", location_confirmed="true", landmark="Blue house by the temple")
    officer2 = f"off_{uuid.uuid4().hex[:6]}"
    post("/admin/users", admin, json={"username": officer2, "password": "Officer#Pass-12", "role": "JUNIOR", "reports_to": senior_id,
                                      "department_id": row(sref)[0]["department_id"], "full_name": "Second Officer"})
    ctx, p, err = staff_page(browser, post("/auth/login", json={"username": officer2, "password": "Officer#Pass-12", "portal": "junior"})["access_token"])
    p.evaluate(f"loadDetail('{sref}')")
    p.wait_for_selector("#locCard", timeout=15000)
    p.wait_for_timeout(500)
    text = p.inner_text("#locCard")
    check("protected case: banner, approximate position only",
          "Protected case" in text and f"{LAT:.5f}" not in text and "Blue house" not in text, text[:400])
    check("protected case: directions go to the approximate area", f"destination={LAT:.6f}" not in (p.get_attribute("#locCard a:has-text('Directions')", "href") or ""))
    check("no page errors (protected)", not err, err)
    ctx.close()


def main():
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "ENV": "dev", "DEMO_MODE": "false", "ADMIN_PASSWORD": ADMIN_PW,
           "GEO_REVERSE_ENABLED": "false", "API_RATE_PER_MINUTE": "100000", "STAFF_EMAIL_2FA": "off"}
    log = open(SHOTS / "server.log", "w")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)], cwd=ROOT, env=env, stdout=log, stderr=log)
    try:
        for _ in range(180):
            try:
                requests.get(BASE + "/api/health", timeout=1)
                break
            except Exception:
                time.sleep(1)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            run(browser)
            browser.close()
    finally:
        server.terminate()
    print(f"\n{len(failures)} failed. Screenshots and server log: {SHOTS}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
