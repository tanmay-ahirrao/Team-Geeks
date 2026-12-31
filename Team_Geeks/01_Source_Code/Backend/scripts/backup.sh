#!/bin/sh
# Database backup. Uses PG_URL if set, otherwise the "db" service of docker compose.
set -eu
umask 077
dir=${BACKUP_DIR:-backups}
mkdir -p "$dir"
out="$dir/grievance-$(date -u +%Y%m%dT%H%M%SZ).dump"
if [ -n "${PG_URL:-}" ]; then
  pg_dump --format=custom --no-owner --dbname="$PG_URL" > "$out.part"
else
  docker compose exec -T db pg_dump --format=custom --no-owner -U grievance grievance > "$out.part"
fi
mv "$out.part" "$out"      # a half-written dump never looks like a backup
echo "$out"
