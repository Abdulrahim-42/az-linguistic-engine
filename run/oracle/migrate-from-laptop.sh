#!/usr/bin/env bash
# Sync repo, metadata (provenance_*.json, records.csv), .env, and PostgreSQL DB
# from your laptop to the Oracle Cloud VM, then bootstrap and start services.
#
# Usage (from repo root on your laptop):
#   ./run/oracle/migrate-from-laptop.sh /path/to/oyna-oracle-ssh-key.pem ubuntu@82.70.208.130
set -euo pipefail

KEY_PATH="${1:-oyna-oracle-ssh-key.pem}"
HOST="${2:-ubuntu@82.70.208.130}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
REMOTE_REPO="~/az-linguistic-engine"

if [ ! -f "$KEY_PATH" ]; then
  echo "ERROR: SSH key not found: $KEY_PATH"
  echo "Usage: $0 /path/to/oyna-oracle-ssh-key.pem ubuntu@82.70.208.130"
  exit 1
fi
chmod 600 "$KEY_PATH"

if [ ! -f "$REPO/.env" ]; then
  echo "ERROR: $REPO/.env not found."
  exit 1
fi

_env() {
  grep -E "^$1=" "$REPO/.env" 2>/dev/null | head -n1 | cut -d= -f2- | tr -d '"' | tr -d "'" || true
}
DB_NAME="$(_env DB_NAME)"; DB_NAME="${DB_NAME:-az_speech_ml}"
DB_USER="$(_env DB_USER)"; DB_USER="${DB_USER:-az_speech}"
DB_PASS="$(_env DB_PASSWORD)"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "[1/5] Dumping local PostgreSQL database ($DB_NAME)..."
PGPASSWORD="$DB_PASS" pg_dump -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" --clean --if-exists > "$TMP_DIR/db_dump.sql"

echo "[2/5] Creating remote directory and syncing project code + metadata + .env..."
SSH_OPTS="-i $KEY_PATH -o StrictHostKeyChecking=accept-new"
ssh $SSH_OPTS "$HOST" "mkdir -p $REMOTE_REPO"

rsync -az --delete \
  --exclude='.git' \
  --exclude='.venv*' \
  --exclude='__pycache__' \
  --exclude='*.log' \
  --exclude='artifacts/' \
  --exclude='data/telegram-collector-dataset/raw/' \
  --exclude='data/telegram-collector-dataset/processed/' \
  -e "ssh $SSH_OPTS" \
  "$REPO/" "$HOST:$REMOTE_REPO/"

scp $SSH_OPTS "$TMP_DIR/db_dump.sql" "$HOST:/tmp/az_db_dump.sql"

echo "[3/5] Running setup-oracle.sh on $HOST..."
ssh $SSH_OPTS "$HOST" "chmod +x $REMOTE_REPO/run/oracle/setup-oracle.sh $REMOTE_REPO/run/backup.sh && $REMOTE_REPO/run/oracle/setup-oracle.sh"

echo "[4/5] Restoring PostgreSQL database on $HOST..."
ssh $SSH_OPTS "$HOST" "PGPASSWORD='$DB_PASS' psql -h 127.0.0.1 -U '$DB_USER' -d '$DB_NAME' -f /tmp/az_db_dump.sql && rm -f /tmp/az_db_dump.sql"

echo "[5/5] IMPORTANT: Stop your laptop bot (app.py) to avoid Telegram 409 Conflict!"
echo "Then start the Oracle services with:"
echo "  ssh -i $KEY_PATH $HOST 'sudo systemctl restart az-ml-engine az-telegram-bot && sudo systemctl start az-backup.timer'"
echo "And verify with:"
echo "  ssh -i $KEY_PATH $HOST 'curl -s http://127.0.0.1:5001/dataset/analytics'"
