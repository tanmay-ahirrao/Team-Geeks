import asyncio
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.body_limit import BodyLimitMiddleware
from app.core.config import settings
from app.core.ratelimit import api_wait
from app.core.security import validate_runtime_config
from app.db.session import init_db, SessionLocal
from app.api.dup_ai import router as dup_ai_router
from app.api.public_data import router as public_data_router
from app.api.field import router as field_router
from app.api.map_view import router as map_view_router
from app.api.dashboards import router as dashboards_router
from app.api.case_view import router as case_view_router
from app.api.endpoints import router as api_router
from app.api.quality import router as quality_router
from app.api.learning import router as learning_router
from app.api.otp import router as otp_router
from app.api.email_login import router as email_login_router
from app.api.account_self import router as account_self_router
from app.core import captcha
from app.api.extras import router as extras_router
from app.api.queue import router as queue_router
from app.api.policy import router as policy_router
from app.api.account import router as account_router
from app.api.mock_webhook import router as mock_webhook_router
from app.core.track_b_settings import flags
from app.nlp.retrieval import retrieval_engine
from app.services.scheduler import scheduler_loop

logger = logging.getLogger("app")
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_runtime_config()      # refuses to boot in prod with unsafe defaults
    init_db()                      # idempotent: tables, CSVs, seed accounts
    db = SessionLocal()
    try:
        retrieval_engine.build_index(db)   # warm the BM25 + embedding index once, before traffic arrives
    finally:
        db.close()

    stop_event = asyncio.Event()
    sched_task = None
    if settings.SCHEDULER_ENABLED and settings.SCHEDULER_LEADER:
        sched_task = asyncio.create_task(scheduler_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if sched_task:
            sched_task.cancel()
            try:
                await sched_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.PROJECT_NAME, version="2.0.0",
    description="Intelligent Grievance Redressal Multi-Agent System (HackFusion 4.0)",
    lifespan=lifespan,
    docs_url=None if settings.ENV == "prod" else "/docs",
    redoc_url=None, openapi_url=None if settings.ENV == "prod" else "/openapi.json",
)

_origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]
app.add_middleware(BodyLimitMiddleware, limit=lambda: settings.MAX_BODY_BYTES)
app.add_middleware(
    CORSMiddleware, allow_origins=_origins,
    allow_credentials=False,  # we use Bearer tokens, not cookies
    allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


PERMISSIONS_POLICY = "geolocation=(self), microphone=(self), camera=(self), payment=(), usb=(), accelerometer=(), gyroscope=(), magnetometer=(), interest-cohort=()"


def _img_hosts() -> str:
    hosts = ["https://tile.openstreetmap.org"]
    sat = (settings.SATELLITE_TILE_URL or "")
    if sat.startswith("https://"):
        hosts.append("https://" + sat[len("https://"):].split("/", 1)[0].replace("{s}", "*"))
    return " ".join(hosts)


def csp_for(path: str):
    """Content-Security-Policy for the citizen app, its static files and the staff pages. Neither page has an inline script
    any more (v27.2). style-src keeps 'unsafe-inline' because the markup has many style="..." attributes
    (known weakness, listed in docs/SECURITY_TRACK13.md)."""
    if path in ("/", "/staff", "/officer", "/worker", "/junior", "/senior", "/admin") or path.startswith("/static/") or path in ("/sw.js", "/manifest.webmanifest"):
        bots = " https://challenges.cloudflare.com" if captcha.enabled() else ""
        return "Content-Security-Policy", (
            (f"frame-src{bots}; " if bots else "") +
            f"default-src 'self'; script-src 'self'{bots}; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            f"font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: {_img_hosts()}; "
            "media-src 'self' blob: data:; connect-src 'self'; worker-src 'self'; manifest-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
    return None


def _is_https(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    from app.core.ratelimit import _networks, _is_trusted
    peer = request.client.host if request.client else ""
    return request.headers.get("x-forwarded-proto", "").lower() == "https" and _is_trusted(peer, _networks())


@app.middleware("http")
async def guard(request: Request, call_next):
    # Rate limits for the whole API, see api_wait() (static files and health are exempt)
    path = request.url.path
    try:
        too_big = int(request.headers.get("content-length", "0") or 0) > settings.MAX_BODY_BYTES
    except ValueError:
        too_big = True
    if too_big:
        return JSONResponse({"detail": "Request body too large."}, status_code=413)
    if path.startswith("/api/") and path not in ("/api/health", "/api/ready"):
        wait = api_wait(request)
        if wait:
            return JSONResponse({"detail": "Too many requests. Please slow down."}, status_code=429,
                                headers={"Retry-After": str(wait)})
    try:
        resp = await call_next(request)
    except ValueError as e:
        if "NUL (0x00)" not in str(e):          # Postgres cannot store or search this character
            logger.exception("Unhandled error on %s %s", request.method, path)
            return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)
        return JSONResponse({"detail": "The text contains a character that is not allowed."}, status_code=400)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, path)
        return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
    resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    resp.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    csp = csp_for(path)
    if csp:
        resp.headers.setdefault(csp[0], csp[1])
    if settings.ENV == "prod" and _is_https(request):
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


from app.api.chart_stats import router as chart_router
app.include_router(chart_router, prefix="/api")
app.include_router(api_router, prefix="/api")
app.include_router(quality_router, prefix="/api")
app.include_router(learning_router, prefix="/api")
app.include_router(otp_router, prefix="/api")
app.include_router(email_login_router, prefix="/api")
app.include_router(account_self_router, prefix="/api")
app.include_router(extras_router, prefix="/api")
app.include_router(queue_router, prefix="/api")
app.include_router(dashboards_router, prefix="/api")
app.include_router(policy_router, prefix="/api")
app.include_router(account_router, prefix="/api")
app.include_router(field_router, prefix="/api")
app.include_router(case_view_router, prefix="/api")
app.include_router(dup_ai_router, prefix="/api")
app.include_router(public_data_router, prefix="/api")
app.include_router(map_view_router, prefix="/api")
if flags.MOCK_WEBHOOK_ENABLED:               # demo only; the route does not exist otherwise
    app.include_router(mock_webhook_router, prefix="/api")

from app.agents.loader import install as install_agents   # PRD v22 Day-0 shim: one line, flags default OFF
install_agents(app)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _page(path: Path):
    return FileResponse(path, headers={"Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def serve_index():
    """New mobile-first citizen app (built from /frontend); falls back to the staff page if not built."""
    built = STATIC_DIR / "app" / "index.html"
    return _page(built if built.exists() else STATIC_DIR / "staff.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def serve_manifest():
    """Web app manifest (installable home-screen app); start_url "/" is inside its scope "/"."""
    return FileResponse(STATIC_DIR / "app" / "manifest.webmanifest", media_type="application/manifest+json",
                        headers={"Cache-Control": "no-cache"})


@app.get("/sw.js", include_in_schema=False)
def serve_sw():
    """Service worker at the site root so its scope covers the whole app (offline shell)."""
    return FileResponse(STATIC_DIR / "app" / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/worker", include_in_schema=False)
def serve_worker():
    """Field worker's task list (login required)."""
    return _page(STATIC_DIR / "worker.html")


# The three staff sign-in pages are one file (staff.html + staff_app.js). The server sets the title, heading and
# data-portal (which picks the accent colour, and the portal the script signs in to).
STAFF_PORTALS = {
    "junior": ("Junior Officer", "Junior Officer Sign-In"),
    "senior": ("Senior Officer", "Senior Officer Sign-In"),
    "admin": ("Admin", "Administrator Sign-In"),
}


def _staff_page(portal: str) -> HTMLResponse:
    name, heading = STAFF_PORTALS[portal]
    html = (STATIC_DIR / "staff.html").read_text(encoding="utf-8")
    html = re.sub(r"<title>.*?</title>", f"<title>Shikayat Sarathi — {name} Desk</title>", html, count=1)
    html = html.replace('<body class="st">', f'<body class="st" data-portal="{portal}">', 1)
    html = html.replace("Nodal Officer &amp; Admin Desk", f"{name} Desk", 1)
    html = html.replace("Nodal Officer / Admin Sign-In", heading, 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/junior", include_in_schema=False)
def serve_junior():
    return _staff_page("junior")


@app.get("/senior", include_in_schema=False)
def serve_senior():
    return _staff_page("senior")


@app.get("/admin", include_in_schema=False)
def serve_admin():
    return _staff_page("admin")


@app.get("/officer", include_in_schema=False)
@app.get("/staff", include_in_schema=False)
def serve_chooser():
    return _page(STATIC_DIR / "staff_chooser.html")


# Track 8: information pages and HTML error pages for browser navigations (API errors stay JSON). See app/web_pages.py.
from app.web_pages import install as install_web_pages
install_web_pages(app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
