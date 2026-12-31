"""The citizen page since v27.1 is index.html plus css/ and js/ files. Tests that look for text in 'the page' read all of them."""
import pathlib
import re

APP = pathlib.Path(__file__).resolve().parent.parent / "app/static/app"


def refs(html):
    """(css files, js files) in the order index.html loads them, without the ?v= part."""
    css = re.findall(r'<link rel="stylesheet" href="/static/app/css/([^"?]+)', html)
    js = re.findall(r'<script src="/static/app/js/([^"?]+)', html)
    return css, js


def read_all():
    html = (APP / "index.html").read_text(encoding="utf-8")
    css, js = refs(html)
    return "\n".join([html] + [(APP / "css" / f).read_text(encoding="utf-8") for f in css]
                     + [(APP / "js" / f).read_text(encoding="utf-8") for f in js])
