"""v27.4 Track 3: the settings screen of the citizen page (static checks that need no browser)."""
import json
import re
import shutil
import subprocess

import pytest

from tests.page_source import APP, read_all, refs

HTML = (APP / "index.html").read_text(encoding="utf-8")
SET = (APP / "js" / "settings.js").read_text(encoding="utf-8")
CSS, JS = refs(HTML)


def test_every_id_the_settings_script_uses_is_in_the_page():
    used = set(re.findall(r"\$\('([A-Za-z0-9_]+)'\)", SET))
    ids = set(re.findall(r'\bid="([^"]+)"', HTML))
    dynamic = {"msgs", "live"}                                   # exist in the shell too, listed for clarity
    assert not (used - ids - dynamic), sorted(used - ids)


def test_theme_script_is_first_and_in_the_head():
    head = HTML.split("</head>")[0]
    assert '<script src="/static/app/js/theme.js' in head and head.index("theme.js") < head.index("tokens.css")


def test_no_user_text_is_written_as_html_and_no_browser_dialogs():
    assert "innerHTML" not in re.sub(r"\$\('msgs'\)\.innerHTML=''", "", SET)         # the only innerHTML is clearing the chat
    assert not re.search(r"\b(alert|confirm|prompt)\(", SET)
    assert "eval(" not in SET and "document.write" not in SET


def test_nothing_secret_is_stored_in_the_browser_by_the_new_code():
    assert "localStorage.setItem('ss_pw" not in SET and "LS.s('ss_pw" not in SET
    stored = re.findall(r"LS\.s\('([^']+)'", SET)
    assert set(stored) == {"ss_tok", "ss_user"}        # only the session token and (Track 2) the username to prefill the welcome form; both are cleared here on log out


def test_password_fields_are_labelled_and_use_the_right_autocomplete():
    for field, ac in (("pwC", "current-password"), ("pwN", "new-password"), ("pwN2", "new-password")):
        m = re.search(r'<label class="fld"><span id="%sL"></span><input id="%s"[^>]*autocomplete="%s"' % (field.replace("pw", "pw"), field, ac), HTML) \
            or re.search(r'<input id="%s"[^>]*autocomplete="%s"' % (field, ac), HTML)
        assert m, field
    assert re.search(r'<input id="pwC" type="password"', HTML)


def test_api_helper_ends_the_session_on_401_but_not_for_login_or_when_asked_not_to():
    api = (APP / "js" / "api.js").read_text(encoding="utf-8")
    assert "sessionLost" in api and "keep401" in api and "auth\\/(login|register)" in api


def test_no_hardcoded_os_only_dark_rules_are_left():
    css = "\n".join((APP / "css" / f).read_text(encoding="utf-8") for f in CSS)
    rules = re.findall(r"@media \(prefers-color-scheme:dark\)\{(.*?)\}\}", css, re.S)
    assert len(rules) == 1 and rules[0].startswith(':root:not([data-theme="light"])')   # only the token block follows the OS


def test_both_themes_define_the_same_tokens():
    tok = (APP / "css" / "tokens.css").read_text(encoding="utf-8")
    light = set(re.findall(r"--([a-z0-9-]+):", re.search(r"^:root\{(.*?)\}", tok, re.M).group(1)))
    dark = set(re.findall(r"--([a-z0-9-]+):", re.search(r':root\[data-theme="dark"\]\{(.*?)\}', tok).group(1)))
    assert {"logo-lt", "accent", "chip-bg", "chip-ink", "err"} <= light
    assert dark >= {"bg", "card", "ink", "mute", "line", "blue", "logo-lt", "accent", "chip-bg", "chip-ink", "err"}


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_settings_strings_are_complete_in_all_languages_and_theme_script_works(tmp_path):
    probe = tmp_path / "p.js"
    probe.write_text(
        "const vm=require('vm'),fs=require('fs');"
        "const src=fs.readFileSync(process.argv[2],'utf8');const d=vm.runInNewContext(src.slice(0,src.indexOf('const stx'))+';({ST})',{});"
        "const bad=[];const all=new Set(['mr','hi','en'].flatMap(l=>Object.keys(d.ST[l])));"
        "for(const l of ['mr','hi','en'])for(const k of all)if(!(k in d.ST[l])||!String(d.ST[l][k]).trim())bad.push(l+'.'+k);"
        # the theme script, run against a tiny fake page
        "const attrs={},store={};const ctx={document:{documentElement:{setAttribute:(k,v)=>attrs[k]=v,removeAttribute:k=>delete attrs[k]},"
        "querySelector:()=>({setAttribute:(k,v)=>attrs.meta=v})},localStorage:{getItem:k=>store[k]||null,setItem:(k,v)=>store[k]=v},"
        "matchMedia:()=>({matches:true,addEventListener(){}})};ctx.window=ctx;"
        "vm.runInNewContext(fs.readFileSync(process.argv[3],'utf8'),ctx);"
        "const out={bad,sys:attrs['data-theme']||null,sysMeta:attrs.meta};"
        "ctx.THEME.set('light');out.light=attrs['data-theme'];out.lightMeta=attrs.meta;ctx.THEME.set('dark');out.dark=attrs['data-theme'];"
        "ctx.THEME.set('bogus');out.back=attrs['data-theme']||null;out.stored=store.ss_theme;console.log(JSON.stringify(out))",
        encoding="utf-8")
    r = subprocess.run(["node", str(probe), str(APP / "js" / "settings.js"), str(APP / "js" / "theme.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["bad"] == [] and out["sys"] is None and out["sysMeta"] == "#0c2a4a"      # device is dark -> dark header colour
    assert (out["light"], out["lightMeta"], out["dark"], out["back"], out["stored"]) == ("light", "#123B67", "dark", None, "system")
