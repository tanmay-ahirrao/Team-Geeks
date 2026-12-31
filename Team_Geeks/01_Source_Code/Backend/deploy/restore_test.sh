#!/usr/bin/env bash
# Proves the newest backup (or the file given) can be restored: loads it into a throwaway database and counts rows.
set -euo pipefail
source "$(dirname "$0")/common.sh"
file="${1:-$(ls -1 "$BACKUP_DIR"/grievance-*.dump.enc 2>/dev/null | tail -n 1)}"
[ -f "$file" ] || { echo "No backup found" >&2; exit 1; }
test_db=restore_test
$DB_EXEC dropdb -U "$DB_USER" --if-exists "$test_db"
$DB_EXEC createdb -U "$DB_USER" "$test_db"
trap '$DB_EXEC dropdb -U "$DB_USER" --if-exists "$test_db"' EXIT
crypt -d -in "$file" | $DB_EXEC pg_restore -U "$DB_USER" -d "$test_db" --no-owner --exit-on-error
for table in users grievances alembic_version; do
  n=$($DB_EXEC psql -U "$DB_USER" -d "$test_db" -tAc "select count(*) from $table")
  echo "$table: $n rows"
done
echo "Restore test passed: $file"
