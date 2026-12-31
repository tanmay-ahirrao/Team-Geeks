"""Helpers shared by the Track 8 tests: a tiny HTML parser and the paths of the generated pages."""
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PG = ROOT / "app/static/pages"
HTML_DIR = PG / "html"
PAGES = ["about", "how-it-works", "help", "contact", "privacy", "terms", "accessibility"]
LANGS = ["mr", "hi", "en"]
VOID = {"meta", "link", "img", "br", "input", "hr"}


class Doc(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.tags, self.stack, self.title, self._in_title = [], [], "", False
        self.text_in_main, self._main_depth = "", None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag == "title":
            self._in_title = True
        if tag not in VOID:
            self.stack.append(tag)
            if tag == "main":
                self._main_depth = len(self.stack)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "main":
            self._main_depth = None
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._main_depth is not None:
            self.text_in_main += data

    def find(self, tag):
        return [a for t, a in self.tags if t == tag]


def doc(name, lang):
    return Doc((HTML_DIR / f"{name}.{lang}.html").read_text(encoding="utf-8"))


def all_generated():
    return sorted(HTML_DIR.glob("*.html")) + [PG / "offline.html"]


PHONE = re.compile(r"(?<![\w.])(?:\+?\d[\d\s\-()]{6,}\d)(?![\w])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
URL = re.compile(r"https?://|www\.", re.I)
