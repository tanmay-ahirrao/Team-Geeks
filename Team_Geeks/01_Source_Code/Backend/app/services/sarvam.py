"""
Sarvam AI API Client & Resilient Wrapper.
Handles:
- Chat completions (sarvam-105b / sarvam-30b) for draft generation & follow-ups
- Speech-to-text (Saaras) for multilingual voice complaints
- Automatic fallback/mock mode using official C001-C030 taxonomy and 16 Talukas of Nanded
- Pre-retrieval translation and normalized English extraction.
"""
import os
import json
import logging
from typing import Dict, Any, Optional
import re
import requests
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.safety_guard import safety_guard
from app.services.normalizer import normalize_to_english, detect_language

logger = logging.getLogger(__name__)

OFFICIAL_TALUKAS = [
    "Nanded", "Ardhapur", "Mudkhed", "Bhokar", "Biloli", "Degloor", "Deglur",
    "Kandhar", "Loha", "Naigaon", "Hadgaon", "Kinwat", "Mahur",
    "Dharmabad", "Umri", "Himayatnagar", "Mukhed"
]

MAX_STT_SECONDS = 30   # Sarvam real-time REST limit

class PlannerUnavailable(Exception):
    """The planning model could not be reached in time (or is not configured)."""


class SttError(Exception):
    def __init__(self, status: int, code: str, debug: Optional[str] = None):
        super().__init__(code)
        self.status, self.message, self.code, self.debug = status, code, code, debug

_STT_LANG = {"mr": "mr-IN", "marathi": "mr-IN", "mr-in": "mr-IN",
             "hi": "hi-IN", "hindi": "hi-IN", "hi-in": "hi-IN",
             "en": "en-IN", "english": "en-IN", "en-in": "en-IN"}

def stt_language_code(lang: Optional[str]) -> Optional[str]:
    """UI language ('mr'/'hi'/'en', a language name, or BCP-47) -> Sarvam language_code, or None for auto-detect.
    Marathi and Hindi share a script and are easy to confuse on short clips, so a hint from the citizen's
    chosen language materially improves accuracy; unknown values safely fall back to auto-detect."""
    return _STT_LANG.get((lang or "").strip().lower())

def detect_audio(b: bytes):
    """Identify audio by magic bytes (never trust the client's filename/content-type). Returns (mime, ext) or None."""
    if len(b) < 12:
        return None
    if b[:4] == b"RIFF" and b[8:12] == b"WAVE": return ("audio/wav", "wav")
    if b[:4] == b"\x1aE\xdf\xa3": return ("audio/webm", "webm")
    if b[:4] == b"OggS": return ("audio/ogg", "ogg")
    if b[4:8] == b"ftyp": return ("audio/mp4", "m4a")
    if b[:4] == b"fLaC": return ("audio/flac", "flac")
    if b[:5] == b"#!AMR": return ("audio/amr", "amr")
    if b[:4] == b"FORM" and b[8:12] in (b"AIFF", b"AIFC"): return ("audio/aiff", "aiff")
    if b[0] == 0xFF and (b[1] & 0xF6) == 0xF0: return ("audio/aac", "aac")
    if b[:3] == b"ID3" or (b[0] == 0xFF and (b[1] & 0xE0) == 0xE0 and (b[1] & 0x06) != 0): return ("audio/mpeg", "mp3")
    return None

def _wav_seconds(b: bytes):
    import io, wave
    try:
        with wave.open(io.BytesIO(b)) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except Exception:
        return None

