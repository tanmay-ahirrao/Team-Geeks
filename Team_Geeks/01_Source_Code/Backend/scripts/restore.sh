#!/bin/sh
# Replace the database contents with a dump. Stop web and worker first. All or nothing: any error rolls back.
set -eu
dump=${1:?usage: sh scripts/restore.sh backups/grievance-<time>.dump}
[ -s "$dump" ] || { echo "no such dump: $dump" >&2; exit 1; }
opts="--clean --if-exists --no-owner --single-transaction --exit-on-error"
if [ -n "${PG_URL:-}" ]; then
  pg_restore $opts --dbname="$PG_URL" "$dump"
else
  docker compose exec -T db pg_restore $opts -U grievance -d grievance < "$dump"
fi
echo "restored $dump"
