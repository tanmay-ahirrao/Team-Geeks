"""Re-check the externally visible security settings of a running deployment.

    python scripts/security_check.py https://your-domain.example [--expect-prod] [--skip-login-checks]

Read-only apart from the optional login checks: those send 3 sign-in attempts with the published demo passwords
(each counts as one failed attempt for the usernames admin, officer and citizen; skip them with --skip-login-checks).
Nothing is created, changed or deleted. Exit code 0 = every check passed, 1 = at least one FAIL.
"""
import argparse, os, re, sys

import requests

DEMO_USERS = ("admin", "officer", "citizen")
try:                                           # run from the repository: reuse the published list instead of copying it here
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from app.core.demo import DEMO_PASSWORDS
except Exception:
    DEMO_PASSWORDS = tuple(p for p in os.environ.get("DEMO_PASSWORDS_TO_TEST", "").split(",") if p)

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail and not ok else ""))


def warn(name, detail):
    print("WARN  " + name + f"  ({detail})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--expect-prod", action="store_true", help="also require HSTS, no OpenAPI docs and a strict CORS answer")
    ap.add_argument("--skip-login-checks", action="store_true")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    s = requests.Session(); s.headers["User-Agent"] = "security_check/1"
    g = lambda p, **k: s.get(base + p, timeout=15, allow_redirects=False, **k)

    r = g("/")
    h = {k.lower(): v for k, v in r.headers.items()}
    csp = h.get("content-security-policy", "")
    check("citizen page has a Content-Security-Policy", bool(csp))
    check("CSP: scripts only from self, no inline scripts", "script-src 'self'" in csp and "script-src 'self' 'unsafe-inline'" not in csp)
    check("CSP: frame-ancestors none and object-src none", "frame-ancestors 'none'" in csp and "object-src 'none'" in csp)
    check("X-Content-Type-Options nosniff", h.get("x-content-type-options") == "nosniff")
    check("X-Frame-Options DENY", h.get("x-frame-options") == "DENY")
    check("Referrer-Policy set", "referrer-policy" in h)
    check("Permissions-Policy set", "permissions-policy" in h)
    check("Cross-Origin-Opener-Policy same-origin", h.get("cross-origin-opener-policy") == "same-origin")
    check("no 'Server' version banner", not re.search(r"\d", h.get("server", "")), h.get("server", ""))
    if base.startswith("https://"):
        check("HSTS on HTTPS", "strict-transport-security" in h)
    elif a.expect_prod:
        check("HSTS (needs HTTPS)", False, "base URL is not https")
    st = g("/staff"); check("staff page has an enforced CSP", "content-security-policy" in {k.lower() for k in st.headers})

    api = g("/api/health"); ah = {k.lower(): v for k, v in api.headers.items()}
    check("API answers no-store", "no-store" in ah.get("cache-control", ""))
    check("API health leaks no version", api.json() == {"status": "ok"})

    o = s.options(base + "/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}, timeout=15)
    allow = o.headers.get("access-control-allow-origin")
    check("CORS: a foreign origin is not allowed", allow not in ("*", "https://evil.example"), f"allow-origin={allow}") if a.expect_prod else \
        (check("CORS: a foreign origin is not allowed", allow not in ("*", "https://evil.example"), f"allow-origin={allow}") if allow != "*" else warn("CORS allows any origin", "acceptable for dev only"))

    for p in ("/openapi.json", "/docs"):
        code = g(p).status_code
        (check(f"{p} is off", code == 404, str(code)) if a.expect_prod else (warn(f"{p} is on", "dev only") if code == 200 else None))

    for p in ("/api/grievances", "/api/admin/users", "/api/audit-logs", "/api/export/grievances.csv", "/api/analytics/geo", "/api/agents/runtime/runs",
              "/api/my/grievances", "/api/auth/me", "/api/grievances/GRV-2026-AAAAAA"):
        check(f"anonymous is refused on {p}", g(p).status_code == 401)
    check("bad token is refused", g("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401)

    for p in ("/.env", "/static/.env", "/grievance_system.db", "/static/../app/core/config.py", "/static/%2e%2e/app/core/config.py",
              "/app/core/config.py", "/.git/config", "/requirements.txt", "/static/uploads/", "/data/grievance_category_master.csv"):
        check(f"not served: {p}", g(p).status_code in (404, 400, 403), str(g(p).status_code))

    leak = re.compile(r"BEGIN (RSA |EC )?PRIVATE KEY|SECRET_KEY\s*=|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}")
    found = []
    for p in ("/", "/staff", "/sw.js", "/static/staff_app.js") + tuple(re.findall(r'(?:src|href)="(/static/[^"?]+)', r.text))[:40]:
        body = g(p).text
        if leak.search(body) or any(pw in body for pw in DEMO_PASSWORDS):
            found.append(p)
    check("no key, secret or demo password in served pages and scripts", not found, ", ".join(found))

    bad = s.post(base + "/api/auth/login", data="{", headers={"Content-Type": "application/json"}, timeout=15)
    check("malformed JSON gives a clean error", bad.status_code == 422 and "Traceback" not in bad.text and "site-packages" not in bad.text)
    nf = g("/api/does-not-exist%00/../x")
    check("odd path gives a clean error", nf.status_code in (404, 400) and "Traceback" not in nf.text and "/app/" not in nf.text)

    if not a.skip_login_checks and DEMO_PASSWORDS:
        for u, pw in zip(DEMO_USERS, DEMO_PASSWORDS):
            r2 = s.post(base + "/api/auth/login", json={"username": u, "password": pw, "portal": {"officer": "junior"}.get(u, u)}, timeout=15)
            check(f"published demo password refused for '{u}'", r2.status_code in (401, 429), str(r2.status_code))
    elif not DEMO_PASSWORDS:
        warn("demo password checks skipped", "run from the repository or set DEMO_PASSWORDS_TO_TEST")

    bad_n = results.count(False)
    print(f"\n{len(results) - bad_n} passed, {bad_n} failed")
    return 1 if bad_n else 0


if __name__ == "__main__":
    sys.exit(main())
