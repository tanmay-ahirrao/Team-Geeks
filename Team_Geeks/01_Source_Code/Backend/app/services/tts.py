"""Text-to-speech adapter (Sarvam Bulbul) with graceful failure.

Endpoint, model and speaker are configuration, not code, because they are provider settings that
change between releases: set SARVAM_TTS_URL / SARVAM_TTS_MODEL / SARVAM_TTS_SPEAKER (see .env.example)
and check them against Sarvam's current text-to-speech documentation before going live.
If the provider is not configured or fails, `TtsError` is raised and the web app falls back to the
browser's own speech synthesis (only when the device has a voice for that language) and always
keeps the text visible.
"""
import base64
import logging
import re
from typing import Dict, Optional

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)
MAX_TTS_CHARS = 500
TTS_LANG: Dict[str, str] = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN"}

_APP_FIXED_TTS_RE = re.compile(
    r"^(?:"
    r"तक्रार नोंदवली आहे(?:\.|!)?|"
    r"तुमची तक्रार यशस्वीरीत्या नोंदवली गेली आहे(?:\.|!)?|"
    r"शिकायत दर्ज की गई(?:\.|!)?|"
    r"आपकी शिकायत सफलतापूर्वक दर्ज हो गई है(?:\.|!)?|"
    r"(?:your )?complaint (?:has been )?(?:registered|recorded)(?: successfully)?(?:\.|!)?|"
    r"GRV-\d{4}-[A-Z0-9]+\s*(?:नोंदवली|दर्ज|registered|recorded)"
    r")$",
    re.I,
)


def is_app_fixed_message(text: str) -> bool:
    """True for the app's own fixed TTS confirmation templates (not citizen-authored complaint text)."""
    return bool(_APP_FIXED_TTS_RE.match(re.sub(r"\s+", " ", (text or "").strip())))


class TtsError(Exception):
    def __init__(self, status: int, code: str, debug: Optional[str] = None):
        super().__init__(code)
        self.status, self.message, self.code, self.debug = status, code, code, debug


# Voices that only exist on the older bulbul:v2 model; they are rejected by v3 / v4-flash.
_V2_ONLY_SPEAKERS = {"anushka", "abhilash", "manisha", "vidya", "arya", "karun", "hitesh"}


def tts_config_warning() -> Optional[str]:
    """Return a human-readable warning if the configured model/speaker pair cannot work, else None."""
    model, speaker = (settings.SARVAM_TTS_MODEL or "").lower(), (settings.SARVAM_TTS_SPEAKER or "").lower()
    if not speaker:
        return "SARVAM_TTS_SPEAKER is empty: always pass a speaker that belongs to SARVAM_TTS_MODEL"
    if model != "bulbul:v2" and speaker in _V2_ONLY_SPEAKERS:
        return f"speaker '{speaker}' is a bulbul:v2 voice and is not valid for {model}; use e.g. 'shubh' for bulbul:v3"
    return None


def tts_language_code(lang: Optional[str]) -> Optional[str]:
    c = (lang or "").strip().lower()[:2]
    return TTS_LANG.get(c)


def clean_for_speech(text: str) -> str:
    """Strip markup/emoji-ish symbols that sound bad when read aloud; keep letters, digits and punctuation."""
    t = re.sub(r"<[^>]+>", " ", text or "")
    t = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def synthesize(text: str, lang: str) -> bytes:
    """Return WAV bytes for `text` in en/hi/mr. Raises TtsError on any problem (never returns fake audio)."""
    code = tts_language_code(lang)
    if not code:
        raise TtsError(422, "unsupported_language", "unsupported language")
    t = clean_for_speech(text)
    if not t:
        raise TtsError(422, "nothing_to_speak", "empty text")
    if len(t) > MAX_TTS_CHARS:
        t = t[:MAX_TTS_CHARS].rsplit(" ", 1)[0]
    key = getattr(settings, "SARVAM_API_KEY", "") or ""
    if len(key) < 6:
        from app.services.sarvam import sarvam_client
        key = sarvam_client.api_key if sarvam_client.is_configured else ""
    if not key:
        raise TtsError(503, "voice_not_configured", "api_key=missing")
    model = settings.SARVAM_TTS_MODEL
    warn = tts_config_warning()
    if warn:
        logger.warning("TTS config: %s", warn)
    body = {"text": t, "language_code": code, "model": settings.SARVAM_TTS_MODEL, "speaker": settings.SARVAM_TTS_SPEAKER}
    headers = {"api-subscription-key": key, "Content-Type": "application/json"}
    try:
        r = requests.post(settings.SARVAM_TTS_URL, headers=headers, json=body, timeout=settings.SARVAM_TTS_TIMEOUT_SECONDS)
        if r.status_code in (400, 422):
            # Older API revisions call the field `target_language_code`; retry once with that name.
            legacy = {**{k: v for k, v in body.items() if k != "language_code"}, "target_language_code": code}
            r = requests.post(settings.SARVAM_TTS_URL, headers=headers, json=legacy, timeout=settings.SARVAM_TTS_TIMEOUT_SECONDS)
    except requests.Timeout:
        logger.warning("TTS provider timed out (model=%s)", model)
        raise TtsError(504, "voice_unavailable", f"timeout model={model}")
    except requests.RequestException as e:
        logger.warning("TTS provider network error (model=%s): %s", model, type(e).__name__)
        raise TtsError(503, "voice_unavailable", f"network_error model={model}")
    if r.status_code != 200:
        logger.warning("TTS provider returned HTTP %s (model=%s)", r.status_code, model)     # status & model only: never log text
        raise TtsError(503 if r.status_code >= 500 or r.status_code in (401, 403, 429) else 502,
                       "voice_unavailable", f"status={r.status_code} model={model}")
    try:
        audio = base64.b64decode(r.json()["audios"][0])
    except Exception:
        logger.warning("TTS provider returned unreadable audio payload (model=%s)", model)
        raise TtsError(502, "voice_unavailable", f"invalid_payload model={model}")
    if len(audio) < 100:
        logger.warning("TTS provider returned empty audio (%d bytes, model=%s)", len(audio), model)
        raise TtsError(502, "voice_unavailable", f"empty_audio model={model}")
    return audio
