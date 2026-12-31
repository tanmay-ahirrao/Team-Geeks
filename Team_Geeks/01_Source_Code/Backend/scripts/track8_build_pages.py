# -*- coding: utf-8 -*-
"""Track 8 generator. Reads scripts/track8_content.py and writes
  app/static/pages/html/<page>.<lang>.html   (7 information pages x 3 languages)
  app/static/pages/html/<error>.<lang>.html  (404, 403, 500, generic x 3 languages)
  app/static/pages/offline.html              (the page the service worker shows when a navigation fails)
  app/static/pages/js/pages-content.js       (every string in mr/hi/en, used by pages.js to switch language)
  app/static/pages/js/site-config.js         (ONLY if missing: placeholders; the team edits it, this script never overwrites it)
  app/static/app/js/i18n-info.js             (the two rows added to the citizen app)
  docs/track8/PLACEHOLDERS.md
Run it again after changing the content file or after the merger bumps the app version (the pages load the app's theme.js,
tokens.css and accessibility.css with the same ?v= as the app, because the service worker caches them under that exact URL).
    python scripts/track8_build_pages.py [--check]"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import track8_content as C  # noqa: E402

PG = ROOT / "app/static/pages"
LANGS = C.LANGS
PAGES_V = "1"          # ?v= of the Track 8 files themselves (bumped by the merger together with everything else)
APP_V = re.search(r"const V = '([^']+)'", (ROOT / "app/static/app/sw.js").read_text(encoding="utf-8")).group(1)
ORDER = ["about", "how-it-works", "help", "contact", "privacy", "terms", "accessibility"]
NAME = {"about": "p.about", "how-it-works": "p.how", "help": "p.help", "contact": "p.contact", "privacy": "p.privacy", "terms": "p.terms", "accessibility": "p.access"}
E = lambda s: html.escape(s, quote=True)            # noqa: E731
LANGNAME = {"mr": "मराठी", "hi": "हिन्दी", "en": "English"}
CFG_LINK = {"phone": "tel:", "email": "mailto:"}
used_cfg = {}          # cfg key -> set(page ids)


def t(key, lang):
    return C.S[key][lang]


def k(key, lang, tag, attrs="", cls=""):
    c = f' class="{cls}"' if cls else ""
    return f'<{tag}{c} data-k="{key}"{(" " + attrs) if attrs else ""}>{E(t(key, lang))}</{tag}>'


def head(pid, lang, title_key, desc_key, kind):
    robots = '<meta name="robots" content="noindex">\n' if kind in ("error", "offline") else ""
    canon = ""
    if kind == "page":
        canon = f'<link rel="canonical" href="/{pid}">\n' + "".join(
            f'<link rel="alternate" hreflang="{l}" href="/{pid}?lang={l}">\n' for l in LANGS)
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(t(title_key, lang))}</title>
<meta name="description" content="{E(t(desc_key, lang))}">
<meta name="theme-color" content="#123B67">
{robots}{canon}<link rel="icon" href="/static/app/icons/icon-192.png">
<script src="/static/app/js/theme.js?v={APP_V}"></script>
<script src="/static/pages/js/pages-boot.js?v={PAGES_V}"></script>
<link rel="stylesheet" href="/static/app/css/tokens.css?v={APP_V}">
<link rel="stylesheet" href="/static/pages/css/pages.css?v={PAGES_V}">
<link rel="stylesheet" href="/static/app/css/accessibility.css?v={APP_V}">
</head>
"""


ICON_BACK = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M15 6l-6 6 6 6"/></svg>'
ICON_PHONE = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/></svg>'


def header(lang, kind):
    if kind == "offline":
        sw = "".join(f'<button type="button" class="lg" data-l="{l}" lang="{l}" data-js hidden{" aria-pressed=" + chr(34) + ("true" if l == lang else "false") + chr(34)}>{LANGNAME[l]}</button>' for l in LANGS)
    else:
        sw = "".join(f'<a class="lg" href="?lang={l}" data-l="{l}" lang="{l}" hreflang="{l}"{" aria-current=" + chr(34) + "true" + chr(34) if l == lang else ""}>{LANGNAME[l]}</a>' for l in LANGS)
    return f"""<header class="pg-head"><div class="pg-in">
<a class="brand" href="/"><img src="/static/app/icons/icon-192.png" alt="" width="40" height="40">{k("brand", lang, "span")}</a>
<div class="lgs" role="group" data-ka="aria-label:langgroup" aria-label="{E(t('langgroup', lang))}">{sw}</div>
<a class="back" href="/">{ICON_BACK}{k("back", lang, "span")}</a>
</div></header>
"""


