#!/usr/bin/env bash
# DANGER: replaces the live database with a backup. Usage: deploy/restore.sh backups/<file> --yes
set -euo pipefail
file="$(realpath "${1:?backup file}")"
[ "${2:-}" = "--yes" ] || { echo "This overwrites the live database. Add --yes to continue." >&2; exit 1; }
source "$(dirname "$0")/common.sh"
if [ -n "$DB_EXEC" ]; then docker compose stop api scheduler worker; fi
crypt -d -in "$file" | $DB_EXEC pg_restore -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --no-owner \
  --single-transaction --exit-on-error
if [ -n "$DB_EXEC" ]; then docker compose start api scheduler worker; fi
echo "Restored $file"
