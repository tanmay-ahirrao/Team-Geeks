"""Phase 5 tests: local e5 safety check (rules + e5 only, default off)."""
from __future__ import annotations

from app.core.config import Settings, settings
from app.services import e5_safety
from app.services.safety_guard import may_send_to_ai, safety_guard


def test_e5_safety_defaults_to_off():
    assert Settings.model_fields["E5_SAFETY_ENABLED"].default is False


def test_e5_safety_off_does_not_call_e5(monkeypatch):
    monkeypatch.setattr(settings, "E5_SAFETY_ENABLED", False)
    called = []
    monkeypatch.setattr(e5_safety, "check", lambda *a, **k: called.append(a) or None)
    r = safety_guard.inspect("एक आदमी रोज़ स्कूल के बाहर बच्चियों की फोटो खींचता है")
    assert called == []
    assert r.is_sensitive is True
    assert r.sensitive_category_id == "C017"
    assert may_send_to_ai("एक आदमी रोज़ स्कूल के बाहर बच्चियों की फोटो खींचता है") is False


def test_e5_safety_adds_hold_and_blocks_sarvam(monkeypatch):
    monkeypatch.setattr(settings, "E5_SAFETY_ENABLED", True)
    txt = "एक आदमी रोज़ स्कूल के बाहर बच्चियों की फोटो खींचता है"
    r = safety_guard.inspect(txt)
    assert r.is_sensitive is True
    assert r.identity_mask is True
    assert r.sensitive_category_id == "C017"
    assert may_send_to_ai(txt) is False


def test_e5_safety_never_removes_keyword_hold(monkeypatch):
    monkeypatch.setattr(settings, "E5_SAFETY_ENABLED", True)
    monkeypatch.setattr(e5_safety, "check", lambda *a, **k: None)
    r = safety_guard.inspect("Live electric wire hanging near the school gate")
    assert r.is_sensitive is True
    assert r.sensitive_category_id == "C010"


def test_e5_safety_failure_falls_back_to_keyword_rules(monkeypatch):
    monkeypatch.setattr(settings, "E5_SAFETY_ENABLED", True)

    def _boom(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(e5_safety, "check", _boom)
    r_routine = safety_guard.inspect("Large pothole on station road")
    assert r_routine.is_sensitive is False
    r_sens = safety_guard.inspect("Men are stalking female students near college")
    assert r_sens.is_sensitive is True


def test_app_fixed_tts_skips_e5_while_citizen_text_is_checked(monkeypatch):
    from app.services import tts as tts_service
    monkeypatch.setattr(settings, "E5_SAFETY_ENABLED", True)
    calls = []
    monkeypatch.setattr(e5_safety, "check", lambda txt, **k: calls.append(txt) or None)

    assert tts_service.is_app_fixed_message("तक्रार नोंदवली आहे") is True
    assert may_send_to_ai("तक्रार नोंदवली आहे", use_e5=not tts_service.is_app_fixed_message("तक्रार नोंदवली आहे")) is True
    assert calls == []

    # Citizen text is still checked with e5
    assert tts_service.is_app_fixed_message("मेरी शिकायत दर्ज करें") is False
    may_send_to_ai("मेरी शिकायत दर्ज करें", use_e5=not tts_service.is_app_fixed_message("मेरी शिकायत दर्ज करें"))
    assert calls == ["मेरी शिकायत दर्ज करें"]
