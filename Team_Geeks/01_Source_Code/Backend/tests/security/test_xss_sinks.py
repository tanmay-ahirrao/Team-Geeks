"""Static guard: no new HTML-injection sink and no inline script or inline handler on either page.
A new innerHTML-style line must be justified: raise the number below in the same change and describe it in docs/security/XSS_SINKS.md."""
import glob, re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
SINK = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|setTimeout\(['\"`]")
ALLOWED = {
    "app/js/account.js": 2,
    "staff_plugins/field.js": 2,
    "app/js/chat.js": 4,
    "app/js/complaints.js": 3,
    "app/js/core.js": 9,
    "app/js/email.js": 4,
    "app/js/home.js": 1,
    "app/js/location.js": 4,
    "app/js/notifications.js": 1,
    "app/js/quickform.js": 4,
    "app/js/reports.js": 3,
    "app/js/similar.js": 4,
    "app/js/welcome.js": 1,
    "app/js/shared.js": 1,
    "app/js/homepage.js": 3,
    "app/js/chatui.js": 1,
    "app/js/views.js": 3,
    "staff_app.js": 36,
    "staff_plugins/dashboard.js": 5
}


def _files():
    return sorted(glob.glob(str(STATIC / "app/js/*.js")) + [str(STATIC / "staff_app.js")] + glob.glob(str(STATIC / "staff_plugins/*.js")))


def test_sink_lines_do_not_grow_and_new_files_have_none():
    found = {}
    for f in _files():
        n = sum(1 for line in open(f, encoding="utf-8") if SINK.search(line))
        if n:
            found[Path(f).relative_to(STATIC).as_posix()] = n
    for name, n in found.items():
        assert name in ALLOWED, f"{name} has {n} HTML-injection sink line(s) and is not on the allow-list"
        assert n <= ALLOWED[name], f"{name}: {n} sink lines, allowed {ALLOWED[name]}"


def test_no_eval_or_function_constructor_anywhere():
    for f in _files():
        text = open(f, encoding="utf-8").read()
        assert not re.search(r"\beval\(|new Function\(", text), f


def test_pages_have_no_inline_script_or_inline_handlers():
    for page in ("staff.html", "app/index.html"):
        html = (STATIC / page).read_text(encoding="utf-8")
        for m in re.finditer(r"<script\b([^>]*)>", html):
            assert "src=" in m.group(1), f"{page}: inline <script> found"
        assert not re.search(r"\son(click|change|keydown|keyup|input|submit|load|error|mouse\w+)\s*=", html), f"{page}: inline event handler"
        assert "javascript:" not in html.lower(), f"{page}: javascript: URL"


def test_script_generated_markup_has_no_inline_handlers():
    for f in _files():
        text = open(f, encoding="utf-8").read()
        assert not re.search(r"\son(click|change|keydown|keyup|input|submit|error|load)=", text), f


def test_esc_escapes_the_single_quote():
    js = (STATIC / "app/js/chat.js").read_text(encoding="utf-8")
    line = next(l for l in js.splitlines() if l.startswith("const esc="))
    assert "&#39;" in line and "&quot;" in line and "&lt;" in line and "&amp;" in line
