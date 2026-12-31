# v20: clearer "assistant unavailable" wording (mr / hi / en)

Rewritten (no logic changes): the chat fallback reply (`chat_guard.py`), the chat bubble and the Quick-form banner shown when the assistant
times out or fails, the "wording help" failure, and the microphone failure (`app/static/app/index.html`).
Principles: say what happened plainly (no "unavailable" jargon), say the person's text is safe, say what to do next, and where relevant
that the form works without the assistant. The three assistant messages no longer repeat each other.
Not changed: staff-facing and API error texts (translation and voice endpoints still return their technical codes).
