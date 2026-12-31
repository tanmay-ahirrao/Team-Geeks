"""R2: the public map card. Static checks always run; the browser checks need Playwright and are skipped without it.
The API responses here are mocks of the frozen contract."""
import json
import mimetypes
import os
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
APP = STATIC / "app"
JS = (APP / "js" / "public_map.js").read_text(encoding="utf-8")

MOCK = {"months": 3, "min_cell": 5,
        "cells": [{"lat": 19.155, "lon": 77.315, "count": 12, "open": 4}],
        "rows": [{"category_id": "C001", "category": "<img src=x>Water", "taluka": "Nanded", "count": 9, "open": 3}]}


def test_wired_into_page_and_service_worker():
    html = (APP / "index.html").read_text(encoding="utf-8")
    sw = (APP / "sw.js").read_text(encoding="utf-8")
    assert 'js/public_map.js?v=' in html and 'css/public_map.css?v=' in html and 'id="pmap" hidden' in html
    assert "'/static/vendor/leaflet-heat/leaflet-heat-global.js'" in sw
    assert (STATIC / "vendor/leaflet-heat/leaflet-heat-global.js").is_file() and (STATIC / "vendor/leaflet-heat/LICENSE").is_file()
    assert "url.origin !== self.location.origin) return;" in sw
    assert sw.count("'public_map'") == 2 and "shell-v12" in sw


def test_no_html_sinks_or_cdn():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|eval\(", JS)
    assert "cdn" not in JS.lower() and "unpkg" not in JS


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None, args=["--no-sandbox"])
        except Exception as e:
            pytest.skip(f"no browser: {e}")
        yield b
        b.close()


def open_reports(browser, answer):
    """answer() returns (status, content_type, body) for /api/public/map."""
    page = browser.new_page(viewport={"width": 360, "height": 800}, service_workers="block")
    page.errors, page.calls = [], []
    page.on("pageerror", lambda e: page.errors.append(str(e)))

    def serve(route):
        url = route.request.url
        if not url.startswith("http://app.test/"):
            return route.abort()                                  # map tiles
        path = url.split("app.test", 1)[1].split("?")[0]
        if path == "/api/public/map":
            page.calls.append(url)
            status, kind, body = answer()
            return route.fulfill(status=status, content_type=kind, body=body)
        if path.startswith("/api/"):
            return route.fulfill(status=200, content_type="application/json", body="{}")
        f = APP / "index.html" if path == "/" else STATIC / path.removeprefix("/static/")
        if not f.is_file():
            return route.fulfill(status=404)
        kind = "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        return route.fulfill(status=200, content_type=kind, body=f.read_bytes())

    page.route("**/*", serve)
    page.goto("http://app.test/")
    page.wait_for_function("typeof go === 'function' && backend === true")
    page.evaluate("hideWelcome(); setL('en'); go(2)")
    page.wait_for_timeout(700)
    return page


def ok():
    return 200, "application/json", json.dumps(MOCK)


def test_card_shows_in_three_languages_and_changes_period(browser):
    page = open_reports(browser, ok)
    assert page.is_visible("#pmap") and page.is_visible(".pmapTb") and page.locator("path.pmapC").count() == 1
    assert page.locator("#pmap tbody th").inner_text() == "<img src=x>Water"          # shown as text, not markup
    assert page.locator("#pmap img[src=x]").count() == 0
    for lang, title in (("mr", "सार्वजनिक तक्रार नकाशा"), ("hi", "सार्वजनिक शिकायत नक्शा"), ("en", "Public complaint map")):
        page.evaluate(f"setL('{lang}')")
        page.wait_for_function("t => document.getElementById('pmapT').textContent === t", arg=title)
    button = page.get_by_role("button", name="1 month")
    button.focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(400)
    assert page.calls[-1].endswith("months=1") and button.get_attribute("aria-pressed") == "true"
    assert page.locator('#pmap a[href="/api/public/open-data.csv?months=1"]').is_visible()
    assert "Only completed months" in page.inner_text("#pmap")
    assert page.evaluate("document.documentElement.scrollWidth <= 360") and not page.errors
    if os.getenv("SHOT"):
        page.locator("#pmap").screenshot(path=os.getenv("SHOT"))
    page.close()


@pytest.mark.parametrize("answer", [(404, "application/json", "{}"), (200, "text/html", "<html></html>")])
def test_hidden_when_off_or_static_host(browser, answer):
    page = open_reports(browser, lambda: answer)
    assert page.calls and not page.is_visible("#pmap") and not page.errors
    page.close()


def test_server_error_offers_retry(browser):
    replies = [(500, "application/json", "{}"), ok()]
    page = open_reports(browser, lambda: replies.pop(0))
    page.get_by_role("button", name="Try again").click()
    page.wait_for_selector(".pmapTb", state="visible")
    assert not page.errors
    page.close()


def test_empty_result_says_so(browser):
    empty = json.dumps({"months": 3, "min_cell": 5, "cells": [], "rows": []})
    page = open_reports(browser, lambda: (200, "application/json", empty))
    assert "not enough complaints" in page.inner_text("#pmap") and not page.is_visible(".pmapTb")
    page.close()


def test_heat_layer_colours_the_map_and_squares_stay_clickable(browser):
    cells = [{"lat": 19.155, "lon": 77.315, "count": 20, "open": 4}, {"lat": 19.195, "lon": 77.355, "count": 5, "open": 1}]
    body = json.dumps({**MOCK, "cells": cells})
    page = open_reports(browser, lambda: (200, "application/json", body))
    page.wait_for_selector("canvas.leaflet-heatmap-layer")
    page.wait_for_timeout(500)
    # strongest painted colour of each spot, as [red, green]
    spots = page.evaluate("""() => {
        const c = document.querySelector('canvas.leaflet-heatmap-layer'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        return [...document.querySelectorAll('path.pmapC')].map(p => {
            const r = p.getBoundingClientRect(), o = c.getBoundingClientRect();
            const i = 4 * (Math.round(r.y + r.height / 2 - o.y) * c.width + Math.round(r.x + r.width / 2 - o.x));
            return [d[i], d[i + 1]]; }); }""")
    (hot_r, hot_g), (cool_r, cool_g) = spots
    assert hot_r > 180 and hot_g < 80 and cool_g > cool_r                      # 20 is red, 5 is green
    page.locator("path.pmapC").first.click()             # fails if the heat canvas covers the square
    assert "Total: 20" in page.inner_text(".leaflet-popup-content")
    page.evaluate("setL('mr')")
    assert "जास्त तक्रारी" in page.inner_text("#pmap") and not page.errors
    if os.getenv("SHOT"):
        page.locator("#pmap").screenshot(path=os.getenv("SHOT"))
    page.close()
