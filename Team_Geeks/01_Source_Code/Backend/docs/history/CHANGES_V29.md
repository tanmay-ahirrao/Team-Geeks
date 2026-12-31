# v29

Base: v28. Added on top:
- Part 1: demo loader uses the same queue path as citizens, intake trace step and saved link, safety check before
  the chat model, more personal identifiers removed, missing taluka stored as Unknown, /api/ready returns 503.
- Operations and webhook changes: webhook outbox, single scheduler lock, pinned versions, backup scripts, Locust.
- Deployment: docker-compose with nginx, k8s manifests, failover scripts.
- site-config.js: demo values. The contact details are deliberately fake.

## Run after unpacking
`alembic upgrade head` (migrations are now one chain: ... e1987d5ecc5e -> a7c31f0b9d12 -> b52d9c1e7a40).

## Not tested
Docker image build, docker compose, Kubernetes, live Sarvam and Langfuse, a browser.

## Open
- Pillow advisory CVE-2026-137940.
- Two load tests exist: loadtest/ and scripts/proof/. Pick one.
