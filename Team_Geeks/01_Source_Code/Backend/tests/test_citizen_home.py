"""v27.5 Track 4: citizen home and navigation. Static guards (no browser): the markup, strings and styles the home screen
depends on stay consistent. The behaviour itself is checked in a real browser by scripts/track4_check.mjs."""
import re
import shutil
import subprocess

import pytest

from tests.page_source import APP, read_all, refs

HTML = (APP / "index.html").read_text(encoding="utf-8")
CSS, JS = refs(HTML)
ALL = read_all()
LAYOUT = (APP / "css" / "layout.css").read_text(encoding="utf-8")


def test_new_files_are_loaded_in_a_safe_order():
    assert "layout.css" in CSS and CSS.index("screens.css") < CSS.index("layout.css") < CSS.index("accessibility.css")
    assert "home.js" in JS and JS.index("complaints.js") < JS.index("home.js") < JS.index("main.js")


def test_home_has_the_cards_and_the_skip_link():
    for i in ("fileCard", "recCard", "stCard", "ntCard", "pubH", "pill3", "skip", "main"):
        assert f'id="{i}"' in HTML, i
    assert HTML.index('id="skip"') < HTML.index('id="top"')                      # first Tab stop
    assert 'href="#main"' in HTML and 'id="main" tabindex="-1"' in HTML


def test_every_navigation_item_has_a_screen_in_every_language():
    screens = re.findall(r'<section class="view[^"]*" id="v(\d)"', HTML)
    assert screens == ["0", "1", "2", "3"]
    core = (APP / "js" / "core.js").read_text(encoding="utf-8")
    assert core.count("<path") >= 4 and len(re.findall(r"^const IC=\[(.*?)\];", core, re.M | re.S)) == 1
    i18n = (APP / "js" / "i18n.js").read_text(encoding="utf-8")
    for lang in ("mr", "hi", "en"):
        tabs = re.search(r"%s:\{brand:.*?tabs:\[(.*?)\]" % lang, i18n, re.S).group(1)
        assert len(re.findall(r'"[^"]+"', tabs)) == 4, lang


def test_desktop_layout_rules():
    assert "@media (min-width:900px)" in LAYOUT and "max-width:1200px" in LAYOUT
    assert "@media (min-width:600px) and (max-width:899px)" in LAYOUT and "max-width:720px" in LAYOUT
    assert "body>nav" in LAYOUT                       # must out-rank the plain nav rules of accessibility.css, which loads later
    assert "#pill3{display:none}" in (APP / "css" / "components.css").read_text(encoding="utf-8")   # phones never show it
    assert not re.search(r"@media[^{]*max-width:\s*(?!1099|899)\d+px", LAYOUT)                      # no stray breakpoints


def test_phone_rules_outside_the_media_queries_do_not_move_the_old_cards():
    screens = (APP / "css" / "screens.css").read_text(encoding="utf-8")
    assert ".hc{display:contents}" in screens
    for rule in ("#stCard{order:1}", "#ntCard{order:2}", "#fileCard{order:3}", "#recCard{order:4}", "#pubH{order:5}"):
        assert rule in screens


def test_home_states_and_figures_are_wired():
    home = (APP / "js" / "home.js").read_text(encoding="utf-8")
    for needle in ("rcLogin", "rcRetry", "aria-busy", "rcStale", "rcNone", "RCN=3", "esc(g.ref)"):
        assert needle in home, needle
    comp = (APP / "js" / "complaints.js").read_text(encoding="utf-8")
    assert "SY='loading'" in comp and "SY='ok'" in comp and "SY='err'" in comp
    rep = (APP / "js" / "reports.js").read_text(encoding="utf-8")
    assert "'pub','pubH'" in rep and "/api/public/stats" in rep
    assert "pubNA" in rep                                    # an error state, not made-up numbers
    assert not re.search(r"\b(62|61\.5)\b", rep)             # no hard-coded figures


def test_no_secrets_or_emoji_icons_in_new_files():
    for f in ("js/home.js", "css/layout.css"):
        text = (APP / f).read_text(encoding="utf-8")
        assert not re.search(r"password|secret|api[_-]?key", text, re.I), f
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", text), f


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_new_scripts_parse():
    for f in ("home.js", "reports.js", "core.js", "complaints.js"):
        assert subprocess.run(["node", "--check", str(APP / "js" / f)], capture_output=True).returncode == 0, f
