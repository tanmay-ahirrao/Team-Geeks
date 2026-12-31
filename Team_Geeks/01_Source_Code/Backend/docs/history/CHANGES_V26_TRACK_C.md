# V26 Track C: Duplicate Agent and Reviewer Agent

Flags (off by default): AGENT_DUPLICATE_ENABLED, AGENT_REVIEWER_ENABLED (both also need AGENTS_ENABLED).

## New
- app/agents/duplicate/: candidates from the clustering engine, place check in code, model verdict with verified
  quotes, SUGGESTED groups without escalation, distinct_extra_citizens() for Track D,
  GET /api/agents/duplicate/incidents/{id} and /cases/{ref}.
- app/agents/reviewer/: code selects doubtful inputs, model may only support a raise.
- Tables ag_duplicate_pairs and ag_reviews (created automatically).

## Changed
- clustering.py: sensitive cases are never grouped (flags on or off); ranked_matches() and suggest_pair() added;
  officer confirm applies a pending raise once.
- similar.py, endpoints.py: a citizen cannot "join" a sensitive case.
- urgency.py: reason codes LOW_CONF, DANGER_WORD, CONFLICT, AI_DOWN, DUP_CHECK; flag(), unflag(), override check.
  All codes together use 79 of the 80 characters in review_reason.
- assessor/agent.py: publishes case.assessed when the Reviewer is on.

## Sensitive-case behaviour change
Before: sensitive cases were grouped with other sensitive cases (masked location).
Now: no group, shared token, automatic repeat escalation, combined work order or citizen join for them. This also
covers identity-masked precaution holds (for example bribery). Groups already in the database are left as they are.

## Rules to confirm
- One raise per input: the complaint and a later answer can each raise one level (max L5).
- A report already counted by clustering can only be raised again for an immediate threat to life.
- A model "keep" does not clear a doubt that code selected.

## Known gaps
- An "unsure" flag on an ungrouped pair has no resolve action.
- Not run with a real model or on PostgreSQL.
