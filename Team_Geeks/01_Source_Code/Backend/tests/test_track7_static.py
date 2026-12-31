"""Track 7 (My complaints and tracking): static guards. The behaviour is checked in a browser by scripts/track7_flows.mjs."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app" / "static" / "app"
JS = APP / "js"
NEW_JS = ["case-detail.js", "i18n-cases.js"]
MY_JS = ["case-detail.js", "complaints.js", "questions.js", "i18n-cases.js"]


def read(p):
    return Path(p).read_text(encoding="utf-8")


def test_strings_exist_in_all_three_languages_with_the_same_keys():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    code = "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');" \
           "const X=new Function('lang','dig',s+';return CX')('en',x=>x);console.log(JSON.stringify(X))"
    out = subprocess.run(["node", "-e", code, str(JS / "i18n-cases.js")], capture_output=True, text=True, check=True).stdout
    X = json.loads(out)
    assert set(X) == {"en", "hi", "mr"}
    assert set(X["en"]) == set(X["hi"]) == set(X["mr"])
    for lang in ("hi", "mr"):
        assert all(v.strip() for v in X[lang].values())
        # a translation that is just the English text would mean it was forgotten
        same = [k for k, v in X[lang].items() if v == X["en"][k] and re.search("[A-Za-z]{4}", v)]
        assert not same, same
    for lang in X:   # placeholders must match between languages
        for k, v in X[lang].items():
            assert sorted(re.findall(r"\{\w+\}", v)) == sorted(re.findall(r"\{\w+\}", X["en"][k])), (lang, k)


def test_stage_stays_the_only_status_mapping():
    session = read(JS / "session.js")
    assert len(re.findall(r"const STAGE=\{", session)) == 1
    for name in MY_JS:
        src = read(JS / name)
        assert not re.search(r"\b(RECEIVED|TRIAGED|IN_PROGRESS)\s*:\s*\d", src), name + " has its own status -> stage table"
        assert "STAGE=" not in src and "STAGE[" not in src.replace("stageOf(", ""), name


def test_no_html_injection_in_my_files():
    for name in MY_JS:
        src = read(JS / name)
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", src), name


def test_no_emoji_icons_in_new_files():
    emoji = re.compile("[\u2190-\u2BFF\U0001F000-\U0001FAFF\u2600-\u27BF]")
    for name in NEW_JS + ["questions.js", "complaints.js"]:
        assert not emoji.search(read(JS / name)), name
    assert not emoji.search(read(APP / "css" / "cases.css"))


def test_no_prefers_color_scheme_outside_tokens():
    assert "prefers-color-scheme" not in read(APP / "css" / "cases.css")


def test_no_second_session_path_and_no_external_requests():
    for name in MY_JS:
        src = read(JS / name)
        assert not re.search(r"\btk\s*=\s*(''|\"\")", src), name + " ends a session itself"
        assert not re.search(r"https?://(?!www\.w3\.org)", src), name


def test_every_action_has_a_busy_or_disabled_state():
    cd = read(JS / "case-detail.js")
    for fn in ("cdConfirm", "cdDispute", "cdRate"):
        body = cd[cd.index("async function " + fn):]
        body = body[: body.index("\nasync function ") if "\nasync function " in body else len(body)]
        assert "CS.busy.act" in body and "cdOff()" in body, fn          # a second tap is ignored, and offline is refused
    assert "u.sending" in cd and "disabled:off" in cd                   # photo upload
    q = read(JS / "questions.js")
    assert "QZ.state==='sending'" in q and "b.disabled=" in q           # answers
    assert "rf.disabled=SY==='loading'" in cd                           # refresh


def test_actions_are_not_queued_offline():
    cd = read(JS / "case-detail.js")
    assert "serviceWorker" not in cd and "sync.register" not in cd


def test_offline_copy_is_per_user_limited_and_never_holds_private_text():
    c = read(JS / "complaints.js")
    assert "CASE_KEY+caseUid()" in c and "CASE_TTL=7*864e5" in c
    save = c[c.index("function cdSave"): c.index("function cdCache")]
    assert "if(!g.priv){o.k=g.cat;o.m=g.sum}" in save                    # text only for non-private cases
    assert "photo" not in save.lower() and "ph:" not in save
    reset = c[c.index("function casesReset"): c.index("/* Photo pictures")]
    assert "CASE_KEY" in reset and "revokeObjectURL" in reset


def test_wipe_and_end_session_call_casesReset():
    assert "casesReset()" in read(JS / "account.js")
    assert "casesReset()" in read(JS / "settings.js")


def test_only_own_references_are_requested():
    c = read(JS / "complaints.js")
    assert "if(sel&&k<0){CS.gone=sel;sel=''}" in c                       # a reference that is not in my list is never requested
    q = read(JS / "questions.js")
    assert "L.some(g=>g.ref===C.ref)" in q and "C.ref!=='—'" in q       # the placeholder reference is never asked about
    cd = read(JS / "case-detail.js")
    assert "if(!L.some(g=>g.ref===ref)){CS.gone=ref" in cd


def test_file_lists_agree_and_order_is_right():
    html, sw = read(APP / "index.html"), read(APP / "sw.js")
    scripts = re.findall(r'/static/app/js/([\w-]+)\.js', html)
    assert scripts.index("i18n-cases") == scripts.index("i18n") + 1
    assert scripts.index("case-detail") > max(scripts.index("complaints"), scripts.index("home"))
    assert scripts.index("questions") < scripts.index("complaints")
    css = re.findall(r'/static/app/css/([\w-]+)\.css', html)
    assert css.index("welcome") < css.index("cases") < css.index("accessibility")
    for name in ("i18n-cases", "case-detail", "cases"):
        assert f"'{name}'" in sw, name
    assert 'id="cd"' in html and 'id="cdls"' not in html      # the container is static, its content is built by script


def test_icons_added_to_the_ic_set():
    core = read(JS / "core.js")
    m = re.search(r"IC\.push\((.*?)\);", core, re.S)
    assert m and len(re.findall(r'"<', m.group(1))) == 21
    assert "👍" not in core


def test_pulse_is_still_the_only_looping_animation():
    assert "infinite" not in read(APP / "css" / "cases.css")


def test_touch_targets_and_labels():
    css = read(APP / "css" / "cases.css")
    assert re.search(r"\.cdcp\{[^}]*width:44px;height:44px", css)
    assert re.search(r"\.cdstar\{[^}]*min-width:44px;min-height:44px", css)
    cd = read(JS / "case-detail.js")
    assert "aria-label" in cd and "aria-current" in cd and "aria-live" in cd and "aria-modal" in cd
