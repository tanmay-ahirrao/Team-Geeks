# Shared by the backup scripts. DB_EXEC="" runs the PostgreSQL tools directly instead of inside the db container.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
envval() {   # NAME: the environment wins, then .env
  local v="${!1:-}"
  [ -n "$v" ] || v="$(sed -n "s/^$1=//p" .env 2>/dev/null | tail -n 1 | tr -d '\r')"
  printf '%s' "$v"
}
DB_EXEC="${DB_EXEC-docker compose exec -T db}"
DB_USER="${DB_USER:-grievance}"
DB_NAME="${DB_NAME:-grievance}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
BACKUP_PASSPHRASE="$(envval BACKUP_PASSPHRASE)"
[ -n "$BACKUP_PASSPHRASE" ] || { echo "BACKUP_PASSPHRASE is not set" >&2; exit 1; }
export BACKUP_PASSPHRASE
crypt() { openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_PASSPHRASE "$@"; }
