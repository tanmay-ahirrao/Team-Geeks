"""Rate limiter, client-IP resolution and per-username login delay.

State is per process unless REDIS_URL is set. With N gunicorn workers and no Redis the effective limit is
roughly N x the configured value (see gunicorn.conf.py for N). If Redis is configured but unreachable the
code falls back to the in-memory counters for that call and logs a warning (it never blocks all traffic).
"""
import ipaddress, logging, math, os, threading, time
from collections import defaultdict, deque
from contextlib import contextmanager
import jwt
from fastapi import HTTPException, Request
from fastapi.security.utils import get_authorization_scheme_param

from app.core.config import settings

logger = logging.getLogger("app.ratelimit")
_redis = None
_redis_url = None


def _r():
    """Shared Redis client, or None when REDIS_URL is empty / the redis package or server is missing."""
    global _redis, _redis_url
    url = (settings.REDIS_URL or "").strip()
    if not url:
        return None
    if _redis is None or _redis_url != url:
        try:
            import redis
            _redis = redis.Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3, decode_responses=True)
            _redis_url = url
        except Exception:
            logger.warning("REDIS_URL is set but the redis client could not be created; using in-memory limits")
            return None
    return _redis


class SlidingWindowLimiter:
    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_gc = time.monotonic()

    def _check_memory(self, key: str, limit: int, window: float) -> int:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])))
            q.append(now)
            if now - self._last_gc > 300:  # drop idle keys so memory can't grow forever
                for k in [k for k, v in self._hits.items() if not v or v[-1] < now - window]:
                    del self._hits[k]
                self._last_gc = now
        return 0

    def check(self, key: str, limit: int, window: float = 60.0) -> int:
        """Returns 0 if allowed, else seconds to wait."""
        r = _r()
        if r is not None:
            try:
                k = f"rl:{key}"
                n = r.incr(k)
                if n == 1:
                    r.expire(k, int(window))
                if n > limit:
                    return max(1, int(r.ttl(k)))
                return 0
            except Exception:
                logger.warning("Redis unavailable; using in-memory rate limit for this call")
        return self._check_memory(key, limit, window)


    def peek(self, key: str, limit: int, window: float = 60.0) -> int:
        """Like check(), but records nothing."""
        r = _r()
        if r is not None:
            try:
                k = f"rl:{key}"
                return max(1, int(r.ttl(k))) if int(r.get(k) or 0) >= limit else 0
            except Exception:
                logger.warning("Redis unavailable; using in-memory rate limit for this call")
        now = time.monotonic()
        with self._lock:
            live = [t for t in self._hits.get(key, ()) if t > now - window]
        return max(1, int(window - (now - live[0]))) if len(live) >= limit else 0


limiter = SlidingWindowLimiter()


# ---- login delay per username (temporary, so an attacker cannot lock a victim out for good) ----
_fails = defaultdict(list)
_fails_lock = threading.Lock()
MAX_DELAY_S = 300


def _delay_for(count: int) -> int:
    over = count - settings.LOGIN_FAILS_BEFORE_DELAY
    return 0 if over < 0 else min(MAX_DELAY_S, 2 ** over)


def login_wait(username: str) -> int:
    """Seconds the caller must wait before another attempt for this username (0 = go ahead)."""
    key = username.strip().lower()
    r = _r()
    if r is not None:
        try:
            return max(0, int(r.ttl(f"lk:{key}")))
        except Exception:
            logger.warning("Redis unavailable; using in-memory login delay")
    now = time.monotonic()
    with _fails_lock:
        ts = [t for t in _fails.get(key, []) if t > now - settings.LOGIN_FAIL_WINDOW_S]
        _fails[key] = ts
        if not ts:
            _fails.pop(key, None)
            return 0
        return max(0, math.ceil(_delay_for(len(ts)) - (now - ts[-1])))


def login_failed(username: str) -> None:
    key = username.strip().lower()
    r = _r()
    if r is not None:
        try:
            n = r.incr(f"lf:{key}")
            if n == 1:
                r.expire(f"lf:{key}", settings.LOGIN_FAIL_WINDOW_S)
            d = _delay_for(int(n))
            if d:
                r.setex(f"lk:{key}", d, "1")
            return
        except Exception:
            logger.warning("Redis unavailable; using in-memory login delay")
    with _fails_lock:
        _fails[key].append(time.monotonic())


def login_ok(username: str) -> None:
    key = username.strip().lower()
    r = _r()
    if r is not None:
        try:
            r.delete(f"lf:{key}", f"lk:{key}")
        except Exception:
            pass
    with _fails_lock:
        _fails.pop(key, None)


