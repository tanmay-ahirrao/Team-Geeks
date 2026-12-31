from pathlib import Path


def test_old_frontend_cannot_overwrite_the_served_app():
    config = (Path(__file__).resolve().parents[1] / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert "app/static" not in config and "outDir:'dist'" in config
