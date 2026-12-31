# Reviewer agent and sensitive-grouping fix

**Enable:** `AGENTS_ENABLED=true`, `AGENT_REVIEWER_ENABLED=true` (off by default). The Assessor is not needed.

## Active even with flags off
- Sensitive complaints are never grouped, shown as matches, or listed in recurrence results.
- They therefore get no duplicate or group-based raise, shared incident token, group work order or "linked" notice.
  Their safety floor (L4/L6) is unchanged.
- Groups of sensitive cases already in the database are left as they are. An officer can reject them.

## Reviewer
- Reviews each input once: complaint, follow-up answers, dispute, new photo (duplicate check only).
- Raise: one level, max L5. L6 only for an immediate threat to life with a quote found in the text.
- Unsure or unproven: `LOW_CONFIDENCE` (not shown as a safety check).
- Wrong group: marked "AI says different"; urgency unchanged; an officer can remove it.
- New match: SUGGESTED group; raise and count apply when an officer confirms.
- Groups made by the existing engine behave as before.

## Limits
- Not tested against the live model. While the model is down the review retries and can end up dead-lettered.
- Keyword checks in the Reviewer run even without a model.
