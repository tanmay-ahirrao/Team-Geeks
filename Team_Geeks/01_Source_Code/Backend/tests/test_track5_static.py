"""Track 5 (complaint filing): static checks. The behaviour is proved in scripts/track5_flows.mjs (browser)."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app" / "static" / "app"
rd = lambda p: (APP / p).read_text(encoding="utf-8")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u23E9-\u23FA\u2728]")


def _fl():
    src = rd("js/i18n-filing.js")
    body = src[src.index("const FL = {"):src.index("};\n/* The old")]
    langs = {}
    for m in re.finditer(r"\n  (en|hi|mr): \{(.*?)\n  \}", body, re.S):
        langs[m.group(1)] = dict(re.findall(r"(\w+): '((?:[^'\\]|\\.)*)'", m.group(2)))
    return langs


def test_strings_exist_in_all_three_languages_with_same_keys_and_placeholders():
    fl = _fl()
    assert set(fl) == {"en", "hi", "mr"}
    assert len(fl["en"]) > 60
    for lg in ("hi", "mr"):
        assert set(fl[lg]) == set(fl["en"]), (lg, set(fl["en"]) ^ set(fl[lg]))
    for k, v in fl["en"].items():
        for lg in ("hi", "mr"):
            assert fl[lg][k].strip(), (lg, k)
            assert set(re.findall(r"\{\w+\}", v)) == set(re.findall(r"\{\w+\}", fl[lg][k])), (lg, k)


def test_hindi_and_marathi_strings_are_really_devanagari():
    fl = _fl()
    plain = {"aSpk"} | set()
    for lg in ("hi", "mr"):
        latin_only = [k for k, v in fl[lg].items() if not re.search(r"[\u0900-\u097F]", v)]
        assert latin_only == [], (lg, latin_only)


def test_no_emoji_in_the_filing_code_and_dialogs():
    for p in ("js/filing.js", "js/i18n-filing.js", "js/chat.js", "js/chat-media.js", "js/quickform.js", "js/similar.js", "css/filing.css"):
        assert not EMOJI.search(rd(p)), p
    html = rd("index.html")
    for dlg in ("chat", "qf", "fr", "fs"):
        block = html[html.index(f'<aside id="{dlg}"'):]
        block = block[:block.index("</aside>")]
        assert not EMOJI.search(block), dlg
    for k in ("📷", "📍", "🎤"):
        assert k not in html


def test_old_emoji_strings_in_i18n_are_overridden():
    src = rd("js/i18n-filing.js")
    for key in ("SJ[l].enh", "QF[l].ph", "QF[l].gp", "XT[l].vdown2", "XT[l].rec"):
        assert key in src


def test_no_dark_media_rule_and_only_tokens_for_colour():
    css = rd("css/filing.css")
    assert "prefers-color-scheme" not in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css), "use tokens, not hex colours"
    assert "--scrim" in rd("css/tokens.css") and "--scrim" in rd("css/accessibility.css")
    for blk in re.findall(r":root[^{]*\{[^}]*\}", rd("css/tokens.css")):
        assert "--scrim" in blk or "--bg" not in blk


def test_filing_code_has_no_html_sinks_alerts_or_inline_handlers():
    for p in ("js/filing.js", "js/i18n-filing.js"):
        s = rd(p)
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|alert\(|confirm\(|prompt\(", s), p
        assert not re.search(r"\son(click|change|keydown|input)=", s)
    assert "textContent" in rd("js/filing.js")


def test_file_lists_order():
    html = rd("index.html")
    order = lambda *names: [html.index(n) for n in names]
    a = order("js/i18n.js", "js/i18n-filing.js", "js/email.js")
    assert a == sorted(a)
    b = order("js/quickform.js", "js/filing.js", "js/session.js")
    assert b == sorted(b)
    c = order("css/welcome.css", "css/filing.css", "css/accessibility.css")
    assert c == sorted(c)
    sw = rd("sw.js")
    # since v27.8 other tracks add their own files between these, so the service worker list is checked by order, not by adjacency
    import re as _re
    css = _re.findall(r"'([a-z0-9-]+)'", _re.search(r"const CSS = \[(.*?)\];", sw, _re.S).group(1))
    js = _re.findall(r"'([a-z0-9-]+)'", _re.search(r"const JS = \[(.*?)\];", sw, _re.S).group(1))
    assert css.index("welcome") < css.index("filing") < css.index("accessibility")
    assert js.index("i18n") < js.index("i18n-filing") < js.index("email") and js.index("quickform") < js.index("filing") < js.index("session")


def test_idempotency_key_is_not_reset_when_a_complaint_is_queued():
    chat, qf = rd("js/chat.js"), rd("js/quickform.js")
    assert "IDK(" not in chat and "IDK(" not in qf          # the old per-user key is no longer used by the filing code
    assert "FILE.keyFor(f)" in chat and "FILE.release(f.idk)" in chat
    f = rd("js/filing.js")
    assert "if (inflight) return { kind: 'busy' }" in f and "idempotency_key" in f
    assert "v.s === s" in f                                    # key is bound to the content


def test_queue_never_silently_drops_a_rejected_item():
    chat = rd("js/chat.js")
    assert "if(!r.ok){f.err=r.status" in chat


def test_send_pipeline_maps_every_failure_to_a_plain_message():
    f = rd("js/filing.js")
    for kind in ("auth", "wait", "photo", "invalid", "server"):
        assert f"kind: '{kind}'" in f, kind
    assert "'timeout' : 'net'" in f
    assert "Retry-After" in f and "AbortController" in f
    assert "sessionEnded()" in f and "tk=''" not in f and "tk = ''" not in f   # one session path


def test_dialogs_have_names_and_filing_dialogs_exist():
    html = rd("index.html")
    for i, t in (("chat", "chT"), ("qf", "qfT"), ("fr", "frT"), ("fs", "fsT")):
        assert re.search(rf'<aside id="{i}"[^>]*aria-modal="true"[^>]*aria-labelledby="{t}"', html), i