class IntakeDraft(BaseModel):
    category_id: Optional[str] = Field(None, description="Suggested Category ID from Master (C001-C030)")
    category_name: Optional[str] = Field(None, description="Suggested Category Name")
    category_confidence: float = Field(0.55, description="Model confidence in category_id (0.0-1.0)")
    category_alternatives: list[Dict[str, Any]] = Field(default_factory=list, description="Top 2-3 alternative categories with scores")
    is_multi_issue: bool = Field(False, description="True if complaint contains multiple unrelated issues")
    description: str = Field(..., description="Summarized description of citizen problem")
    normalized_english: Optional[str] = Field(None, description="English normalized description for RAG")
    taluka: Optional[str] = Field(None, description="Extracted Taluka in Nanded (16 sample talukas)")
    locality: Optional[str] = Field(None, description="Extracted Locality or Landmark")
    urgency: str = Field("MEDIUM", description="LOW, MEDIUM, HIGH, CRITICAL")
    missing_details: list[str] = Field(default_factory=list, description="List of required details still missing")
    followup_question: Optional[str] = Field(None, description="Follow-up question in citizen's language if missing details")
    language: str = Field("English", description="Marathi, Hindi, or English")
    is_ready_for_confirmation: bool = Field(False, description="True if minimum details present")


class SarvamClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("SARVAM_API_KEY") or settings.SARVAM_API_KEY   # settings reads .env
        self.base_url = "https://api.sarvam.ai"
        self.chat_model = os.getenv("SARVAM_CHAT_MODEL", "sarvam-105b")
        self.stt_model = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
        self.stt_mode = os.getenv("SARVAM_STT_MODE", "codemix")
        self.last_ai_mode: str = "fallback"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and len(self.api_key) > 5)

    def chat_completion(
        self,
        messages: list[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 500,
        timeout: float = 20.0,      # chat.js waits 25 s
    ) -> str:
        """Calls Sarvam Chat Completion API or returns dev mock response if not configured."""
        if not self.is_configured:
            logger.warning("SARVAM_API_KEY not configured; using deterministic fallback AI mode.")
            self.last_ai_mode = "fallback"
            return self._mock_chat_completion(messages)

        headers = {
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.chat_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning_effort": None,     # sarvam-105b thinks by default: slow, and it can return an empty reply
        }

        try:
            resp = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=timeout
            )
            resp.raise_for_status()
            data = resp.json()
            content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
            if not content:
                logger.warning(f"Sarvam chat returned empty content ({self.chat_model}); falling back to deterministic handler.")
                self.last_ai_mode = "fallback"
                return self._mock_chat_completion(messages)
            self.last_ai_mode = "live"
            return content
        except Exception as e:
            logger.error(f"Sarvam chat call failed ({self.chat_model}): {e}. Falling back to deterministic handler.")
            self.last_ai_mode = "fallback"
            return self._mock_chat_completion(messages)

    def chat_completion_strict(
        self,
        messages: list[Dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 200,
        timeout: float = 6.0,
        **extra: Any,
    ) -> str:
        """Live call only. Raises PlannerUnavailable when not configured, slow or failing.
        Never returns the deterministic intake mock, so a planner outage cannot be mistaken for an answer."""
        if not self.is_configured:
            raise PlannerUnavailable("model_not_configured")
        try:
            resp = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers={"api-subscription-key": self.api_key, "Content-Type": "application/json"},
                json={"model": self.chat_model, "messages": messages,
                      "temperature": temperature, "max_tokens": max_tokens, **extra},
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        except requests.Timeout as e:
            raise PlannerUnavailable("timeout") from e
        except Exception as e:  # network, HTTP error, malformed body
            raise PlannerUnavailable(type(e).__name__) from e

    def transcribe_audio(
        self, audio_bytes: bytes, filename: Optional[str] = None, mode: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Speech-to-text via Sarvam Saaras. Never fabricates a transcript: any failure raises SttError."""
        kind = detect_audio(audio_bytes)
        if not kind:
            raise SttError(415, "unsupported_audio", "unrecognized audio header")
        mime, ext = kind
        if mime == "audio/wav":
            dur = _wav_seconds(audio_bytes)
            if dur is not None and dur > MAX_STT_SECONDS:
                raise SttError(422, "audio_too_long", f"duration={dur:.1f}s")
        if not self.is_configured:
            raise SttError(503, "voice_not_configured", "api_key=missing")

        headers = {"api-subscription-key": self.api_key}
        stt_mode = mode or self.stt_mode
        models = [self.stt_model] + [m for m in ("saaras:v3",) if m != self.stt_model]
        last: Optional[SttError] = None
        lang_code = stt_language_code(language)
        for model in models:
            form = {"model": model, "mode": stt_mode}
            if lang_code:
                form["language_code"] = lang_code
            try:
                resp = requests.post(
                    f"{self.base_url}/speech-to-text", headers=headers,
                    files={"file": (f"voice.{ext}", audio_bytes, mime)},
                    data=form, timeout=25)
                if resp.status_code == 400 and lang_code:
                    # The hint is only a nicety: if the API rejects it, retry once with auto-detection.
                    logger.warning("Sarvam STT rejected language_code=%s (model=%s); retrying with auto-detect", lang_code, model)
                    form.pop("language_code", None)
                    resp = requests.post(
                        f"{self.base_url}/speech-to-text", headers=headers,
                        files={"file": (f"voice.{ext}", audio_bytes, mime)},
                        data=form, timeout=25)
            except requests.Timeout:
                logger.warning("Sarvam STT timed out (model=%s)", model)
                raise SttError(504, "voice_unavailable", f"timeout model={model}")
            except requests.RequestException as e:
                logger.warning("Sarvam STT network error (model=%s): %s", model, type(e).__name__)
                raise SttError(502, "voice_unavailable", f"network_error model={model}")
            if resp.status_code == 200:
                res = resp.json()
                text = (res.get("transcript") or "").strip()
                if not text:
                    raise SttError(422, "audio_too_short", f"empty_transcript model={model}")
                lang = res.get("language_code") or ""
                lang_map = {"mr-IN": "Marathi", "hi-IN": "Hindi", "en-IN": "English"}
                self.last_ai_mode = "live"
                return {
                    "transcript": text,
                    "language_code": lang or None,
                    "detected_language": lang_map.get(lang, lang or "Unknown"),
                    "language_hint": form.get("language_code"),
                    "needs_confirmation": True,
                }
            logger.warning("Sarvam STT returned HTTP %s (model=%s)", resp.status_code, model)
            if resp.status_code == 429:
                raise SttError(429, "voice_unavailable", f"status=429 model={model}")
            if resp.status_code in (401, 403):
                raise SttError(502, "voice_unavailable", f"status={resp.status_code} model={model}")
            last = SttError(422 if resp.status_code == 400 else 502, "voice_unavailable", f"status={resp.status_code} model={model}")
            if resp.status_code not in (400, 404):
                break   # only retry the next model on model/format-type errors
        raise last or SttError(502, "voice_unavailable", f"failed model={self.stt_model}")

    def _mock_chat_completion(self, messages: list[Dict[str, str]]) -> str:
        """Deterministic mock for offline development and credit conservation adhering to C001-C030."""
        user_msgs = [m["content"] for m in messages if m.get("role") == "user"]
        full_text = " ".join(user_msgs)
        last_msg = messages[-1]["content"] if messages else ""
        
        lang = detect_language(full_text)
        
        # 1. First run independent safety guard
        guard_res = safety_guard.inspect(full_text)
        
        # Check if location is mentioned (deterministic extractor: Marathi / Hindi / English)
        from app.services.place_extractor import extract_place
        place = extract_place(full_text)
        # The latest message that names a place wins, so a correction ("no, Anand Nagar not Shivaji Nagar") is kept
        for said in reversed(user_msgs):
            latest = extract_place(re.sub(r"\bnot\s+(?:in\s+|at\s+|near\s+)?\w+(?:\s+(?:nagar|road|colony|chowk))?", " ", said, flags=re.I))
            if latest.locality or latest.taluka:
                if not latest.taluka:
                    latest.taluka = place.taluka
                place = latest
                break
        detected_taluka = place.taluka
        has_locality = bool(place.locality)

        has_location = bool(detected_taluka or has_locality)

        # Map category based on text and safety across all 30 official categories
        from app.services.classifier import CATEGORY_KEYWORDS
        from app.services.category_flags import sensitive_category_ids
        sens_ids = sensitive_category_ids()
        low = full_text.lower()
        matched_cats = []
        high_urg_cats = {"C001", "C003", "C005", "C008", "C012", "C023", "C027", "C029"} | sens_ids
        for k_cid, kws in CATEGORY_KEYWORDS.items():
            if k_cid in sens_ids:
                continue
            hits = sum(1 for kw in kws if kw.lower() in low or kw in full_text)
            if hits > 0:
                matched_cats.append((k_cid, "CRITICAL" if k_cid == "C027" else ("HIGH" if k_cid in high_urg_cats else "MEDIUM"), hits))
        matched_cats.sort(key=lambda x: x[2], reverse=True)

        is_multi = len({c for c, _, _ in matched_cats}) >= 2 and any(
            sep in low for sep in ("and also", "also", "ani ", "aur ", "tasech", "आणि", "और", "तसेच")
        ) and not ({"C003", "C004"} == {c for c, _, _ in matched_cats})

        cat_conf = 0.86
        if guard_res.is_sensitive:
            cid = guard_res.sensitive_category_id or "C017"
            urgency = "CRITICAL"
            cat_conf = 0.95
            is_multi = False
        elif matched_cats:
            cid, urgency, _ = matched_cats[0]
        else:
            cid = "C028"
            urgency = "MEDIUM"
            cat_conf = 0.40

        cat_names = {
            "C001": "Roads and Infrastructure - Potholes / damaged roads",
            "C003": "Water Supply - Pipeline leakage",
            "C004": "Water Supply - Irregular water supply",
            "C006": "Sanitation and Waste - Missed waste collection",
            "C008": "Drainage and Flooding - Blocked drainage",
            "C009": "Street Lighting and Electricity - Streetlight not working",
            "C010": "Street Lighting and Electricity - Exposed wire / electrical hazard",
            "C017": "Women and Child Welfare - Women safety / harassment concern",
            "C018": "Women and Child Welfare - Child safety / protection concern",
            "C021": "Transport - Bus stop / public transport facility issue",
            "C025": "Food and Civil Supplies - Ration shop service grievance",
            "C026": "Public Safety - Threat / immediate public safety concern",
            "C030": "Public Health Services - Confidential medical-service access concern",
        }
        cname = cat_names.get(cid, "Civic Services")

        # For sensitive emergency cases, we proceed even if location is general to protect citizen safety immediately
        if not has_location and not guard_res.is_sensitive:
            q = "तुमची तक्रार कोणत्या भागात किंवा तालुक्यात आहे? (कृपया ठिकाण सांगा)" if lang == "Marathi" else (
                "आपकी शिकायत किस इलाके या तालुके से संबंधित है? (कृपया जगह का नाम बताएं)" if lang == "Hindi" else
                "Could you please specify the locality or Taluka where this issue is occurring?"
            )
            return json.dumps({
                "category_id": cid,
                "category_name": cname,
                "category_confidence": cat_conf,
                "category_alternatives": [{"category_id": cid, "score": cat_conf}],
                "is_multi_issue": False,
                "description": user_msgs[0] if user_msgs else last_msg.strip(),
                "normalized_english": normalize_to_english(user_msgs[0] if user_msgs else last_msg.strip()),
                "taluka": None,
                "locality": None,
                "urgency": urgency,
                "missing_details": ["location"],
                "followup_question": q,
                "language": lang,
                "is_ready_for_confirmation": False
            })

        # Ready for confirmation: use what the extractor found; unknown parts keep the old defaults
        loc = place.locality or "General Area"
        tal = detected_taluka or "Nanded"

        description_text = user_msgs[0] if user_msgs else full_text
        if len(user_msgs) > 1 and not has_locality:
            description_text = f"{user_msgs[0]} (Location: {loc}, {tal})"

        return json.dumps({
            "category_id": cid,
            "category_name": cname,
            "category_confidence": cat_conf,
            "category_alternatives": [{"category_id": c, "score": round(cat_conf - 0.15 * i, 2)} for i, (c, _, _) in enumerate(matched_cats[:3])] or [{"category_id": cid, "score": cat_conf}],
            "is_multi_issue": is_multi,
            "description": description_text,
            "normalized_english": normalize_to_english(description_text),
            "taluka": tal,
            "locality": loc,
            "urgency": urgency,
            "missing_details": [],
            "followup_question": None,
            "language": lang,
            "is_ready_for_confirmation": True
        })

sarvam_client = SarvamClient()
