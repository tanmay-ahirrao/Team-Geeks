# Part A: limits and config

## Email-code endpoints
- Before: 10 calls a minute per IP, shared by everyone on it.
- Now: 10 a minute per verified user (session or sign-in token), 200 per IP, and 10 wrong codes per IP across all accounts.
- Sign-in and address verification count wrong codes separately.
- Once 10 wrong codes from one IP are reached, that kind of check pauses for everyone on the IP for up to a minute.
  Raise `RATE_LIMIT_OTP_FAILS_PER_MIN` for a large room; this also allows faster guessing.
- The per-code attempt cap, resend wait and hourly send cap are unchanged.

## Breaking change
- `TRUSTED_PROXY_COUNT` is removed. A deployment that used it must set `TRUSTED_PROXIES`, or all visitors look like the proxy.

## Config
- `.env.example`: `AGENT_MAX_MODEL_CALLS` renamed to `AGENT_MODEL_CALL_BUDGET`; `REDIS_URL` and the OTP limits added.
  Rename the line in an existing `.env` too.
