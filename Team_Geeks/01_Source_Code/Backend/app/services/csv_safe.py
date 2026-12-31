"""One spreadsheet formula-injection guard for every CSV the app writes."""
from typing import Any

_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")     # the last four: full-width = + - @


def cell(v: Any) -> Any:
    """Text that starts with = + - @ tab CR LF is prefixed with an apostrophe so Excel/Sheets show it as text."""
    if isinstance(v, str) and v.startswith(_PREFIXES):
        return "'" + v
    return v
