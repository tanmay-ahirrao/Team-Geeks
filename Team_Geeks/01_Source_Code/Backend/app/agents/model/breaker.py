"""Circuit breaker and client-side rate limiter for the model client. Clock is injectable for tests."""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable, Deque


class CircuitBreaker:
    """closed -> (N consecutive failures) -> open for `open_seconds` -> half-open (one trial call) -> closed on success."""

    def __init__(self, failures: int = 5, open_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.failures_to_open, self.open_seconds, self._clock = max(1, failures), open_seconds, clock
        self._fails = 0
        self._opened_at = None
        self._trial_out = False
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "closed"
            return "half_open" if self._clock() - self._opened_at >= self.open_seconds else "open"

    def allow(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return True
            if self._clock() - self._opened_at < self.open_seconds:
                return False
            if self._trial_out:                  # half-open: exactly one trial call at a time
                return False
            self._trial_out = True
            return True

    def record_success(self) -> None:
        with self._lock:
            self._fails, self._opened_at, self._trial_out = 0, None, False

    def record_failure(self) -> None:
        with self._lock:
            self._trial_out = False
            self._fails += 1
            if self._fails >= self.failures_to_open or self._opened_at is not None:
                self._opened_at = self._clock()

    @property
    def consecutive_failures(self) -> int:
        return self._fails


class RateLimiter:
    """At most `per_minute` calls in any 60 s. Never sleeps: an over-limit call is refused so an agent falls back at once."""

    def __init__(self, per_minute: int = 30, clock: Callable[[], float] = time.monotonic):
        self.per_minute, self._clock = max(1, per_minute), clock
        self._hits: Deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            now = self._clock()
            while self._hits and now - self._hits[0] >= 60.0:
                self._hits.popleft()
            if len(self._hits) >= self.per_minute:
                return False
            self._hits.append(now)
            return True
