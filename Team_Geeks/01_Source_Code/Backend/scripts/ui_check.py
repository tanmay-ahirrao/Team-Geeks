"""
Headless-browser checks for the citizen page (Parts C and D). Run against a live server:

    python scripts/ui_check.py http://127.0.0.1:8765

Writes screenshots to docs/screenshots/ and the measured results to docs/ui_check_results.json.
Only what is measured here may be called "verified".
"""
import json
import sys
import time
import uuid
import pathlib
import requests
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765").rstrip("/")
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"
(SHOTS := OUT / "screenshots").mkdir(parents=True, exist_ok=True)
R = {"matrix": [], "partC": {}, "contrast": [], "notes": []}


# ------------------------------------------------------------------ contrast (WCAG)
def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


for name, fg, bg in [
    ("white on button green #0F7F5A", "#FFFFFF", "#0F7F5A"),
    ("white on old green #15966A (must NOT be used for text)", "#FFFFFF", "#15966A"),
    ("button green on mint #E9F6EF (NOT used for small text)", "#0F7F5A", "#E9F6EF"),
    ("text green #0A5C40 on mint #E9F6EF", "#0A5C40", "#E9F6EF"),
    ("text green #0A5C40 on ice #EAF4F8", "#0A5C40", "#EAF4F8"),
    ("old green on mint (must NOT be used for text)", "#15966A", "#E9F6EF"),
    ("ink #14263A on ice #EAF4F8", "#14263A", "#EAF4F8"),
    ("muted #5B6B7C on ice #EAF4F8", "#5B6B7C", "#EAF4F8"),
    ("muted #5B6B7C on mint #E9F6EF", "#5B6B7C", "#E9F6EF"),
    ("muted #5B6B7C on white", "#5B6B7C", "#FFFFFF"),
    ("white on trust blue #123B67", "#FFFFFF", "#123B67"),
    ("blue #123B67 on page #F6FAFC", "#123B67", "#F6FAFC"),
    ("chip text #0A5C40 on #E0F4EC", "#0A5C40", "#E0F4EC"),
]:
    R["contrast"].append({"pair": name, "ratio": ratio(fg, bg), "aa_text": ratio(fg, bg) >= 4.5})

# ------------------------------------------------------------------ test data through the real API
def mk_user():
    u = f"ui_{uuid.uuid4().hex[:8]}"
    r = requests.post(f"{BASE}/api/auth/register", json={"username": u, "password": "Passw0rd!x", "full_name": "UI Test"})
    r.raise_for_status()
    return r.json()["access_token"]


def submit(tok, text, tal="Nanded", loc="Vazirabad"):
    r = requests.post(f"{BASE}/api/grievances/submit", headers={"Authorization": f"Bearer {tok}"},
                      data={"description": text, "taluka": tal, "locality": loc, "language": "English",
                            "idempotency_key": uuid.uuid4().hex})
    r.raise_for_status()
    return r.json()["reference_no"]


TOK_ROUTINE = mk_user()
REF_ROUTINE = submit(TOK_ROUTINE, "Streetlight broken pole lamp bulb dark near Vazirabad main road")
TOK_SENS = mk_user()
REF_SENS = submit(TOK_SENS, "Boys tease the girls near the bus stand every evening and pass obscene comments", "Degloor", "Bus Stand")
TOK_NEW = mk_user()      # no complaints yet

IGNORE = ("fonts.googleapis.com", "fonts.gstatic.com", "ERR_NAME_NOT_RESOLVED")  # sandbox has no internet: the Google Fonts link fails, the CSS has fallbacks


def new_ctx(pw, vw, vh, lang, tok):
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1, has_touch=vw < 600)
    ctx.add_init_script(f"try{{localStorage.setItem('ss_lang','{lang}');"
                        + (f"localStorage.setItem('ss_tok','{tok}');" if tok else "") + "}catch(e){}")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" and not any(i in m.text for i in IGNORE) else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("requestfailed", lambda r: None)
    return b, ctx, page, errs


def settle(page):
    page.goto(BASE + "/")
    page.wait_for_selector("#stCard .chip", timeout=15000)
    page.wait_for_timeout(900)


