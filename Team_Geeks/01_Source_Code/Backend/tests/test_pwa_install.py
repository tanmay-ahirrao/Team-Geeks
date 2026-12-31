"""Installable home-screen app: manifest served at the root scope, icons exist, page links them."""
import json
import os
from tests.page_source import read_all
from fastapi.testclient import TestClient
from app.main import app

STATIC = os.path.join(os.path.dirname(__file__), "..", "app", "static")


def test_manifest_is_served_and_valid():
    with TestClient(app) as c:
        r = c.get("/manifest.webmanifest")
        assert r.status_code == 200 and "manifest+json" in r.headers["content-type"]
        m = r.json()
        assert m["display"] == "standalone" and m["start_url"].startswith(m["scope"])
        sizes = {i["sizes"] for i in m["icons"]}
        assert {"192x192", "512x512"} <= sizes and any(i.get("purpose") == "maskable" for i in m["icons"])
        for i in m["icons"]:                       # every icon the manifest names is really served
            assert c.get(i["src"]).status_code == 200, i["src"]


def test_page_links_manifest_and_has_install_row():
    html = read_all()
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert 'name="theme-color"' in html and 'rel="apple-touch-icon"' in html
    assert "beforeinstallprompt" in html and 'id="instB"' in html
    for key in ("inst:", "instBtn:", "instIos:"):
        assert html.count(key) >= 3, f"{key} must exist for mr, hi and en"
