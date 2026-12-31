from pathlib import Path

from fastapi.routing import APIRoute

from app.core import roles
from app.main import app


def _flat_routes(rs):
    for r in rs:
        if hasattr(r, "effective_route_contexts"):
            yield from _flat_routes(list(r.effective_route_contexts()))
        elif hasattr(r, "methods") and hasattr(r, "path") and hasattr(r, "endpoint"):
            yield r


def test_every_route_is_listed():
    """A new route fails here until its scoping is checked and it is added to v6_t2_routes.txt."""
    listed = set((Path(__file__).parent / "v6_t2_routes.txt").read_text().split())
    live = {f"{r.endpoint.__module__}:{r.endpoint.__name__}" for r in _flat_routes(app.routes)}
    assert not live - listed, sorted(live - listed)


def test_senior_routes_exist():
    live = {(m, r.path) for r in _flat_routes(app.routes) for m in r.methods}
    assert roles.SENIOR_ALLOWED_ROUTES <= live
