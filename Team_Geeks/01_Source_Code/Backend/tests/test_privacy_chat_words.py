"""The privacy page states that chat words are stored, who sees them and how they are erased, in all languages."""
import re
from pathlib import Path

import pytest

KEYS = ("priv.collect.9", "priv.who.4", "priv.erase.0", "priv.erase.1")


@pytest.mark.parametrize("lang", ["mr", "hi", "en"])
def test_privacy_page_covers_saved_chat_words(lang):
    page = Path(f"app/static/pages/html/privacy.{lang}.html").read_text(encoding="utf-8")
    assert [k for k in KEYS if not re.search(rf'data-k="{re.escape(k)}">[^<]+<', page)] == []