def footer(lang, kind):
    if kind == "offline":
        links = ""
    else:
        links = f'<nav aria-labelledby="ft-t"><h2 class="sr" id="ft-t" data-k="footnav">{E(t("footnav", lang))}</h2><ul class="ftl">' + "".join(
            f'<li><a href="/{p}" data-k="{NAME[p]}">{E(t(NAME[p], lang))}</a></li>' for p in ORDER) + \
            f'<li><a href="/staff" data-k="staff">{E(t("staff", lang))}</a></li></ul></nav>\n'
    return f"""<footer class="pg-foot"><div class="pg-in">
{links}<p class="ft-sos"><a href="tel:112" data-k="sos.line">{E(t("sos.line", lang))}</a></p>
</div></footer>
"""


def cfg_el(cfg, lang, page):
    used_cfg.setdefault(cfg, set()).add(page)
    if cfg in CFG_LINK:
        return f'<a class="ph" data-cfg="{cfg}" data-href="{CFG_LINK[cfg]}">{E(t("tbs", lang))}</a>'
    return f'<span class="ph" data-cfg="{cfg}">{E(t("tbs", lang))}</span>'


def ph_row(cfg, label_key, lang, page):
    return f'<p class="ph-row">{k(label_key, lang, "span", cls="ph-l")} {cfg_el(cfg, lang, page)}</p>'


def emerg(lang, big=False):
    return f"""<section class="emerg{' big' if big else ''}" aria-labelledby="em-t{'b' if big else ''}">
<div class="em-tx"><p class="em-t" id="em-t{'b' if big else ''}" data-k="sos.line">{E(t('sos.line', lang))}</p><p data-k="sos.note">{E(t('sos.note', lang))}</p></div>
<a class="btn-em" href="tel:112">{ICON_PHONE}{k('sos.btn', lang, 'span')}</a>
</section>"""


def stages(lang):
    li = "".join(f'<li><span class="n" aria-hidden="true">{i + 1}</span><div><strong data-k="stage.{i}">{E(t(f"stage.{i}", lang))}</strong>'
                 f'<span class="ds" data-k="stage.{i}.d">{E(t(f"stage.{i}.d", lang))}</span></div></li>' for i in range(6))
    return f'<ol class="stages" data-ka="aria-label:how.stages.diagram" aria-label="{E(t("how.stages.diagram", lang))}">{li}</ol>'


def storetable(lang):
    rows = ""
    for key, _w, _r in C.STORE:
        rows += (f'<tr><th scope="row" data-ka="data-label:th.key" data-label="{E(t("th.key", lang))}"><code>{E(key)}</code></th>'
                 f'<td data-ka="data-label:th.what" data-label="{E(t("th.what", lang))}" data-k="store.{key}.w">{E(t(f"store.{key}.w", lang))}</td>'
                 f'<td data-ka="data-label:th.when" data-label="{E(t("th.when", lang))}" data-k="store.{key}.r">{E(t(f"store.{key}.r", lang))}</td></tr>')
    return (f'<div class="tbl"><table><caption class="sr" data-k="priv.h.browser">{E(t("priv.h.browser", lang))}</caption><thead><tr>'
            f'<th scope="col" data-k="th.key">{E(t("th.key", lang))}</th><th scope="col" data-k="th.what">{E(t("th.what", lang))}</th>'
            f'<th scope="col" data-k="th.when">{E(t("th.when", lang))}</th></tr></thead><tbody>{rows}</tbody></table></div>')


