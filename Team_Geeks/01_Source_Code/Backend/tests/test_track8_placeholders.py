"""Track 8: no invented contact details. Every unknown lives in site-config.js and shows a visible "To be supplied by the team" marker."""
import re

from tests.track8_util import EMAIL, HTML_DIR, LANGS, PAGES, PG, PHONE, ROOT, URL, all_generated, doc

CFG = (PG / "js/site-config.js").read_text(encoding="utf-8")
ALLOWED_HREF = re.compile(r"^(/|/(about|how-it-works|help|contact|privacy|terms|accessibility|staff)(#[\w-]+)?|#[\w-]+|tel:112|\?lang=(mr|hi|en)|/(about|how-it-works|help|contact|privacy|terms|accessibility)\?lang=(mr|hi|en)|/static/[\w./?=-]+)$")


def test_site_config_has_a_key_for_every_placeholder_on_a_page():
    values = re.findall(r"^\s+(\w+): (.*?),?$", CFG, re.M)
    assert values      # values are supplied by the team, never guessed (docs/track8/PLACEHOLDERS.md)
    keys = {k for k, _ in values}
    for path in all_generated():
        for key in re.findall(r'data-cfg="(\w+)"', path.read_text(encoding="utf-8")):
            assert key in keys, (path.name, key)


def test_every_placeholder_is_visible_text_not_only_colour():
    for p in PAGES:
        for l in LANGS:
            text = (HTML_DIR / f"{p}.{l}.html").read_text(encoding="utf-8")
            marked = re.findall(r'<(?:span|a) class="ph" data-cfg="(\w+)"[^>]*>([^<]+)<', text)
            tbs = {"mr": "टीमकडून पुरवले जाणे बाकी", "hi": "टीम द्वारा उपलब्ध कराया जाना बाकी", "en": "To be supplied by the team"}[l]
            assert all(t == tbs for _, t in marked), (p, l)
    assert len(re.findall(r"data-cfg=", (HTML_DIR / "contact.en.html").read_text(encoding="utf-8"))) >= 7


def test_no_literal_phone_email_or_url_in_any_page_or_string():
    allow_phone = {"112"}
    texts = [p.read_text(encoding="utf-8") for p in all_generated()] + [(PG / "js/pages-content.js").read_text(encoding="utf-8"),
             (ROOT / "app/static/app/js/i18n-info.js").read_text(encoding="utf-8")]
    for text in texts:
        visible = re.sub(r"<[^>]+>", " ", text) if text.lstrip().startswith("<!doctype") else text
        assert not EMAIL.search(visible), EMAIL.search(visible)
        assert not URL.search(visible), URL.search(visible)
        for m in PHONE.findall(visible):
            digits = re.sub(r"\D", "", m)
            assert digits in allow_phone or len(digits) < 7, m
    # every href on every page is on the allow-list (112, /staff, the app's own paths)
    for path in all_generated():
        for href in re.findall(r'(?<![-\w])href="([^"]+)"', path.read_text(encoding="utf-8")):
            assert ALLOWED_HREF.match(href), (path.name, href)


def test_no_helpline_number_other_than_112_appears_on_any_page():
    for path in all_generated():
        text = re.sub(r"<[^>]+>", " ", path.read_text(encoding="utf-8"))
        for n in ("100", "101", "102", "108", "1098", "181", "1091", "1930"):
            assert not re.search(rf"(?<!\d){n}(?!\d)", text), (path.name, n)


def test_placeholders_doc_lists_every_key():
    doc_text = (ROOT / "docs/track8/PLACEHOLDERS.md").read_text(encoding="utf-8")
    for key in re.findall(r"^\s+(\w+): \"\"", CFG, re.M):
        assert f"`{key}`" in doc_text, key


def test_no_analytics_or_tracking_in_pages():
    for path in all_generated():
        text = path.read_text(encoding="utf-8")
        srcs = re.findall(r'<script[^>]*src="([^"]+)"', text)
        assert srcs and all(re.match(r"/static/(app/js/theme\.js|pages/js/[\w-]+\.js)\?v=[\d.]+$", s) for s in srcs), srcs
        assert not re.search(r"<(img|iframe|embed|object)[^>]+src=\"(?!/static/app/icons/)", text)       # no tracking pixel or frame
