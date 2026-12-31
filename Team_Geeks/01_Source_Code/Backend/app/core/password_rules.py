"""Blocking password rules for citizens. Length (8+) is checked by the request models.
Character types are deliberately not required."""
import re
from typing import Optional

COMMON = frozenset("""password password1 password123 passw0rd p@ssw0rd p@ssword 12345678 123456789 1234567890
qwerty123 qwertyuiop abcd1234 abcdefgh iloveyou welcome1 welcome123 letmein123 admin123 india123""".split())


def password_problem(password: str, username: str = "", full_name: str = "") -> Optional[str]:
    low = password.strip().lower()
    if low in COMMON or len(set(low)) <= 1:
        return "password_too_common"
    words = [(username or "").lower()] + re.split(r"\s+", (full_name or "").lower())
    if any(len(w) > 2 and w in low for w in words):
        return "password_has_name"
    return None
