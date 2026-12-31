# Run locally and test languages + speech-to-text

## 1. Start the app (about 3 minutes)
Needs Python 3.12. From the project folder:

```bash
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell:  .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                 # Windows:  copy .env.example .env
```

Edit `.env` and set at least these (leave the rest):
```
ENV=dev
DEMO_MODE=true                      # lets the demo logins below work, from this computer only
SARVAM_API_KEY=                      # empty = offline mode (see section 4); paste your key to test the real model + voice
RATE_LIMIT_AI_PER_MIN=200            # default is 20 AI calls a minute per user, too low for batch testing
SCHEDULER_ENABLED=false              # stops background jobs while you test
GEO_REVERSE_ENABLED=false            # skips the map lookup (needs internet)
```
Start it (use uvicorn locally; gunicorn does not run on Windows):
```bash
python -m uvicorn app.main:app --reload --port 8000
```
Check: open http://localhost:8000/api/health (should say ok).

| Page | URL | Dev login |
|---|---|---|
| Citizen app | http://localhost:8000/ | sign up, or the demo `citizen` account (password in `app/core/demo.py`) |
| Staff / admin | http://localhost:8000/staff | demo `admin` and `officer` accounts (passwords in `app/core/demo.py`) |

To start from a clean database, stop the server and delete `grievance_system.db*`.

## 2. Check that complaints in each language make the right ticket
With the server running, in a second terminal (same venv):
```bash
python -m scripts.check_languages                  # 12 built-in cases: Marathi, Hindi, English, one sensitive, one with no place
python -m scripts.check_languages --only mr        # one language
python -m scripts.check_languages --json report.json
python -m scripts.check_languages --cases my_cases.json
```
For every case it does what the app does (chat turn, then confirm) and prints the ticket: category, taluka, locality, verdict, priority. It marks PASS/FAIL against what you expect.
Your own cases file is a JSON list like:
```json
[{"lang": "mr", "text": "...", "expect_category": "C001", "expect_taluka": "Nanded", "expect_locality": "Vazirabad"}]
```
Add `"expect_held": true` for sensitive cases (they must never be auto-handled), or `"expect_followup": true` when the bot should ask where it is.
You can also open the citizen app, type or speak complaints in each language, and then look at them in `/staff` (log in as admin).

## 3. Check speech-to-text
There are two paths. Test both.

**A. Through the app (what a citizen sees).** Open http://localhost:8000/, choose a language, tap the mic and speak. `localhost` counts as secure, so the browser allows the microphone. The transcript is shown for the citizen to edit before it is used.
- With `SARVAM_API_KEY` set, the audio goes to Sarvam (the chosen language is sent as a hint).
- If Sarvam fails or there is no key, the app falls back to the browser's own speech recognition (works in Chrome/Edge, needs internet).

**B. Straight at the server, with a recording you control.**
```bash
python -m scripts.check_voice clip.wav --lang mr
python -m scripts.check_voice clip.m4a --lang hi --expect "रस्त्यावर मोठा खड्डा आहे"   # prints word error rate
python -m scripts.check_voice clip.webm --lang en --ticket                         # transcript -> chat -> ticket
python -m scripts.check_voice --status                                             # is the key configured? last voice failure?
```
- Record 5-20 second clips with your phone's voice recorder; wav, mp3, m4a, ogg, webm, flac are accepted (max 5 MB; WAV over 30 s is refused).
- Test each language with the right `--lang`, and also once with the wrong one, to see how much the hint matters (Marathi and Hindi share a script).
- Try: quiet room vs a noisy one, place names (Vazirabad, Degloor), and Marathi/Hindi/English mixed in one sentence.
- Without a key you will see `voice_not_configured`. That is correct: the server refuses rather than make up text.
- If you get `voice_unavailable`, restart the server with `DEBUG_VOICE=1` (PowerShell: `$env:DEBUG_VOICE=1`) to see why.

## 4. What the results mean
- Every result line shows `ai_mode`. `fallback` = no key, so the built-in keyword rules ran. That checks the plumbing and the rules, not the real model. Add the key, restart, run the same checks again and compare. Differences between the two runs are what you want to look at.
- `AUTO_HANDLE` = routed automatically. `HUMAN_REVIEW` = an officer must look (low confidence). `SENSITIVE_HOLD` = confidential case held for a person.

## Known gaps the checks already show (offline mode)
- Marathi singular `खड्डा` (pothole) is not in the pothole keywords (only `खड्डे`), so it files as C028 "wrong department".
- English "garbage not collected" lands on C007 (dumping) instead of C006 (missed collection); only longer phrases match C006.
- When only a taluka is given, the locality shows as "General Area".
