"""One scheduler across web processes: a PostgreSQL advisory lock, or a lock file for SQLite.

The operating system or the database drops the lock when the holder exits, so another process can take over.
"""
from __future__ import annotations

import logging
import os
import tempfile
import zlib
from hashlib import sha1

from sqlalchemy import text

from app.db.session import engine

logger = logging.getLogger(__name__)
LOCK_ID = zlib.crc32(b"shikayat-scheduler")


class SchedulerLock:
    def __init__(self, eng=None, path: str = ""):
        self.engine = eng or engine
        name = sha1(str(self.engine.url).encode()).hexdigest()[:12]      # one lock per database
        self.path = path or os.path.join(tempfile.gettempdir(), f"shikayat-scheduler-{name}.lock")
        self._conn = None
        self._file = None

    def hold(self) -> bool:
        """True if this process is (now) the leader. Safe to call on every tick."""
        try:
            return self._postgres() if self.engine.dialect.name == "postgresql" else self._lockfile()
        except Exception as exc:
            logger.warning("scheduler lock unavailable (%s)", type(exc).__name__)
            self.release()
            return False

    def _postgres(self) -> bool:
        if self._conn is not None:
            self._conn.execute(text("SELECT 1"))          # a lost connection means a lost lock
            return True
        conn = self.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        if conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_ID}).scalar():
            self._conn = conn
            return True
        conn.close()
        return False

    def _lockfile(self) -> bool:
        if self._file is not None:
            return True
        f = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._file = f
        return True

    def release(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            try:
                conn.invalidate()                          # closes the session, which frees the lock
                conn.close()
            except Exception:
                pass
        if self._file is not None:
            self._file.close()
            self._file = None
