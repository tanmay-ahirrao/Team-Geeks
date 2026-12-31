# Changes: agent loop, write tools, chat reliability, citizen redesign

Part A (`agent_loop.py`, `orchestrator.py`, `sarvam.chat_completion_strict`, `clustering.find_best_match`),
Part B (`agent_write.py`, `action_agent.execute_workflow`), Part C (`chat_guard.py`, `/intake/chat`, page), Part D (page).

Also fixed on the way:
* `public_trace_link` was an invented demo URL when Langfuse was off; it is now `null`.
* The offline/demo branches of the page invented `GRV-2026-xxxx` references; they now queue the complaint on the device.
* The chat Send button was off-screen on 390 px phones (the text input could not shrink). Present in the original page too.
* Chat is no longer wiped when the language is switched mid-conversation.
* `/intake/chat` returned a raw 422 for messages over 2,000 characters; it now answers in the citizen's language.

Not changed: the 4 failing tests in `tests/test_similar_translate_tts.py` that already failed before this work
(see MERGE_NOTES_V7.md).
