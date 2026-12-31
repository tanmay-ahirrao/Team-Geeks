# Webhook, dispute/reopen

## Webhook
- The worker posts to `WEBHOOK_URL` (.env) when a work order is created. Empty URL = nothing is sent.
- Payload: event, work_order_id, reference_no, department_id, priority. No complaint text, location or citizen data.
- Timeout 5 s; retries with backoff on network errors, 408, 425, 429 and 5xx, up to 5 attempts. Redirects are not followed.
- A delivered row is not sent again. A crash mid-send can resend with the same `Idempotency-Key`.
- New table `webhook_deliveries` (revision `b52d9c1e7a40`). Run `alembic upgrade head`.
- Local demo: `python scripts/mock_webhook.py`.

## Fix found by the end-to-end test
- Two status notifications of the same kind within one second shared a key, so the second was dropped.

## Tests
`tests/test_webhook.py`, `tests/test_dispute_reopen_e2e.py`.

## Merge note
If you also apply the earlier "loose ends" changes, its revision `a7c31f0b9d12` has the same parent as this one.
Set `down_revision = 'a7c31f0b9d12'` in `b52d9c1e7a40_webhook_deliveries.py`, or Alembic will see two heads.
