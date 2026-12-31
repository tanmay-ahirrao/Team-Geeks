# v10 = v9 (base) + the verified fixes from v7-ready1

**Base:** v9 - richer features (maps, equity, CSV exports, staff translate, whole-word keyword matching, sensitive-neighbour threshold,
PostgreSQL migration, guarded agent loop + write tools, chatbot guard, redesigned citizen page), 317 tests.
**Taken from v7-ready1** (v9 did not have them):

| Area | Change |
|---|---|
| Text-to-speech | Request now matches Sarvam's current API (`text`, `target_language_code`, model `bulbul:v3`, speaker `shubh`) instead of the old `inputs`/`bulbul:v2`/`anushka` body, which Sarvam rejects. |
| Voice errors | Voice failures return short machine codes (`voice_unavailable`, `voice_not_configured`, `audio_too_short`, `audio_too_long`, `unsupported_audio`, `mic_blocked`, `unsupported_language`), never provider text. A `debug` field (status + model only) appears only when `DEBUG_VOICE=1`. Typing always keeps working. |
| Citizen page | Code-aware voice error messages, plus a translated "microphone needs HTTPS or localhost" hint (mr/hi/en) and a helper for blocked microphones. |
| Langfuse | Replaced the removed v2 calls (`.trace()/.span()`) and the invented demo link with the current SDK (`create_trace_id`, `start_observation`, `set_trace_as_public`, `get_trace_url`), pinned `langfuse==5.2.0`. No link is returned when tracing is off. |
| Trace privacy | The orchestrator now runs the safety check BEFORE opening the trace, so a sensitive complaint's trace starts private and never records the citizen id; only routine cases are made public. The scheduler trace is now closed. |
| Tests | +11 tests (voice request format, error codes, debug flag, Langfuse tracer/privacy). Total 328. |
| Dependencies | `scikit-learn` pinned to the version that built the saved classifier (an unpickle version warning appeared before). |

**Not taken (v9 already covers it with its own, better-tested code):** r7's agent loop / write tools / chatbot reliability implementation.

## Verified (commands run)
- `python -m pytest tests -q` -> 328 passed
- Browser smoke test (headless Chromium) at 390x844 and 1280x800: no console errors, no horizontal scroll, blue landing -> white scroll, fixed bottom nav
- `node --check` on the page script: OK

## Not verified (needs real keys / network)
- Sarvam chat, speech-to-text and text-to-speech against the live API (no key available): confirm voice and listen on a real device over HTTPS.
- Langfuse against a live project: confirm the public link opens in a private window and a sensitive case stays private.
- Embedding model download and threshold calibration.
