"""Connects the track ports to v21 services at start-up. Sets no flag: every agent stays off by default."""
from __future__ import annotations

import importlib
import logging

logger = logging.getLogger(__name__)
TRACKS = ("case_manager", "verifier", "incident", "copilot", "insight", "sentinel")


def wire() -> list:
    done = []
    for track in TRACKS:
        try:
            importlib.import_module(f"app.agents.{track}.adapter").wire()
            done.append(track)
        except Exception:        # one broken adapter leaves that track unwired; the app still starts
            logger.exception("Agent track %s could not be wired", track)
    return done