def blocks(bl, lang, page):
    out = []
    for b in bl:
        kind = b[0]
        if kind == "h2":
            idattr = f' id="{b[1]}"' if b[1] else ""
            out.append(f'<h2{idattr} data-k="{b[2]}">{E(t(b[2], lang))}</h2>')
        elif kind == "p":
            out.append(k(b[1], lang, "p", cls=(b[2] if len(b) > 2 else "")))
        elif kind == "ul":
            out.append("<ul>" + "".join(f'<li data-k="{x}">{E(t(x, lang))}</li>' for x in b[1]) + "</ul>")
        elif kind == "ph":
            out.append(ph_row(b[1], b[2], lang, page))
        elif kind == "emerg":
            out.append(emerg(lang, big=len(b) > 1))
        elif kind == "stages":
            out.append(stages(lang))
        elif kind == "storetable":
            out.append(storetable(lang))
        elif kind == "legal":
            tag = k("legal", lang, "span", cls="tag")
            out.append(f'<p>{(k(b[1], lang, "span") + " ") if b[1] else ""}{tag}</p>')
        elif kind == "links":
            out.append(f'<p class="more">{k(b[1], lang, "span")} ' + " ".join(f'<a href="/{p}" data-k="{NAME[p]}">{E(t(NAME[p], lang))}</a>' for p in b[2]) + "</p>")
        elif kind == "faq":
            items = ""
            for n, ans in b[1]:
                inner = ""
                for a in ans:
                    if a[0] == "p":
                        inner += k(a[1], lang, "p")
                    elif a[0] == "ph":
                        inner += ph_row(a[1], a[2], lang, page)
                    elif a[0] == "link":
                        inner += f'<p><a href="/{a[1]}" data-k="{a[2]}">{E(t(a[2], lang))}</a></p>'
                items += f'<details><summary data-k="faq.{n}.q">{E(t(f"faq.{n}.q", lang))}</summary><div class="ans">{inner}</div></details>'
            out.append(f'<div class="faq">{items}</div>')
        elif kind == "errlinks":
            out.append('<ul class="btns"><li><a class="btn" href="/" data-k="err.go.app">%s</a></li><li><a class="btn sec" href="/help" data-k="err.go.help">%s</a></li>'
                       '<li><a class="btn sec" href="/contact" data-k="err.go.contact">%s</a></li></ul>' % (E(t("err.go.app", lang)), E(t("err.go.help", lang)), E(t("err.go.contact", lang))))
        elif kind == "offlinebtns":
            out.append('<p class="btns"><button type="button" class="btn" data-retry data-js hidden data-k="off.retry">%s</button> '
                       '<a class="btn sec" href="/" data-k="off.openapp">%s</a></p>' % (E(t("off.retry", lang)), E(t("off.openapp", lang))))
        else:
            raise ValueError(kind)
    return "\n".join(out)


def render(pid, spec, lang, kind):
    page = pid
    toc = ""
    if spec.get("toc"):
        items = "".join(f'<li><a href="#{b[1]}" data-k="{b[2]}">{E(t(b[2], lang))}</a></li>' for b in spec["blocks"] if b[0] == "h2" and b[1])
        toc = f'<nav class="toc" aria-labelledby="toc-t"><h2 id="toc-t" data-k="toc">{E(t("toc", lang))}</h2><ol>{items}</ol></nav>'
    crumbs = ""
    if kind == "page":
        crumbs = (f'<nav class="crumbs" aria-label="{E(t("crumbs", lang))}" data-ka="aria-label:crumbs"><ol><li><a href="/" data-k="home">{E(t("home", lang))}</a></li>'
                  f'<li><span aria-current="page" data-k="{spec["title"].replace(".title", ".h1")}">{E(t(spec["h1"], lang))}</span></li></ol></nav>')
    banner = (f'<div class="banner" role="note"><strong data-k="draft">{E(t("draft", lang))}</strong> <span data-k="draft.note">{E(t("draft.note", lang))}</span></div>' if spec.get("draft") else "")
    code = ""
    if spec.get("code"):
        code = f'<p class="errcode">{k("err.codelabel", lang, "span")}<span class="sr">: </span><b>{spec["code"]}</b></p>'
    body = (f'<body class="pg" data-page="{pid}" data-tk="{spec["title"]}" data-dk="{spec["desc"]}">\n'
            f'<a class="skip" href="#main" data-k="skip">{E(t("skip", lang))}</a>\n{header(lang, kind)}'
            f'<main id="main" tabindex="-1" class="pg-main">\n{crumbs}\n<h1 data-k="{spec["h1"]}">{E(t(spec["h1"], lang))}</h1>\n{code}{banner}\n{toc}\n'
            f'{blocks(spec["blocks"], lang, page)}\n</main>\n{footer(lang, kind)}'
            f'<p class="sr" id="live" role="status"></p>\n'
            f'<script src="/static/pages/js/site-config.js?v={PAGES_V}"></script>\n<script src="/static/pages/js/pages-content.js?v={PAGES_V}"></script>\n'
            f'<script src="/static/pages/js/pages.js?v={PAGES_V}"></script>\n</body>\n</html>\n')
    return head(pid, lang, spec["title"], spec["desc"], kind) + body


