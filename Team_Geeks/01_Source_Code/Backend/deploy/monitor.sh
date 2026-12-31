#!/usr/bin/env bash
# Run every 5 minutes from cron. Emails ALERT_EMAIL when something breaks and again when it recovers.
# It cannot report that the whole server is down: use an outside uptime checker for that.
set -uo pipefail
cd "$(dirname "$0")/.."
problems=""
note() { problems="$problems$1; "; }
curl -fsS -m 10 http://127.0.0.1:8080/api/ready >/dev/null || note "app is not ready"
for service in db redis api scheduler worker nginx caddy; do
  docker compose ps --status running --services \
    | grep -qx "$service" || note "$service is not running"
done
[ "$(df --output=pcent . | tail -n 1 | tr -dc 0-9)" -lt 85 ] || note "disk is over 85% full"
[ -n "$(find backups -name 'grievance-*.dump.enc' -mmin -1560 2>/dev/null)" ] || note "no backup in 26 hours"
errors=$(docker compose logs --since 5m api scheduler worker 2>/dev/null | grep -c -E " ERROR |Traceback" || true)
[ "${errors:-0}" -eq 0 ] || note "errors in the log"
state=.monitor_state
last="$(cat "$state" 2>/dev/null || true)"
if [ "$problems" != "$last" ]; then
  message="${problems:-All checks are passing again.}"
  # Only remember the state once the email has gone, so a failed send is retried.
  if docker compose run --rm --no-deps -T api python -m scripts.alert "$message"; then printf '%s' "$problems" > "$state"; fi
fi