def metrics(page):
    return page.evaluate("""() => {
      const de = document.documentElement, nav = document.getElementById('nav').getBoundingClientRect();
      const vis = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
        return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && !e.closest('[hidden]') && !e.closest('aside:not(.on)'); };
      const small = [...document.querySelectorAll('button,select,input:not([type=hidden]):not([type=file]):not([type=checkbox]),[role=button]')]
        .filter(vis).filter(e => !e.closest('aside:not(.on)'))
        .map(e => { const r = e.getBoundingClientRect(); return {id: e.id || e.className || e.tagName, h: Math.round(r.height), w: Math.round(r.width), t: (e.textContent||'').trim().slice(0,14)}; })
        .filter(o => o.h < 44);
      const view = document.querySelector('.view.on');
      window.scrollTo(0, document.documentElement.scrollHeight);
      let mx = 0; view.querySelectorAll('*').forEach(e => { const r = e.getBoundingClientRect(); if (r.height > 0 && r.bottom > mx) mx = r.bottom; });
      const lr = {bottom: mx};
      const covered = Math.round(mx - document.getElementById('nav').getBoundingClientRect().top);
      const out = {hscroll: de.scrollWidth > de.clientWidth + 1, scrollW: de.scrollWidth, clientW: de.clientWidth,
                   navTop: Math.round(nav.top), lastBottom: lr ? Math.round(lr.bottom) : null, covered, small};
      window.scrollTo(0, 0); return out; }""")