def content_js():
    strings = {l: {key: v[l] for key, v in C.S.items()} for l in LANGS}
    return ("/* GENERATED by scripts/track8_build_pages.py from scripts/track8_content.py. Do not edit by hand.\n"
            "   Marathi and Hindi were written by the assistant and are NOT reviewed by a native speaker (docs/track8/NATIVE_REVIEW.md). */\n"
            "window.PAGES_CONTENT = " + json.dumps({"langs": list(LANGS), "strings": strings}, ensure_ascii=False, indent=0) + ";\n")


def info_js():
    return ("/* GENERATED by scripts/track8_build_pages.py (strings: scripts/track8_content.py, APP). Adds the 'Help and information' card to Settings and the\n"
            "   Help - Privacy - Terms row on the welcome screen. Needs no change to the other citizen files: it watches <html lang>, which core.js sets on every render.\n"
            "   Marathi and Hindi: not reviewed by a native speaker. */\n"
            "(function () {\n  var T = " + json.dumps(C.APP, ensure_ascii=False) + ";\n"
            "  function ls() { try { var v = localStorage.getItem('ss_lang'); return T.title[v] ? v : 'mr'; } catch (e) { return 'mr'; } }\n"
            "  function set(id, txt) { var e = document.getElementById(id); if (e) e.textContent = txt; }\n"
            "  function fill(l) {\n    if (!T.title[l]) l = 'mr';\n"
            "    set('infT', T.title[l]); set('infP', T.text[l]); set('infH', T.help[l]);\n"
            "    ['about', 'how', 'contact', 'privacy', 'terms', 'access'].forEach(function (n, i) { set('infL' + i, T['l.' + n][l]); });\n"
            "    set('wlInfH', T['wl.help'][l]); set('wlInfP', T['wl.privacy'][l]); set('wlInfT', T['wl.terms'][l]);\n"
            "    var u = document.getElementById('wlInfo'); if (u) u.setAttribute('aria-label', T.aria[l]);\n"
            "    var s = document.getElementById('infL'); if (s) s.setAttribute('aria-label', T.aria[l]);\n  }\n"
            "  fill(ls());\n"
            "  if (window.MutationObserver) new MutationObserver(function () { fill(document.documentElement.lang); }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });\n"
            "})();\n")


SITE_CONFIG_KEYS = ["entity", "phone", "email", "address", "hours", "officerName", "officerRole", "helplines", "responseTimes", "privacyContact",
                    "rightsContact", "retention", "processors", "sensitiveProcessors", "governingLaw", "minAge", "termsContact", "accessibilityContact",
                    "lastReviewed", "hosting"]


def site_config_js():
    body = ",\n".join(f'  {key}: ""' for key in SITE_CONFIG_KEYS)
    return ("/* SINGLE SOURCE for everything the pages cannot know. Empty = the page shows \"To be supplied by the team\".\n"
            "   A value may be a string, or {mr:'',hi:'',en:''} when it differs by language. Phone and email become links on the Contact page.\n"
            "   Never put a guessed value here: see docs/track8/PLACEHOLDERS.md. */\nwindow.SITE_CONFIG = {\n" + body + "\n};\n")


