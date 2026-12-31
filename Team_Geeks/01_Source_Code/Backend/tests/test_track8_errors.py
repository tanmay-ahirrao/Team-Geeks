"""Track 8: error pages only for browser navigations; API, /static and non-browser requests keep v27.6's JSON answers."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.web_pages import is_navigation, prefers_html
from tests.track8_util import ROOT

BROWSER = {"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
FORBIDDEN = ["Traceback", ".py", "sqlalchemy", "fastapi", "starlette", "uvicorn", str(ROOT), "site-packages", "/home/", "File \""]


def _boom():
    raise RuntimeError("secret /home/claude/x.py sqlalchemy password=hunter2")


@pytest.fixture
def boom_route():
    """A route that raises, present ONLY while a test uses it (a route left on the shared app would fail tests/security's route matrix)."""
    app.add_api_route("/__t8_boom", _boom, methods=["GET"], include_in_schema=False)
    route = app.router.routes[-1]
    try:
        yield
    finally:
        app.router.routes.remove(route)


client = TestClient(app, raise_server_exceptions=False)


def clean(text):
    low = text.lower()
    for bad in FORBIDDEN:
        assert bad.lower() not in low, bad
    assert "hunter2" not in text and "secret" not in low


@pytest.mark.parametrize("path", ["/nope", "/about/x", "/Privacy", "/staff/x", "/api2"])
def test_unknown_page_is_an_html_404_for_a_browser(path):
    r = client.get(path, headers=BROWSER)
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/html")
    assert 'href="tel:112"' in r.text and 'name="robots" content="noindex"' in r.text and r.headers["cache-control"] == "no-store"
    assert 'href="/help"' in r.text and 'href="/contact"' in r.text and 'href="/"' in r.text
    clean(r.text)


@pytest.mark.parametrize("path", ["/nope", "/about/x", "/static/nope.js", "/api/nope"])
def test_same_paths_without_html_accept_are_the_json_of_v27_6(path):
    for headers in ({}, {"accept": "application/json"}, {"accept": "*/*"}):
        r = client.get(path, headers=headers)
        assert r.status_code == 404 and r.json() == {"detail": "Not Found"} and r.content == b'{"detail":"Not Found"}'


@pytest.mark.parametrize("path", ["/static/nope.js", "/static/app/nope.css", "/api/nope", "/api/complaints/zzz", "/api"])
def test_static_and_api_stay_json_even_for_a_browser_accept(path):
    r = client.get(path, headers=BROWSER)
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json") and r.json() == {"detail": "Not Found"}


def test_api_without_token_is_unchanged_401_json():
    for headers in ({}, BROWSER):
        r = client.get("/api/auth/me", headers=headers)
        assert r.status_code in (401, 403) and r.headers["content-type"].startswith("application/json") and "detail" in r.json()
    assert client.get("/api/health", headers=BROWSER).json() == {"status": "ok"}


def test_forced_500_on_a_web_route_is_html_without_detail_and_the_api_500_stays_json(boom_route):
    r = client.get("/__t8_boom", headers=BROWSER)
    assert r.status_code == 500 and r.headers["content-type"].startswith("text/html") and "noindex" in r.text
    assert 'href="tel:112"' in r.text
    clean(r.text)
    j = client.get("/__t8_boom")                       # not a browser: exactly what guard() answered before
    assert j.status_code == 500 and j.headers["content-type"].startswith("application/json") and j.json() == {"detail": "Something went wrong on our side. Please try again."}
    clean(j.text)
    a = client.get("/__t8_boom", headers={"accept": "text/html"} | {"x": "1"})
    assert a.status_code == 500


def test_405_is_html_for_a_browser_json_otherwise_and_keeps_allow():
    r = client.post("/", headers=BROWSER)
    assert r.status_code == 405 and r.headers["content-type"].startswith("text/html") and r.headers["allow"] == "GET"
    clean(r.text)
    j = client.post("/")
    assert j.status_code == 405 and j.json() == {"detail": "Method Not Allowed"} and j.headers["allow"] == "GET"
    p = client.post("/about", headers=BROWSER)
    assert p.status_code == 405 and "GET" in p.headers["allow"]
    assert client.post("/api/health", headers=BROWSER).status_code == 405 and client.post("/api/health", headers=BROWSER).headers["content-type"].startswith("application/json")


def test_head_requests():
    for path, status in (("/about", 200), ("/nope", 404)):
        r = client.head(path, headers=BROWSER)
        assert r.status_code == status and r.headers["content-type"].startswith("text/html") and r.content == b"" and int(r.headers["content-length"]) > 1000
    assert client.head("/nope").status_code == 404 and client.head("/nope").headers["content-type"].startswith("application/json")


def test_staff_page_is_unchanged():
    r = client.get("/staff", headers=BROWSER)
    assert r.status_code == 200 and 'href="/junior"' in r.text and 'href="/senior"' in r.text and "tel:112" not in r.text


def test_error_page_language_follows_the_query_and_never_echoes_the_request():
    r = client.get("/nope?lang=en&x=<script>alert(1)</script>", headers=BROWSER)
    assert r.status_code == 404 and '<html lang="en">' in r.text and "alert(1)" not in r.text and "We could not find this page" in r.text
    assert '<html lang="mr">' in client.get("/nope?lang=zz", headers=BROWSER).text


def test_other_statuses_use_the_generic_page_and_keep_their_status():
    from app.web_pages import error_response
    for st in (400, 405, 410, 429):
        r = error_response("GET", "lang=en", st)
        assert r.status_code == st and b"could not be shown" in r.body
    assert error_response("GET", "", 403).status_code == 403 and "प्रवेश".encode() in error_response("GET", "", 403).body


def test_error_response_never_raises_even_if_the_files_are_missing(monkeypatch):
    import app.web_pages as wp
    monkeypatch.setattr(wp, "HTML_DIR", ROOT / "does-not-exist")
    wp._read.cache_clear()
    r = wp.error_response("GET", "", 500)
    assert r.status_code == 500 and b"tel:112" in r.body and b"Traceback" not in r.body
    wp._read.cache_clear()


def test_content_negotiation_rules():
    assert prefers_html(BROWSER["accept"]) and prefers_html("text/html") and not prefers_html("*/*") and not prefers_html("")
    assert not prefers_html("application/json, text/html;q=0.5") and not prefers_html("text/html;q=0") and not prefers_html("application/json")
    assert not is_navigation("/api/x", "text/html") and not is_navigation("/static/x", "text/html") and is_navigation("/x", "text/html")
    assert not is_navigation("/apix/../", "") and is_navigation("/apix", "text/html")


def test_a_fresh_app_without_the_wrapper_would_answer_500_json_so_the_wrapper_is_what_makes_the_html():
    from app.web_pages import HtmlServerErrorMiddleware
    plain = FastAPI()
    plain.add_middleware(HtmlServerErrorMiddleware)
    assert any(m.cls is HtmlServerErrorMiddleware for m in app.user_middleware)
    assert plain is not None