with sync_playwright() as pw:
    # ============================================================== Part D matrix
    for (vw, vh) in [(390, 844), (1280, 800)]:
        for lang in ["mr", "hi", "en"]:
            b, ctx, page, errs = new_ctx(pw, vw, vh, lang, TOK_ROUTINE)
            row = {"viewport": f"{vw}x{vh}", "lang": lang, "checks": {}}
            tag = f"{vw}x{vh}-{lang}"
            settle(page)
            page.screenshot(path=str(SHOTS / f"{tag}-1-landing.png"))
            # scroll interpolation
            vals = []
            for y in (0, 80, 160, 240, 320, 400):
                page.evaluate(f"window.scrollTo(0,{y})"); page.wait_for_timeout(120)
                vals.append(page.evaluate("() => [getComputedStyle(document.getElementById('bg')).opacity, document.getElementById('top').className, getComputedStyle(document.getElementById('hero')).opacity]"))
            ops = [float(v[0]) for v in vals]
            row["checks"]["bg_opacity_by_scroll"] = ops
            row["checks"]["bg_monotonic_continuous"] = all(ops[i] >= ops[i + 1] for i in range(len(ops) - 1)) and ops[0] == 1.0 and ops[-1] == 0.0 and len({round(o, 2) for o in ops}) >= 5
            row["checks"]["header_switches_to_blue_after_midpoint"] = ("lt" not in vals[1][1]) and ("lt" in vals[-1][1])
            page.evaluate("window.scrollTo(0,330)"); page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / f"{tag}-2-scrolled.png"))
            page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(500)
            # language switching without reload / jump
            page.evaluate("window.__mark = 1")
            before = page.evaluate("() => { const r = document.getElementById('pill').getBoundingClientRect(), n = document.getElementById('nav').getBoundingClientRect(), h = document.getElementById('bReg').getBoundingClientRect(), k = document.getElementById('bTrk').getBoundingClientRect(); return [r.x, r.y, r.width, r.height, n.y, n.height, h.y, h.height, k.y, k.height].map(Math.round) }")
            other = {"mr": "hi", "hi": "en", "en": "mr"}[lang]
            page.click(f"#pill button[data-l={other}]"); page.wait_for_timeout(500)
            after = page.evaluate("() => { const r = document.getElementById('pill').getBoundingClientRect(), n = document.getElementById('nav').getBoundingClientRect(), h = document.getElementById('bReg').getBoundingClientRect(), k = document.getElementById('bTrk').getBoundingClientRect(); return [r.x, r.y, r.width, r.height, n.y, n.height, h.y, h.height, k.y, k.height].map(Math.round) }")
            st = page.evaluate("() => [window.__mark, document.documentElement.lang, document.getElementById('live').textContent, getComputedStyle(document.getElementById('pb')).transform, localStorage.getItem('ss_lang')]")
            row["checks"]["lang_switch_no_reload"] = st[0] == 1
            row["checks"]["lang_attr_updated"] = st[1] == other
            row["checks"]["aria_live_announced"] = bool(st[2].strip())
            row["checks"]["lang_persisted"] = st[4] == other
            row["checks"]["no_layout_jump_pill_nav"] = before == after
            page.click(f"#pill button[data-l={lang}]"); page.wait_for_timeout(500)
            # every tab
            tabs = {}
            for i, name in enumerate(["home", "complaints", "reports", "settings"]):
                page.click(f"#nav button:nth-of-type({i + 1})"); page.wait_for_timeout(700)
                m = metrics(page)
                m["aria_current"] = page.evaluate("() => [...document.querySelectorAll('#nav button')].map(b => b.getAttribute('aria-current'))")
                tabs[name] = m
                page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)"); page.wait_for_timeout(250)
                page.screenshot(path=str(SHOTS / f"{tag}-3-{name}-bottom.png"))
                page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(250)
                page.screenshot(path=str(SHOTS / f"{tag}-3-{name}.png"))
            row["checks"]["tabs"] = tabs
            row["checks"]["no_horizontal_scroll"] = not any(t["hscroll"] for t in tabs.values())
            row["checks"]["nav_never_covers_content"] = all((t["covered"] is None or t["covered"] <= 1) for t in tabs.values())
            row["checks"]["aria_current_on_active_tab"] = all(t["aria_current"][i] == "page" and t["aria_current"].count("page") == 1 for i, t in enumerate(tabs.values()))
            row["checks"]["touch_targets_lt_44"] = {k: t["small"] for k, t in tabs.items() if t["small"]}
            # timeline on the complaints tab
            page.click("#nav button:nth-of-type(2)"); page.wait_for_timeout(600)
            tl = page.evaluate("""() => { const s = [...document.querySelectorAll('#tlCard .st')];
              return {n: s.length, cls: s.map(e => e.className.replace(/\\s+/g,' ').trim()), pulse: s.filter(e => getComputedStyle(e.querySelector('i')).animationName.includes('pu')).length,
                      kb: s.every(e => e.tabIndex === 0 && e.getAttribute('role') === 'button'), titles: s.map(e => e.querySelector('h3').textContent),
                      dates: s.map(e => (e.querySelector('small')||{}).textContent || ''), ref: (document.querySelector('#tlCard .ref')||{}).textContent}; }""")
            row["checks"]["timeline_6_stages"] = tl["n"] == 6
            row["checks"]["timeline_single_pulse"] = tl["pulse"] <= 1
            row["checks"]["timeline_keyboard_ready"] = tl["kb"]
            row["checks"]["timeline_titles"] = tl["titles"]
            row["checks"]["timeline_stage_classes"] = tl["cls"]
            row["checks"]["ref_is_latin"] = bool(tl["ref"]) and tl["ref"].isascii()
            if lang in ("mr", "hi"):
                dated = [d for d in tl["dates"] if d]
                row["checks"]["devanagari_digits_in_dates"] = bool(dated) and all(any("\u0966" <= c <= "\u096f" for c in d) and not any(c.isascii() and c.isdigit() for c in d) for d in dated)
            # expand a stage by keyboard
            page.focus("#tlCard .st >> nth=0"); page.keyboard.press("Enter"); page.wait_for_timeout(250)
            row["checks"]["stage_expands_by_keyboard"] = page.evaluate("() => document.querySelector('#tlCard .st').getAttribute('aria-expanded')") == "true"
            row["checks"]["console_errors"] = errs[:5]
            b.close()
            R["matrix"].append(row)
            print("matrix", tag, "done", flush=True)

    # ============================================================== sensitive timeline (neutral label only)
    b, ctx, page, errs = new_ctx(pw, 390, 844, "en", TOK_SENS)
    settle(page)
    page.click("#nav button:nth-of-type(2)"); page.wait_for_timeout(700)
    titles = page.evaluate("() => [...document.querySelectorAll('#tlCard .st h3')].map(e => e.textContent)")
    descs = page.evaluate("() => [...document.querySelectorAll('#tlCard .st .sd')].map(e => e.textContent)")
    page.screenshot(path=str(SHOTS / "390x844-en-sensitive-timeline.png"), full_page=True)
    R["partD_sensitive"] = {"titles": titles, "descs": descs,
                            "neutral": titles[1:5] == ["Under officer review"] * 4, "console_errors": errs[:5]}
    b.close()

    # ============================================================== Part C in the browser
    def chat_open(page):
        page.click("#bReg"); page.wait_for_selector("#chat.on"); page.wait_for_timeout(500)

    # --- AI timeout (12 s) -> banner + Quick form with the typed text
    b, ctx, page, errs = new_ctx(pw, 390, 844, "en", TOK_NEW)
    settle(page)
    page.route("**/api/intake/chat", lambda route: None)   # never answers: the app's own 12 s timer must fire
    chat_open(page)
    typed = "Water tank overflowing near Station Road since morning"
    page.fill("#inp", typed)
    t0 = time.time(); page.click("#snd")
    page.wait_for_selector("#qf.on", timeout=20000)
    dt = round(time.time() - t0, 1)
    R["partC"]["ai_timeout"] = {"seconds_until_fallback": dt, "within_12_to_14s": 11.5 <= dt <= 13.5,
                                "text_preserved": typed in page.input_value("#qd"),
                                "banner": page.inner_text("#qfN"), "chat_closed": not page.evaluate("document.getElementById('chat').classList.contains('on')")}
    page.screenshot(path=str(SHOTS / "390x844-en-ai-timeout-fallback.png"))
    page.unroute("**/api/intake/chat")
    b.close()

    # --- empty / 5000 chars in the browser
    b, ctx, page, errs = new_ctx(pw, 390, 844, "mr", TOK_NEW)
    settle(page); chat_open(page)
    n_before = page.evaluate("document.querySelectorAll('#msgs .m').length")
    page.fill("#inp", "   "); page.click("#snd"); page.wait_for_timeout(400)
    empty_ignored = page.evaluate("document.querySelectorAll('#msgs .m').length") == n_before
    big = "पाणी " * 1000
    page.fill("#inp", big); page.click("#snd"); page.wait_for_timeout(600)
    kept = len(page.input_value("#inp")) == len(big)
    last = page.inner_text("#msgs .m:last-of-type")
    R["partC"]["empty_and_5000"] = {"empty_ignored": empty_ignored, "5000_text_kept_unchanged": kept, "reply": last[:80],
                                    "reply_is_marathi": any("\u0900" <= c <= "\u097f" for c in last)}
    b.close()

    # --- leave halfway, come back (refresh) -> chat restored; idempotency key persists
    b, ctx, page, errs = new_ctx(pw, 390, 844, "en", TOK_NEW)
    settle(page); chat_open(page)
    page.fill("#inp", "Streetlight is not working on my lane"); page.click("#snd")
    page.wait_for_function("document.querySelectorAll('#msgs .m.bot').length >= 2", timeout=15000)
    page.wait_for_timeout(500)
    before = page.evaluate("[...document.querySelectorAll('#msgs .m')].map(e => e.textContent.trim()).filter(t => t && t !== '…').length")
    page.reload(); page.wait_for_selector("#stCard .chip"); page.wait_for_timeout(800)
    chat_open(page)
    msgs = page.evaluate("[...document.querySelectorAll('#msgs .m')].map(e => e.textContent)")
    R["partC"]["leave_and_return"] = {"user_message_restored": any("Streetlight is not working" in m for m in msgs),
                                      "restored_notice": any("restored" in m.lower() for m in msgs), "bubbles_before": before, "bubbles_after": len(msgs)}
    b.close()

    # --- offline: complaint is queued (no invented reference), then sent once, idempotently
    b, ctx, page, errs = new_ctx(pw, 390, 844, "en", TOK_NEW)
    settle(page)
    page.route("**/api/grievances/submit", lambda route: route.abort())
    page.click("#bQF"); page.wait_for_selector("#qf.on"); page.wait_for_timeout(400)
    page.fill("#qd", "Garbage has not been collected on Station Road for a week"); page.fill("#ql", "Station Road")
    page.check("#qc"); page.click("#qs"); page.wait_for_timeout(1200)
    qtext = page.inner_text("#qres")
    pending = page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('ss_pend')).map(k => JSON.parse(localStorage.getItem(k)).length)")
    fabricated = "GRV-2026" in page.inner_text("body") and "GRV-2026" in qtext
    page.unroute("**/api/grievances/submit")
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(3000)
    pend_after = page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('ss_pend')).map(k => JSON.parse(localStorage.getItem(k)).length)")
    lst = requests.get(f"{BASE}/api/my/grievances?limit=100", headers={"Authorization": f"Bearer {TOK_NEW}"}).json()["items"]
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(1500)
    lst2 = requests.get(f"{BASE}/api/my/grievances?limit=100", headers={"Authorization": f"Bearer {TOK_NEW}"}).json()["items"]
    R["partC"]["offline_queue"] = {"queued_message_shown": "saved on this phone" in qtext.lower(), "no_invented_reference": not fabricated,
                                   "pending_before": pending, "pending_after_online": pend_after,
                                   "filed_once_after_reconnect": len(lst) == 1 and len(lst2) == 1,
                                   "reference_from_server": lst[0]["reference_no"] if lst else None}
    b.close()

R["partD_sensitive_ok"] = R["partD_sensitive"]["neutral"]
(OUT / "ui_check_results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps({"partC": R["partC"], "sensitive": R["partD_sensitive"]}, indent=1, ensure_ascii=False))