def placeholders_md():
    desc = {"entity": "Legal name of the organisation that runs the service", "phone": "Team phone number", "email": "Team email address",
            "address": "Postal address", "hours": "Office hours", "officerName": "Grievance officer's name", "officerRole": "Grievance officer's role/title",
            "helplines": "Other helpline numbers (verify each; proposals in HELPLINES_TO_VERIFY.md)", "responseTimes": "Expected response times (only real SLA values)",
            "privacyContact": "Who to contact about privacy", "rightsContact": "How to ask to see/correct/delete personal data",
            "retention": "How long each kind of data is kept and how it is deleted (PRD section 8)", "processors": "Which outside services are really switched on in this deployment",
            "sensitiveProcessors": "Whether text of sensitive complaints is sent to outside AI services (never checked, see docs/security/FINDINGS.md)",
            "governingLaw": "Governing law and jurisdiction (lawyer)", "minAge": "Minimum age to use the service (lawyer)", "termsContact": "Who to contact about the terms",
            "accessibilityContact": "Who to contact for accessibility help", "lastReviewed": "Date the Privacy and Terms drafts were last reviewed",
            "hosting": "Hosting/domain (not shown on any page yet; reserved for robots.txt/sitemap.xml templates)"}
    lines = ["# Placeholders (generated)", "", "Edit `app/static/pages/js/site-config.js`. Empty values show \"To be supplied by the team\" on the page. Never guess.", "",
             "| Key | Shown on | What the team must supply |", "|---|---|---|"]
    for key in SITE_CONFIG_KEYS:
        pages = ", ".join(f"/{p}" for p in ORDER if p in used_cfg.get(key, ()))
        lines.append(f"| `{key}` | {pages or '(not shown yet)'} | {desc[key]} |")
    return "\n".join(lines) + "\n"


def native_review_md():
    lines = ["# Strings that need native review (generated)", "",
             "All Marathi and Hindi text was written by the assistant. **None of it has been reviewed by a native speaker.** English is the reference.",
             "Edit `scripts/track8_content.py`, then run `python scripts/track8_build_pages.py`. Terms that need a decision, not just a check: "
             "\"संवेदनशील\" (sensitive), \"निराकरण/समाधान\" (resolution; copied from the app), \"कूटबद्ध\" (encrypted), \"हॅश/हैश\" (hash), \"एआय/एआई\" (AI).", "",
             "| Key | English | Marathi | Hindi |", "|---|---|---|---|"]
    esc = lambda x: x.replace("|", "\\|").replace("\n", " ")           # noqa: E731
    for key, v in C.S.items():
        lines.append(f"| `{key}` | {esc(v['en'])} | {esc(v['mr'])} | {esc(v['hi'])} |")
    for key, v in C.APP.items():
        lines.append(f"| `app:{key}` | {esc(v['en'])} | {esc(v['mr'])} | {esc(v['hi'])} |")
    return "\n".join(lines) + "\n"


def outputs():
    out = {}
    for pid in ORDER:
        for lang in LANGS:
            out[f"app/static/pages/html/{pid}.{lang}.html"] = render(pid, C.PAGES[pid], lang, "page")
    for eid, spec in C.ERRORS.items():
        if spec.get("offline"):
            continue
        for lang in LANGS:
            out[f"app/static/pages/html/{eid}.{lang}.html"] = render(eid, spec, lang, "error")
    out["app/static/pages/offline.html"] = render("offline", C.ERRORS["offline"], "mr", "offline")
    out["app/static/pages/js/pages-content.js"] = content_js()
    out["app/static/app/js/i18n-info.js"] = info_js()
    out["docs/track8/PLACEHOLDERS.md"] = placeholders_md()
    out["docs/track8/NATIVE_REVIEW.md"] = native_review_md()
    return out


def main():
    check = "--check" in sys.argv
    bad = []
    for rel, text in outputs().items():
        p = ROOT / rel
        if check:
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                bad.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    sc = PG / "js/site-config.js"
    if not check and not sc.exists():
        sc.parent.mkdir(parents=True, exist_ok=True)
        sc.write_text(site_config_js(), encoding="utf-8")
    if check:
        if bad:
            print("OUT OF DATE (run python scripts/track8_build_pages.py):", *bad, sep="\n  ")
            sys.exit(1)
        print("generated files are up to date")
    else:
        print("written", len(outputs()), "files; app version in pages:", APP_V)


if __name__ == "__main__":
    main()
