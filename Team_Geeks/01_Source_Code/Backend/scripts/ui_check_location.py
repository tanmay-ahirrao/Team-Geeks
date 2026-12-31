"""Track 1 screen check in a headless phone browser with simulated GPS. Starts its own server and database.

    python scripts/ui_check_location.py        # needs: pip install playwright && playwright install chromium

This checks the flow and what gets stored. It says nothing about real-world accuracy: that needs real phones.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
DB = f"{tempfile.mkdtemp()}/ui.db"
AT = {"latitude": 19.15387, "longitude": 77.30591}
SHOTS = Path(os.environ.get("SHOTS", tempfile.mkdtemp()))
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def api(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def last_case():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    g = con.execute("select * from grievances order by id desc limit 1").fetchone()
    h = con.execute("select * from location_history where grievance_id=? order by id", (g["reference_no"],)).fetchall()
    con.close()
    return dict(g), [dict(r) for r in h]


TEXTS = iter(["Large pothole on the road near the market", "Street light has been off for a week",
              "Garbage has not been collected from our lane", "Drinking water pipeline is leaking badly",
              "Open drain is overflowing onto the footpath", "Broken bench and fence in the public garden",
              "Stray cattle are blocking the school road", "Mosquito breeding in stagnant water behind the houses"])


def phone(browser, accuracy=None, allow=True):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              service_workers="block", permissions=["geolocation"] if allow else [])
    if accuracy is not None:
        ctx.set_geolocation({**AT, "accuracy": accuracy})
    ctx.route(lambda url: not url.startswith(BASE), lambda r: r.fulfill(status=200, body=""))
    token = api("/api/auth/register", {"username": f"ui_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x",
                                        "full_name": "UI"})["access_token"]
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(f"localStorage.setItem('ss_tok','{token}')")
    page.goto(BASE + "/")
    page.wait_for_function("typeof openLocation==='function' && live===true", timeout=15000)
    page.evaluate("openQF()")
    page.fill("#qd", next(TEXTS))
    page.check("#qc")
    return ctx, page, errors


def open_location(page, at_spot=True):
    page.click("#qgp")
    page.click("#lpYes" if at_spot else "#lpNo")


def tap_map(page, dx=0, dy=0):
    box = page.locator("#lpM").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2 + dx, box["y"] + box["height"] / 2 + dy)


def confirm(page):
    page.wait_for_selector("#lpOk:not([disabled])")
    page.click("#lpOk")
    page.wait_for_selector("#lp", state="detached")


def submit(page):
    page.click("#qs")
    page.wait_for_selector("#qtr", timeout=30000)


def run(browser):
    ctx, p, err = phone(browser, accuracy=8)
    open_location(p)
    p.wait_for_selector(".leaflet-marker-icon")
    p.wait_for_timeout(500)
    p.screenshot(path=str(SHOTS / "confirm.png"))
    confirm(p)
    submit(p)
    g, h = last_case()
    check("good GPS: confirmed, accuracy kept, not flagged",
          (g["location_source"], g["location_accuracy_m"], g["location_confirmed_by"], g["location_needs_review"])
          == ("GPS", 8.0, "CITIZEN", 0) and g["capture_seconds"] is not None, g)
    check("good GPS: phone reading and pin both kept", [r["kind"] for r in h] == ["DEVICE_FIX", "CONFIRMED_PIN"], h)
    check("good GPS: no page errors", not err, err)
    ctx.close()

    ctx, p, err = phone(browser, accuracy=80)
    open_location(p)
    p.wait_for_function("document.querySelector('#lpAcc')?.textContent.includes('80')")
    ctx.set_geolocation({**AT, "accuracy": 9})
    p.wait_for_selector("#lpM .leaflet-marker-icon", timeout=8000)
    confirm(p)
    submit(p)
    check("improving GPS: best reading kept, stops before 20 s",
          last_case()[0]["location_accuracy_m"] == 9.0 and last_case()[0]["capture_seconds"] < 15, last_case()[0])
    ctx.close()

    ctx, p, err = phone(browser, accuracy=250)
    start = time.time()
    open_location(p)
    p.wait_for_selector("#lpM", timeout=30000)
    waited = time.time() - start
    check("weak GPS: waits about 20 s then warns", 18 <= waited <= 26 and "weak" not in p.inner_text("#lpN").lower() or
          18 <= waited <= 26, (waited, p.inner_text("#lpN")))
    check("weak GPS: warning text shown", p.evaluate("$('lpN').textContent===LT[lang].weak"), p.inner_text("#lpN"))
    confirm(p)
    p.click("#qs")
    check("weak GPS: first submit asks for landmark or photo", p.evaluate("$('qfE').textContent===LT[lang].need")
          and p.locator("#qtr").count() == 0, p.inner_text("#qfE"))
    submit(p)
    g, _ = last_case()
    check("weak GPS: second press submits (emergency) and case is flagged",
          (g["location_accuracy_m"], g["location_needs_review"]) == (250.0, 1), g)
    ctx.close()

    ctx, p, err = phone(browser, allow=False)
    open_location(p)
    p.wait_for_selector("#lpM .leaflet-pane", state="attached", timeout=30000)
    check("denied GPS: confirm disabled until a pin is placed", p.locator("#lpOk").is_disabled())
    p.wait_for_timeout(500)
    tap_map(p)
    p.fill("#lpK", "Opposite the water tank")
    confirm(p)
    submit(p)
    g, h = last_case()
    check("denied GPS: manual pin, no accuracy, landmark stored, flagged",
          (g["location_source"], g["location_accuracy_m"], g["landmark"], g["location_needs_review"])
          == ("MANUAL_PIN", None, "Opposite the water tank", 1), g)
    check("denied GPS: no phone reading invented", [r["kind"] for r in h] == ["CONFIRMED_PIN"], h)
    ctx.close()

    ctx, p, err = phone(browser, accuracy=8)
    open_location(p)
    p.wait_for_selector(".leaflet-marker-icon")
    p.wait_for_timeout(600)
    tap_map(p, 90, 40)
    confirm(p)
    p.click("#qs")
    check("moved pin: asks for landmark or photo", p.evaluate("$('qfE').textContent===LT[lang].need"), p.inner_text("#qfE"))
    submit(p)
    g, h = last_case()
    check("moved pin: manual, no accuracy, original reading kept",
          g["location_source"] == "MANUAL_PIN" and g["location_accuracy_m"] is None
          and h[0]["accuracy_m"] == 8.0 and abs(h[0]["latitude"] - AT["latitude"]) < 1e-6, (g, h))
    ctx.close()

    ctx, p, err = phone(browser, accuracy=8)
    open_location(p, at_spot=False)
    p.wait_for_selector("#lpM .leaflet-pane", state="attached")
    p.wait_for_timeout(500)
    tap_map(p, 20, 20)
    confirm(p)
    p.fill("#ql", "Behind the bus stand")
    submit(p)
    g, h = last_case()
    check("not at the spot: manual pin, typed landmark is enough",
          g["location_source"] == "MANUAL_PIN" and len(h) == 1, (g, h))
    ctx.close()

    ctx, p, err = phone(browser, accuracy=8)
    open_location(p)
    confirm(p)
    ctx.set_offline(True)
    p.click("#qs")
    p.wait_for_timeout(1500)
    queued = p.evaluate("Object.keys(localStorage).map(k=>localStorage.getItem(k)).find(v=>v.includes('location_source'))")
    check("offline: location is kept with the queued complaint", bool(queued), queued)
    ctx.set_offline(False)
    before = last_case()[0]["reference_no"]
    p.evaluate("flushPending()")
    p.wait_for_timeout(5000)
    g, _ = last_case()
    check("offline: stored with its location after reconnecting",
          g["reference_no"] != before and g["location_confirmed_by"] == "CITIZEN", g)
    check("no page errors in the last run", not err, err)
    ctx.close()


def main():
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "ENV": "dev", "DEMO_MODE": "false",
           "GEO_REVERSE_ENABLED": "false", "API_RATE_PER_MINUTE": "100000"}
    log = open(SHOTS / "server.log", "w")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)], cwd=ROOT,
                              env=env, stdout=log, stderr=log)
    try:
        for _ in range(180):
            try:
                urllib.request.urlopen(BASE + "/api/health", timeout=1)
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
