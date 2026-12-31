# Track C: Resolution Verifier
**Does:** on `case.resolved`, applies rules to photo hashes, labels, location and citizen confirmation; stores `CONSISTENT | SUSPICIOUS | INSUFFICIENT` in `ag_verify_results`; reopen only after approval.
**Flags:** `AGENTS_ENABLED`, `AGENT_VERIFIER_ENABLED` (keep OFF until `ports.py` is wired).
**Demo / test:** `python -m pytest tests/agents/verifier -q`
**Known limits**
- `ports.py` (evidence, flag, reminder, reopen) is not wired to v21.
- The 30 scenarios are synthetic and match the rules by construction. Real photographs are untested.
- Scene check assumes the image analyzer gives a comparable label.
