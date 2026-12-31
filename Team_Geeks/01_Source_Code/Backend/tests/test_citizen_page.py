"""Static guards on the citizen page (index.html + css/ + js/). Behaviour is covered by scripts/ui_check.py (needs a browser)."""
import re

from tests.page_source import read_all

HTML = read_all()          # index.html + css/ + js/ (split in v27.1)


def test_no_invented_reference_numbers_or_demo_status():
    assert "'GRV-2026-'+" not in HTML                       # the old offline demo made references up
    assert "GRV-2026-0142" not in HTML


def test_no_browser_dialogs():
    assert not re.search(r"\b(prompt|confirm|alert)\(", HTML)


def test_no_cdn_or_build_step():
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', HTML)
    assert srcs and all(s.startswith("/static/app/js/") for s in srcs)       # only our own files
    assert "cdn." not in HTML.lower().replace("fonts.googleapis", "")


def test_accessibility_hooks_present():
    for needle in ['aria-current', 'aria-live="polite"', 'role="group"', 'aria-expanded', 'aria-pressed']:
        assert needle in HTML
    assert "#233d8f" in HTML and "--btn:#233d8f" in HTML


def test_green_15966a_is_not_used_for_text_or_buttons():
    for m in re.finditer(r"([^{};]*)#15966A", HTML, re.I):
        assert "color:" not in m.group(1).split("{")[-1][-12:] or "border" in m.group(1) or "background" in m.group(1) or "--dot" in m.group(1)
    assert not re.search(r"\.btn[^}]*background:#15966A", HTML, re.I)


def test_status_to_stage_mapping_lives_in_one_place():
    assert HTML.count("const STAGE=") == 1 and "stageOf" in HTML
    assert "RESOLVED:5" in HTML


def test_all_three_languages_have_timeline_stage_text():
    for lang in ("mr", "hi", "en"):
        assert f"Object.assign(T.{lang},{{sd:" in HTML
    for w in ("तक्रार नोंदवली", "निराकरण झाले", "शिकायत दर्ज हुई", "समाधान हो गया"):
        assert w in HTML


def test_chat_has_12s_timeout_and_quick_form_way_out():
    assert "timeout:12000" in HTML and "function aiOut" in HTML and "AI_UNAVAILABLE" in HTML


def test_animation_only_pulse_loops():
    loops = re.findall(r"animation:[^;}]*infinite", HTML)
    assert loops and all("pu " in l for l in loops), loops
