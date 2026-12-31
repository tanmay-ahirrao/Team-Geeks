"""v27.3 Track 2: the welcome, login and registration screen. Static guards on the page pieces (the behaviour itself is
checked in a real browser by scripts/track2_check.mjs). Backend contracts the screen relies on are tested at the end."""
from account_helpers import portal_of
import re
import uuid

from fastapi.testclient import TestClient

from app.main import app
from tests.page_source import APP

HTML = (APP / "index.html").read_text(encoding="utf-8")
JS = {f.name: f.read_text(encoding="utf-8") for f in (APP / "js").glob("*.js")}
CSS = (APP / "css" / "welcome.css").read_text(encoding="utf-8")
SW = (APP / "sw.js").read_text(encoding="utf-8")


def test_welcome_markup_has_what_the_prd_asks_for():
    for needle in ('id="pillW"', 'id="wlForm"', 'id="wlShow"', 'id="otForm"', 'href="tel:112"', 'href="/staff"', 'id="wlLogo"'):
        assert needle in HTML, needle
    # every input has a visible label, and error text is announced
    for field in ("wlN", "wlU", "wlPw", "otC"):
        assert f'<label for="{field}"' in HTML
    assert 'id="wlE" role="alert"' in HTML and 'id="otE" role="alert"' in HTML


def test_old_sign_in_dialog_is_gone_and_nothing_points_at_it():
    assert 'id="auth"' not in HTML
    joined = "\n".join(JS.values())
    for dead in ("au_u", "au_p", "au_go", "authText", "$('auth')"):
        assert dead not in joined, dead


def test_every_session_end_goes_through_one_function():
    """A 401 must never clear the token on its own (that would lose the draft); it calls sessionEnded()."""
    for name, src in JS.items():
        if name == "welcome.js":
            continue
        assert not re.search(r"tk=''\s*;\s*LS\.s\('ss_tok'", src.replace("tk='';LS.s('ss_tok','');LS.s('ss_user','');wlReset()", "").replace("tk='';LS.s('ss_tok','');LS.s('ss_user','');if(typeof wlReset", "")), name
    assert sum(src.count("sessionEnded(") for n, src in JS.items() if n != "welcome.js") >= 6


def test_expiry_keeps_the_draft_and_does_not_tick_consent():
    w = JS["welcome.js"]
    assert w.index("chatSave()") < w.index("tk='';LS.s('ss_tok'")        # saved while the token still names the owner
    assert "$('qc').checked=false" in w
    assert "wipeApp()" in w and "uidOf(" in w                            # someone else logging in never sees the draft
    assert "qfClear();" in JS["quickform.js"]                            # a sent form is not offered again


def test_no_secrets_and_no_external_resources_on_the_welcome_screen():
    assert "fonts.googleapis" not in HTML and "fonts.gstatic" not in HTML
    assert not re.search(r"https?://", JS["welcome.js"] + CSS)


def test_user_text_is_never_put_into_the_page_as_html():
    w = JS["welcome.js"]
    # innerHTML is used only for the three fixed feature lines (our own strings and icons)
    assert len(re.findall(r"innerHTML", w)) == 1
    assert "textContent" in w


def test_fonts_are_hosted_here_and_cached_for_offline():
    fonts = sorted(p.name for p in (APP / "fonts").glob("*.woff2"))
    assert len(fonts) == 6
    tokens = (APP / "css" / "tokens.css").read_text(encoding="utf-8")
    for f in fonts:
        assert f in tokens
    assert "FONTS" in SW and (APP / "fonts" / "LICENSE-OFL.txt").is_file()
    with TestClient(app) as c:
        r = c.get("/static/app/fonts/" + fonts[0])
        assert r.status_code == 200 and len(r.content) > 5000


def test_three_breakpoints_exist_and_error_colour_is_a_token():
    assert "min-width:600px" in CSS and "min-width:900px" in CSS
    assert "--err" in (APP / "css" / "tokens.css").read_text(encoding="utf-8")


# ---- the server answers the screen depends on --------------------------------------------------------------------------
def _user():
    return f"w_{uuid.uuid4().hex[:8]}"


def test_register_and_login_answers_the_screen_understands():
    with TestClient(app) as c:
        u = _user()
        r = c.post("/api/auth/register", json={"username": u, "password": "Passw0rd!x", "full_name": "W"})
        assert r.status_code == 200 and r.json()["user"]["role"] == "CITIZEN"
        assert c.post("/api/auth/register", json={"username": u, "password": "Passw0rd!x"}).status_code == 409       # "taken"
        assert c.post("/api/auth/register", json={"username": "a b", "password": "Passw0rd!x"}).status_code == 422   # username rule
        assert c.post("/api/auth/login", json={"username": u, "password": "nope-nope", "portal": portal_of(u)}).status_code == 401
        ok = c.post("/api/auth/login", json={"username": u, "password": "Passw0rd!x", "language": "hi", "portal": portal_of(u)})
        assert ok.status_code == 200 and "access_token" in ok.json() and "mfa_required" not in ok.json()


def test_a_dead_token_is_a_401_so_the_screen_can_end_the_session():
    with TestClient(app) as c:
        assert c.get("/api/my/grievances", headers={"Authorization": "Bearer not.a.token"}).status_code == 401


def test_hidden_welcome_screen_takes_no_space():
    """#wl sets display:flex/grid, which beats the hidden attribute unless the rule names #wl[hidden] (v27.3 had only '#wl [hidden]')."""
    css = (APP / "css" / "welcome.css").read_text(encoding="utf-8")
    assert "#wl[hidden]" in css and re.search(r"#wl\[hidden\][^{]*\{display:none!important", css)
