# v21 = v20-LEARNING (base) + v20-WORDING

Three parallel v20 builds were received. This merge keeps:
- **v20 LEARNING** (base): routing that learns from officer corrections with trial / trusted lesson states, safeguards, admin rules view and demotion.
- **v20 WORDING**: clearer "assistant unavailable" messages (mr / hi / en) in `chat_guard.py` and the citizen page. Touches only those two files, so it merged without conflicts.

Not merged on purpose: **v20 LEARNED_ROUTING**. It is a simpler version of the same idea as LEARNING (it applies one officer's category correction directly, and a mistaken correction keeps applying until removed). LEARNING already covers it with a safer design (several similar corrections from at least two officers before a lesson is trusted, held-for-review caps, automatic demotion, admin reject).

Verified: full test suite (see the numbers in the hand-over message), `node --check` on the page script.
