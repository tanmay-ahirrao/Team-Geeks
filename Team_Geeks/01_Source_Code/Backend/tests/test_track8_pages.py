"""Track 8: the information pages. Static structure, three languages, no scripts that a strict CSP would block, content with JavaScript off."""
import json
import re
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.track8_util import HTML_DIR, LANGS, PAGES, PG, ROOT, Doc, all_generated, doc

client = TestClient(app)
SW = (ROOT / "app/static/app/sw.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("suffix", ["", "/"])
def test_every_page_route_is_html_200(page, suffix):
    r = client.get(f"/{page}{suffix}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.headers["content-language"] == "mr" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert client.head(f"/{page}{suffix}").status_code == 200


@pytest.mark.parametrize("page", PAGES)
def test_language_query_serves_that_language_without_javascript(page):
    for lang in LANGS:
        r = client.get(f"/{page}?lang={lang}")
        assert f'<html lang="{lang}">' in r.text and r.headers["content-language"] == lang
    assert '<html lang="mr">' in client.get(f"/{page}?lang=xx").text      # unknown value: the default


def test_titles_are_unique_per_page_and_language_and_descriptions_exist():
    seen = set()
    for p in PAGES:
        for l in LANGS:
            d = doc(p, l)
            assert d.title.strip() and d.title not in seen, (p, l)
            seen.add(d.title)
            assert any(a.get("name") == "description" and len(a.get("content", "")) > 20 for a in d.find("meta")), (p, l)
            canon = [a for a in d.find("link") if a.get("rel") == "canonical"]
            assert canon and canon[0]["href"] == f"/{p}", (p, l)
            assert not any(a.get("name") == "robots" for a in d.find("meta")), "information pages are indexable"


@pytest.mark.parametrize("path", [p for p in all_generated()], ids=lambda p: p.name)
def test_structure_landmarks_skip_link_lang_one_h1(path):
    d = Doc(path.read_text(encoding="utf-8"))
    lang = (path.stem.split(".")[-1] if path.name != "offline.html" else "mr")
    html_tag = [a for t, a in d.tags if t == "html"][0]
    assert html_tag["lang"] == lang
    names = [t for t, _ in d.tags]
    assert names.count("h1") == 1 and names.count("main") == 1 and names.count("header") == 1 and names.count("footer") == 1
    skip = [a for t, a in d.tags if t == "a" and "skip" in a.get("class", "")]
    assert skip and skip[0]["href"] == "#main" and [a for t, a in d.tags if t == "main"][0]["id"] == "main"
    levels = [int(t[1]) for t in names if re.fullmatch(r"h[1-6]", t)]
    assert levels[0] == 1 and all(b - a <= 1 for a, b in zip(levels, levels[1:])), levels      # headings in order
    assert any(a.get("name") == "viewport" for a in d.find("meta"))


@pytest.mark.parametrize("path", all_generated(), ids=lambda p: p.name)
def test_no_external_resources_no_inline_script_or_handlers_or_style(path):
    text = path.read_text(encoding="utf-8")
    d = Doc(text)
    for t, a in d.tags:
        if t == "script":
            assert a.get("src", "").startswith("/static/"), a
        if t == "link" and a.get("rel") in ("stylesheet", "icon"):
            assert a["href"].startswith("/static/"), a
        assert not any(k.startswith("on") for k in a), (t, a)
        assert "style" not in a, (t, a)
    assert "<style" not in text and "fonts.googleapis" not in text and "http://" not in text and "https://" not in text


def test_app_files_borrowed_by_the_pages_use_the_same_version_as_the_service_worker():
    v = re.search(r"const V = '([^']+)'", SW).group(1)
    for path in all_generated():
        text = path.read_text(encoding="utf-8")
        for f in ("js/theme.js", "css/tokens.css", "css/accessibility.css"):
            assert f"/static/app/{f}?v={v}" in text, (path.name, f)


def test_head_loads_theme_and_boot_script_before_the_stylesheets():
    for path in all_generated():
        head = path.read_text(encoding="utf-8").split("</head>")[0]
        assert head.index("theme.js") < head.index("pages-boot.js") < head.index("tokens.css") < head.index("pages.css") < head.index("accessibility.css")


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("lang", LANGS)
def test_content_is_in_the_html_for_javascript_off(page, lang):
    d = doc(page, lang)
    assert len(d.text_in_main.strip()) > 300
    assert "tel:112" in (HTML_DIR / f"{page}.{lang}.html").read_text(encoding="utf-8")


def _strings():
    raw = (PG / "js/pages-content.js").read_text(encoding="utf-8")
    return json.loads(raw[raw.index("{"): raw.rindex("};") + 1])["strings"]


def test_every_string_exists_in_marathi_hindi_and_english():
    s = _strings()
    assert set(s) == set(LANGS) and set(s["mr"]) == set(s["hi"]) == set(s["en"])
    empty = [(l, k) for l in LANGS for k, v in s[l].items() if not v.strip()]
    assert not empty, empty
    assert any("\u0900" <= c <= "\u097f" for c in s["mr"]["about.lead"]) and any("\u0900" <= c <= "\u097f" for c in s["hi"]["about.lead"])
    assert not any("\u0900" <= c <= "\u097f" for c in s["en"]["about.lead"])
    # the stage names are exactly the names the app uses
    app_i18n = (ROOT / "app/static/app/js/i18n.js").read_text(encoding="utf-8")
    for l in LANGS:
        for i in range(6):
            assert s[l][f"stage.{i}"] in app_i18n, (l, i, s[l][f"stage.{i}"])


def test_every_data_k_key_in_the_html_has_a_string_and_matches_the_default_language_text():
    s = _strings()
    for path in all_generated():
        lang = path.stem.split(".")[-1] if path.name != "offline.html" else "mr"
        text = path.read_text(encoding="utf-8")
        for key in re.findall(r'data-k="([^"]+)"', text):
            assert key in s[lang], (path.name, key)
        for key in re.findall(r'data-(?:tk|dk)="([^"]+)"', text):
            assert key in s[lang]


@pytest.mark.parametrize("lang,phrase", [("mr", "मसुदा: वकिलांनी तपासलेला नाही"), ("hi", "मसौदा: वकील द्वारा जाँचा नहीं गया"), ("en", "Draft, not reviewed by a lawyer")])
@pytest.mark.parametrize("page", ["privacy", "terms"])
def test_privacy_and_terms_carry_the_draft_banner_in_every_language(page, lang, phrase):
    assert phrase in doc(page, lang).text_in_main
    assert 'role="note"' in (HTML_DIR / f"{page}.{lang}.html").read_text(encoding="utf-8")


def test_other_pages_do_not_claim_to_be_drafts_and_no_page_claims_conformance_or_law():
    for p in PAGES:
        for l in LANGS:
            text = doc(p, l).text_in_main
            if p not in ("privacy", "terms"):
                assert "lawyer" not in text.lower()
            assert not re.search(r"WCAG|GDPR|DPDP|IT Act|ISO ?27001|certified", text, re.I), (p, l)
        assert "does not claim conformance" in doc("accessibility", "en").text_in_main


def test_terms_marks_paragraphs_that_need_a_lawyer():
    assert doc("terms", "en").text_in_main.count("Needs legal review") >= 6


def test_toc_pages_have_working_anchors_and_staff_and_emergency_in_the_footer():
    for p in ("how-it-works", "privacy", "terms"):
        d = doc(p, "en")
        ids = {a["id"] for _, a in d.tags if "id" in a}
        toc = [a["href"][1:] for t, a in d.tags if t == "a" and a.get("href", "").startswith("#") and a["href"] != "#main"]
        assert len(toc) >= 6 and all(x in ids for x in toc), p
    text = (HTML_DIR / "about.en.html").read_text(encoding="utf-8")
    foot = text[text.index("<footer"):]
    for href in [f"/{p}" for p in PAGES] + ["/staff", "tel:112"]:
        assert f'href="{href}"' in foot, href


def test_link_checker_internal_links_and_anchors_resolve():
    ids_by_path = {}
    for p in PAGES:
        d = doc(p, "mr")
        ids_by_path[f"/{p}"] = {a["id"] for _, a in d.tags if "id" in a}
    for path in all_generated():
        for t, a in Doc(path.read_text(encoding="utf-8")).tags:
            href = a.get("href") if t == "a" else None
            if not href or href.startswith("tel:") or href.startswith("?"):
                continue                                                   # ?lang=xx points at the same page
            base, _, frag = href.partition("#")
            base = base.partition("?")[0]
            if base == "":
                own = {a["id"] for _, a in Doc(path.read_text(encoding="utf-8")).tags if "id" in a}
                assert frag in own, (path.name, href)
                continue
            assert href.startswith("/"), (path.name, href)
            r = client.get(base)
            assert r.status_code == 200, (path.name, href, r.status_code)
            if frag:
                assert frag in ids_by_path[base], (path.name, href)
    # static files referenced by the pages
    for path in all_generated():
        for src in re.findall(r'(?:src|href)="(/static/[^"]+)"', path.read_text(encoding="utf-8")):
            assert client.get(src).status_code == 200, src


def test_tel_112_on_contact_footer_and_404():
    assert 'href="tel:112"' in client.get("/contact").text
    assert 'href="tel:112"' in client.get("/nope", headers={"accept": "text/html"}).text
    assert "112" in doc("contact", "en").text_in_main


def test_generated_files_are_up_to_date():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/track8_build_pages.py"), "--check"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


def test_sw_precaches_the_pages_and_never_the_api():
    for u in ("'/about'", "'/privacy'", "OFFLINE = '/static/pages/offline.html'", "caches.match(OFFLINE)", "ignoreSearch"):
        assert u in SW
    import re as _re
    app = (ROOT / "app/static/app/index.html").read_text(encoding="utf-8")
    assert _re.search(r"const V = '%s'" % _re.escape(_re.search(r"theme\.js\?v=([0-9.]+)", app).group(1)), SW)   # same version as the app (set once at merge)
    assert "url.pathname.startsWith('/api/')" in SW


def test_offline_and_error_pages_are_noindex_and_pages_are_not():
    for path in all_generated():
        robots = [a for a in Doc(path.read_text(encoding="utf-8")).find("meta") if a.get("name") == "robots"]
        assert bool(robots) == (path.name.split(".")[0] not in PAGES), path.name