# ---- client IP ----
def _networks():
    out = []
    for part in (settings.TRUSTED_PROXIES or os.getenv("TRUSTED_PROXIES", "")).split(","):
        part = part.strip()
        if part:
            try:
                out.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                logger.warning("Ignoring invalid TRUSTED_PROXIES entry")
    return out


def _is_trusted(ip: str, nets) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in nets)


def client_ip(request: Request) -> str:
    """Client IP. X-Forwarded-For is client-controlled, so it is used only when the direct peer is a trusted proxy
    (TRUSTED_PROXIES, IPs or CIDRs; default none). The list is read right to left and the first address that is
    not a trusted proxy is the client."""
    peer = request.client.host if request.client else "unknown"
    fwd = request.headers.get("x-forwarded-for")
    nets = _networks()
    if nets and fwd and _is_trusted(peer, nets):
        for p in reversed([p.strip() for p in fwd.split(",") if p.strip()]):
            if not _is_trusted(p, nets):
                return p
        return peer
    return peer


# ---- whole-API limits (used by the middleware in main.py) ----
def token_user_id(request: Request):
    """User id from a session token whose signature and expiry verify, else None.
    No database read: a logged-out but unexpired token still counts against its own user only (the route refuses it)."""
    scheme, token = get_authorization_scheme_param(request.headers.get("authorization"))
    if scheme.lower() != "bearer" or not token:
        return None
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"], options={"require": ["exp", "iat", "sub"]})
        if data.get("typ"):                    # email-code (mfa) and other special tokens are not sessions
            return None
        return int(data["sub"])
    except Exception:
        return None


def api_wait(request: Request) -> int:
    """0 if this /api request is allowed, else seconds to wait.

    First the caller's own bucket: sign-in and sign-up per IP, otherwise per user (valid token) or per IP (anonymous).
    Then the per-IP ceiling. The order matters: a request refused by its own bucket never counts towards the ceiling,
    so one abusive caller cannot use up the allowance of everyone else on the same network."""
    ip = client_ip(request)
    path = request.url.path
    if request.method == "POST" and path == "/api/auth/login":
        key, per_minute = f"login:{ip}", settings.RATE_LIMIT_LOGIN_PER_MIN
    elif request.method == "POST" and path == "/api/auth/register":
        key, per_minute = f"register:{ip}", settings.RATE_LIMIT_REGISTER_PER_MIN
    else:
        uid = token_user_id(request)
        if uid is None:
            key, per_minute = f"anon:{ip}", settings.RATE_LIMIT_ANON_PER_MIN
        else:
            key, per_minute = f"user:{uid}", settings.RATE_LIMIT_PER_MIN
    return limiter.check(key, per_minute) or limiter.check(f"ip:{ip}", settings.RATE_LIMIT_IP_CEILING_PER_MIN)


# ---- email-code endpoints ----
def _refuse(wait: int):
    if wait:
        raise HTTPException(429, "Too many requests. Please slow down.", headers={"Retry-After": str(wait)})


def otp_allow(request: Request, user_id) -> None:
    """Per user, then a per-IP ceiling. `user_id` must come from a verified token (None = no valid token)."""
    if user_id is not None:
        _refuse(limiter.check(f"otp:user:{user_id}", settings.RATE_LIMIT_OTP_PER_MIN))
    _refuse(limiter.check(f"otp:ip:{client_ip(request)}", settings.RATE_LIMIT_OTP_IP_PER_MIN))


@contextmanager
def otp_guesses(request: Request, kind: str, failure: type):
    """Wraps a code check. Wrong codes are counted per IP across all accounts, so many accounts give no extra guesses.
    `kind` keeps sign-in and address verification apart, so neither can block the other."""
    key = f"otpfail:{kind}:{client_ip(request)}"
    _refuse(limiter.peek(key, settings.RATE_LIMIT_OTP_FAILS_PER_MIN))
    try:
        yield
    except failure:
        limiter.check(key, settings.RATE_LIMIT_OTP_FAILS_PER_MIN)
        raise


def limit(bucket: str, per_minute: int):
    """FastAPI dependency factory, keyed by client IP."""
    def dep(request: Request):
        wait = limiter.check(f"{bucket}:{client_ip(request)}", per_minute)
        if wait:
            raise HTTPException(429, "Too many requests. Please slow down.", headers={"Retry-After": str(wait)})
    return dep
