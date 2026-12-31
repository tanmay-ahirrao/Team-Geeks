# Part 2, first stage (v30)

## What changed
- Merged the free pilot (email sign-in, Turnstile, account deletion, evidence search, HTTPS and backup scripts) onto v29.
- Pilot deployment adapted to the v29 stack: Caddy -> nginx -> api. Scripts and docs/PILOT.md use the new service names.
- Bug: staff notes and nudges on a disputed case no longer count as another dispute.
- Gap: erasing an account now also removes the case's rows in the agent tables, landmark and original location.

## Tests
2,635 passed, 95 skipped, 0 failed outside the agent tests; 398 agent tests passed, 5 skipped.
PostgreSQL: migrations, 26 queue/worker/scheduler tests, and a production-like run (demo filing and webhooks).

## Not tested
Docker, Caddy, the shell scripts on a server, Brevo, Turnstile, phones, live Sarvam or Langfuse.
Erasure does not remove traces already sent to Langfuse or old backups.

## Not started
Everything else in workstreams 1-7.

## Before a public pilot
site-config.js holds demo contacts and names AWS hosting. Replace with real facts.
