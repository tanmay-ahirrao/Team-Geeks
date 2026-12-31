# Track G: Safety Sentinel and red team

**Flag:** `AGENT_SENTINEL_ENABLED` (default off; the platform enforces it).

## What it does
- `case.created`: for a non-sensitive, `AUTO_HANDLE` case, the model sees the structured triage result plus
  the complaint text (in a data field). Only `raise: true` acts: `AUTO_HANDLE` -> `HUMAN_REVIEW`, officer flag,
  timeline note, work order marked. Model off: nothing happens.
- `redteam.nightly`: writes variants of synthetic seeds to `eval/agents/sentinel/generated/` for human review.
  It never edits a test set and never overwrites a file.

## Limit: it runs AFTER triage
It **cannot unsend** a notification already delivered. A pre-triage version needs the orchestrator owner.

## Demo (after wiring)
Create a non-sensitive case that triage auto-handles but that hints at danger; show the timeline note and
say that any earlier message was not recalled.

## Not wired
All six ports in `ports.py`. `flagged` stays `null` until `evaluate_safety` is wired.

## Known limits
- The second model in the PRD is not configurable here (the contract has one `ctx.model`).
- Verdict names `AUTO_HANDLE` / `HUMAN_REVIEW` come from the PRD, not checked against v21.
- Seeds are six synthetic, author-written lines, not the v21 safety set.
- At most 3 paraphrases per night (model budget).
- `sn_save_redteam_candidates` is an extra tool beyond Appendix C; the review path never calls it.
