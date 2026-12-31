"""Last voice failure per provider, kept in memory for the admin diagnostics endpoint (error codes themselves live in sarvam.py / tts.py)."""


# Last failure per provider (kind: "stt" | "tts"), kept in memory per worker for the admin diagnostics page.
import threading
from datetime import datetime, timezone

_last: dict = {}
_lock = threading.Lock()


def record_failure(kind: str, status: int, code: str) -> None:
    with _lock:
        _last[kind] = {"status": status, "code": code, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def last_failures() -> dict:
    with _lock:
        return {k: dict(v) for k, v in _last.items()}
