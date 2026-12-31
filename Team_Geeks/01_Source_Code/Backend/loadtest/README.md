# Load test (Locust, fake AI)

No real AI calls and no AI cost: `fake_ai.py` answers in Sarvam's shape after `FAKE_AI_DELAY` seconds (default 1.5).

```bash
pip install -r requirements.txt            # the app's environment
python -m venv /tmp/lt && /tmp/lt/bin/pip install -r loadtest/requirements.txt
DATABASE_URL=postgresql://user:pass@localhost:5432/throwaway LOCUST=/tmp/lt/bin/locust sh loadtest/run.sh 50 200 500
```
Use a throwaway database: the run creates hundreds of accounts and complaints. Rate limits are lifted by the script
because every virtual user has the same IP. `DURATION` (default 60s) and `WEB_CONCURRENCY` (default 4) can be set.

## Measured on 25 December 2026
One CPU shared by the app, PostgreSQL 16, the fake AI and Locust; 4 web processes; 45 s per step (40 s for 50).
These show how the code behaves under pressure, not what a real server can carry.

| Users asked for | Requests | Failed | Median | Notes |
|---|---|---|---|---|
| 50 | 453 | 0 | 94 ms | chat 1.5 s, filing a complaint 6.2 s (several AI calls in one request) |
| 200 | 347 | 20 (6%) | 20 s | sign-up median 28 s; only 1 complaint filing finished |
| 500 | 214 | 28 (13%) | 24 s | 165 sign-ups completed, so 500 active users was never reached |

The 500 step ran straight after the 200 step on the same server. Run it on the real deployment before relying on it.
