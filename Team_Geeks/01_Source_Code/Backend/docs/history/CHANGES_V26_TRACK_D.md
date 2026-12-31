# V26 Track D: queue ranking

Flag (off by default): QUEUE_RANKING_ENABLED. Independent of AGENTS_ENABLED. No model is used.

## Added
- app/services/queue_ranking.py: rank_queue() is the single ranking function. Calculated per request, never stored.
- GET /api/queue and GET /api/queue/alerts (staff only; 404 while the flag is off).
- Table queue_alerts: one L6 and one DEADLINE alert per case, raised by the existing scheduler cycle.

## Order
Level (L6 first), then rank score within the level, then older first.

## Rules
- Open = RECEIVED, TRIAGED, IN_PROGRESS, ESCALATED, DISPUTED_REOPENED, SENSITIVE_HOLD.
- A confirmed incident is one entry: the first report plus officer-confirmed members.
- Officers see their departments only; an officer with no department sees nothing. Admins see all.
- Sensitive cases show no category, location or due date and are never merged.
- Alerts change no level, send no citizen message and add no SLA escalation.

## Limits
- Alerts need the scheduler (SCHEDULER_ENABLED and SCHEDULER_LEADER). They are in-app only, with no acknowledge step.
- /api/sla/alerts is NOT department scoped in this copy. It was not changed.
- Not run on PostgreSQL.
