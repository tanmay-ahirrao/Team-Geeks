"""WP12 tests for notification templates in mr, hi, and en."""
from types import SimpleNamespace
import pytest

from app.services.notifications import render_status_message

EVENTS = [
    "RECEIVED",
    "TRIAGED",
    "SENSITIVE_HOLD",
    "IN_PROGRESS",
    "ESCALATED",
    "DISPUTED_REOPENED",
    "RESOLVED",
    "CITIZEN_SATISFIED",
    "SLA_DELAY",
    "CONFIRM_REMINDER",
]


@pytest.mark.parametrize("lang", ["Marathi", "Hindi", "English", "mr", "hi", "en"])
@pytest.mark.parametrize("event", EVENTS)
def test_render_status_message_all_events_and_languages(lang, event):
    ref = "GRV-2026-AB12CD"
    g = SimpleNamespace(reference_no=ref, language=lang, identity_mask=False)
    msg = render_status_message(g, event)
    assert msg.strip()
    assert ref in msg
    assert "{" not in msg and "}" not in msg
    assert event not in msg  # known events should use translated templates, not raw event codes


@pytest.mark.parametrize("lang,expected_marker", [
    ("Marathi", "ओळख"),
    ("mr", "ओळख"),
    ("Hindi", "पहचान"),
    ("hi", "पहचान"),
    ("English", "identity"),
])
def test_render_status_message_identity_mask(lang, expected_marker):
    ref = "GRV-2026-XY99ZZ"
    g = SimpleNamespace(reference_no=ref, language=lang, identity_mask=True)
    msg = render_status_message(g, "SENSITIVE_HOLD")
    assert ref in msg
    assert expected_marker in msg
    assert "{" not in msg and "}" not in msg
    if lang.lower() in ("marathi", "mr", "hindi", "hi"):
        assert "SENSITIVE_HOLD" not in msg


@pytest.mark.parametrize("lang", ["Marathi", "Hindi", "mr", "hi"])
def test_render_status_message_identity_mask_translates_sla_delay(lang):
    g = SimpleNamespace(reference_no="GRV-2026-XY99ZZ", language=lang, identity_mask=True)
    msg = render_status_message(g, "SLA_DELAY")
    assert "SLA_DELAY" not in msg
