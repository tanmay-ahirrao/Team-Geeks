#!/usr/bin/env bash
# Encrypted database backup (photos are stored in the database, so they are included).
set -euo pipefail
source "$(dirname "$0")/common.sh"
umask 077
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/grievance-$(date -u +%Y%m%dT%H%M%SZ).dump.enc"
trap 'rm -f "$out.tmp"' EXIT
$DB_EXEC pg_dump -U "$DB_USER" -Fc "$DB_NAME" | crypt > "$out.tmp"
mv "$out.tmp" "$out"
echo "Backup written: $out"
find "$BACKUP_DIR" -name 'grievance-*.dump.enc' -mtime +"$(envval BACKUP_KEEP_DAYS | grep . || echo 14)" -delete
url="$(envval BACKUP_UPLOAD_URL)"
if [ -n "$url" ]; then
  curl -fsS -T "$out" "${url%/}/$(basename "$out")"
  echo "Copied off the server."
else
  echo "WARNING: BACKUP_UPLOAD_URL is empty; this backup exists only on this machine." >&2
fi
