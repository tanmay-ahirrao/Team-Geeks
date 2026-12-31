"""Send a recording to the running server's speech-to-text endpoint and show what comes back.

    python -m scripts.check_voice marathi_pothole.wav --lang mr
    python -m scripts.check_voice clip.m4a --lang hi --expect "रस्त्यावर मोठा खड्डा आहे"      # also scores accuracy
    python -m scripts.check_voice clip.webm --lang en --ticket                                 # then files it as a complaint
    python -m scripts.check_voice --status                                                      # is voice configured? (admin)

Accepted formats (detected from the file's bytes, not its name): wav, mp3, m4a/mp4, ogg, webm, flac, aac, amr, aiff.
Limits: 5 MB, and WAV clips over 30 seconds are rejected. Record short (5-20 s) clips.

What the result means
  voice_not_configured (503)  SARVAM_API_KEY is empty. The endpoint refuses rather than invent a transcript.
                              The citizen app then falls back to the browser's own speech recognition.
  unsupported_audio (415)     the file is not a recognised audio format
  audio_too_long (413/422)    too big / too long
  audio_too_short (422)       the service heard nothing
  voice_unavailable (502/504) Sarvam rejected the call, timed out, or the network is blocked (set DEBUG_VOICE=1 on the
                              server to see the reason in the response)
"""
import os
import argparse
import difflib
import json
import re
import sys
import uuid

import requests

HELP = {
    "voice_not_configured": "SARVAM_API_KEY is not set on the server. Put it in .env and restart (see RUN_LOCAL.md).",
    "unsupported_audio": "The file is not a recognised audio format. Use wav / mp3 / m4a / ogg / webm / flac.",
    "audio_too_long": "Clip too long or too big. Keep it under ~30 s and under 5 MB.",
    "audio_too_short": "The service heard no speech. Check the recording volume and that the clip is not silent.",
    "voice_unavailable": "Sarvam did not accept the call (bad key, no credit, timeout or blocked network). "
                         "Start the server with DEBUG_VOICE=1 to see the reason here.",
}


def post_retry(s: requests.Session, url: str, tries: int = 6, **kw) -> requests.Response:
    """POST; if the server's per-minute AI limit answers 429, wait and try again (default limit is 20 AI calls/min/user)."""
    import time
    for n in range(tries):
        r = s.post(url, **kw)
        if r.status_code != 429:
            return r
        wait = 12 + 4 * n
        print(f"     (rate limited, waiting {wait}s; to avoid this set RATE_LIMIT_AI_PER_MIN=200 in .env and restart)")
        time.sleep(wait)
    return r


def norm(s: str) -> list:
    s = re.sub(r"[^\w\u0900-\u097F\s]", " ", (s or "").lower())
    return s.split()


def word_error_rate(ref: list, hyp: list) -> float:
    """Word-level edit distance / len(reference)."""
    d = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp, 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
            prev, d[j] = d[j], cur
    return d[len(hyp)] / max(1, len(ref))


def token(base: str, s: requests.Session) -> str:
    r = s.post(f"{base}/auth/login", json={"username": "citizen", "password": os.environ.get("DEMO_CITIZEN_PASSWORD", ""), "language": "en", "portal": "citizen"})
    if r.status_code == 200 and "access_token" in r.json():
        return r.json()["access_token"]
    r = s.post(f"{base}/auth/register", json={"username": f"voice_{uuid.uuid4().hex[:8]}", "password": "Check@12345",
                                              "full_name": "Voice Check"})
    r.raise_for_status()
    return r.json()["access_token"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", nargs="?", help="path to the recording")
    ap.add_argument("--lang", default=None, choices=["mr", "hi", "en"], help="language the person spoke (sent as a hint)")
    ap.add_argument("--expect", help="what was actually said; prints similarity and word error rate")
    ap.add_argument("--ticket", action="store_true", help="after transcribing, run the transcript through chat + confirm")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--status", action="store_true", help="show voice configuration (needs admin login: admin; set DEMO_ADMIN_PASSWORD in dev)")
    a = ap.parse_args()
    base = a.base.rstrip("/") + "/api"
    s = requests.Session()

    try:
        if a.status:
            r = s.post(f"{base}/auth/login", json={"username": "admin", "password": os.environ.get("DEMO_ADMIN_PASSWORD", ""), "language": "en", "portal": "admin"})
            if r.status_code != 200 or "access_token" not in r.json():
                print("Admin login failed (is this a dev server with the demo admin?)")
                return 2
            h = {"Authorization": "Bearer " + r.json()["access_token"]}
            for path in ("/admin/diagnostics", "/admin/ai-status", "/ai/status"):
                d = s.get(base + path, headers=h)
                if d.status_code == 200:
                    print(json.dumps(d.json(), indent=2, ensure_ascii=False))
                    return 0
            print("No diagnostics endpoint answered; check the server log instead.")
            return 2

        if not a.audio:
            ap.error("give an audio file, or use --status")
        s.headers["Authorization"] = "Bearer " + token(base, s)
        data = open(a.audio, "rb").read()
        form = {"conversation_history": "[]", "confirm_transcript": "false"}
        if a.lang:
            form["language"] = a.lang
        r = post_retry(s, f"{base}/intake/voice", files={"file": (a.audio, data)}, data=form, timeout=60)
    except (requests.RequestException, OSError) as e:
        print(f"Failed: {e}")
        return 2

    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"detail": r.text[:200]}
    if r.status_code != 200:
        code = body.get("code") or body.get("detail")
        print(f"HTTP {r.status_code}  code={code}")
        print(HELP.get(code, str(body)))
        if body.get("debug"):
            print("debug:", body["debug"])
        return 1

    tr = body["transcription"]
    print(f"Transcript : {tr['transcript']}")
    print(f"Language   : detected {tr.get('detected_language')} ({tr.get('language_code')}), hint {tr.get('language_hint')}")
    rc = 0
    if a.expect:
        ref, hyp = norm(a.expect), norm(tr["transcript"])
        wer = word_error_rate(ref, hyp)
        sim = difflib.SequenceMatcher(None, " ".join(ref), " ".join(hyp)).ratio()
        print(f"Accuracy   : word error rate {wer:.0%}   text similarity {sim:.0%}   (lower WER / higher similarity is better)")
        rc = 0 if wer <= 0.35 else 1
    if a.ticket:
        t = post_retry(s, f"{base}/intake/chat", json={"message": tr["transcript"], "language": a.lang, "conversation_history": []}).json()
        print(f"Chat turn  : {t.get('action_required')}  {json.dumps(t.get('draft', {}), ensure_ascii=False)[:300]}")
        if t.get("action_required") == "CONFIRMATION":
            c = post_retry(s, f"{base}/intake/confirm", json={"draft": t["draft"]}).json()
            print(f"Ticket     : {c.get('reference_no')}  {c.get('category', {}).get('category')} / "
                  f"{c.get('category', {}).get('subcategory')}  verdict {c.get('decision', {}).get('verdict')}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
