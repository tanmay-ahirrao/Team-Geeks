"""Buttons on the staff page call window[name]; a `const` handler is not on window, so the click does nothing."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def test_every_const_button_handler_is_put_on_window():
    app = (STATIC / "staff_app.js").read_text(encoding="utf-8")
    pages = app + (STATIC / "staff.html").read_text(encoding="utf-8") + "".join(
        p.read_text(encoding="utf-8") for p in (STATIC / "staff_plugins").glob("*.js"))
    used = set(re.findall(r'data-(?:click|change|enter)=\\?["\']([A-Za-z_]\w*)', pages))
    consts = set(re.findall(r"^(?:const|let)\s+([A-Za-z_]\w*)\s*=", app, re.M))
    exposed = set()
    for block in re.findall(r"Object\.assign\(window,\s*\{([^}]*)\}", app):
        exposed |= set(re.findall(r"\w+", block))
    assert used and (used & consts) - exposed == set()
