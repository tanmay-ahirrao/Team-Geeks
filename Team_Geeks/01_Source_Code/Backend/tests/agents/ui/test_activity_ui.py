"""Static checks always run; browser checks need playwright + Chromium, else they are skipped."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / "app/static/staff_plugins/agent_activity.js").read_text(encoding="utf-8")
FIXTURES = ROOT / "docs/agents/fixtures"


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_no_html_sinks():
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in JS


def test_fixture_matches_run_record():
    keys = {"id", "agent", "version", "event", "reference_no", "mode", "outcome", "steps",
            "model_calls", "duration_ms", "started_at", "actions"}
    for run in fixture("runs.json")["runs"]:
        assert keys <= set(run) and run["mode"] in ("live", "fixed")
        assert all(len(a["why"].split()) <= 25 for a in run["actions"])
    assert fixture("runs_empty.json")["runs"] == []


CONTRAST = """() => {
 const lum = c => { const v = c.match(/[\\d.]+/g).slice(0,3).map(n => { n /= 255;
   return n <= .03928 ? n/12.92 : Math.pow((n+.055)/1.055, 2.4) }); return .2126*v[0]+.7152*v[1]+.0722*v[2] };
 const bg = e => { while (e) { const c = getComputedStyle(e).backgroundColor;
   if (c !== 'rgba(0, 0, 0, 0)') return c; e = e.parentElement } return 'rgb(255,255,255)' };
 return [...document.querySelectorAll('.aa *')].filter(e => e.tagName !== 'STYLE' &&
   [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).map(e => {
     const a = lum(getComputedStyle(e).color), b = lum(bg(e));
     return (Math.max(a,b)+.05)/(Math.min(a,b)+.05) }).filter(r => r < 4.5).length }"""


def open_page(browser, width, height, body, status=200, extra=""):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content('<!doctype html><meta name="viewport" content="width=device-width"><div id="m"></div>')
    page.evaluate("([body, status]) => { window.AGENT_ACTIVITY_CONFIG = {runsUrl: '/x', fetch: async () => "
                  "({ok: status < 300, status, json: async () => body})} }", [body, status])
    if extra:
        page.evaluate(extra)
    page.add_script_tag(content=JS)
    page.evaluate("() => AgentActivity.render(document.getElementById('m'))")
    return page, errors


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error:
            pytest.skip("Chromium not installed")
        yield b
        b.close()


def no_sideways_scroll(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_layout_xss_keyboard_contrast(browser, width, height):
    page, errors = open_page(browser, width, height, fixture("runs.json"))
    assert no_sideways_scroll(page)
    assert "<img src=x" in page.inner_text("#m") and "Sample data" in page.inner_text("#m")
    assert page.evaluate("() => !window.__xss && !document.querySelector('#m img, #m svg, #m script')")
    assert page.evaluate(CONTRAST) == 0
    target = page.get_by_role("button", name="Show case GRV-2026-AB12CD").first
    for _ in range(30):
        page.keyboard.press("Tab")
        if target.evaluate("e => e === document.activeElement"):
            break
    page.keyboard.press("Enter")
    assert "cm_propose_reroute" in page.inner_text("section")
    assert page.get_by_role("button", name="Undo cm_nudge_assignee").is_disabled()
    assert no_sideways_scroll(page) and page.evaluate(CONTRAST) == 0
    page.keyboard.press("Escape")
    assert page.locator("section").count() == 0 and target.evaluate("e => e === document.activeElement")
    page.locator("select").select_option("verifier")
    assert page.locator("ul[aria-label='Recent agent runs'] > li").count() == 1
    assert errors == []
    page.close()


@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_empty_and_error_states(browser, width, height):
    for body, status, expected in ((fixture("runs_empty.json"), 200, "No agent runs yet."),
                                   ({}, 500, "HTTP 500"), ({"oops": 1}, 200, "Unexpected response")):
        page, errors = open_page(browser, width, height, body, status)
        assert expected in page.inner_text("#m") and no_sideways_scroll(page) and errors == []
        page.close()


def test_register_hook_undo_and_case_widget(browser):
    page, errors = open_page(browser, 1280, 800, fixture("runs.json"), extra="""() => {
        window.StaffPlugins = {register: s => window.__spec = s};
        AGENT_ACTIVITY_CONFIG.undo = async (run, a) => { window.__undone = a.tool } }""")
    assert page.evaluate("() => __spec.id") == "agent_activity"
    page.evaluate("() => AgentActivity.caseWidget('GRV-2026-AB12CD', document.getElementById('m'))")
    page.get_by_role("button", name="Undo cm_nudge_assignee").click()
    assert page.evaluate("() => __undone") == "cm_nudge_assignee" and errors == []
    page.close()
