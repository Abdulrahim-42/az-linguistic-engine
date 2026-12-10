#!/usr/bin/env bash
# Bootstrap az-linguistic-engine on an Oracle Cloud Free Tier Ubuntu VM (ARM64 or x86_64).
# Run ON the Oracle server inside the repo directory:
#   chmod +x run/oracle/setup-oracle.sh && ./run/oracle/setup-oracle.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
APP_USER="${SUDO_USER:-$USER}"
ARCH="$(uname -m)"

echo "=== AzLingoBot Oracle Setup (arch=$ARCH, user=$APP_USER, repo=$REPO) ==="

if [ ! -f "$REPO/.env" ]; then
  echo "ERROR: $REPO/.env is missing. Copy your .env first (chmod 600 .env)."
  exit 1
fi
chmod 600 "$REPO/.env"

_env() {
  grep -E "^$1=" "$REPO/.env" 2>/dev/null | head -n1 | cut -d= -f2- | tr -d '"' | tr -d "'" || true
}

DB_NAME="$(_env DB_NAME)"; DB_NAME="${DB_NAME:-az_speech_ml}"
DB_USER="$(_env DB_USER)"; DB_USER="${DB_USER:-az_speech}"
DB_PASS="$(_env DB_PASSWORD)"
if [ -z "$DB_PASS" ]; then
  echo "ERROR: DB_PASSWORD is empty in $REPO/.env"
  exit 1
fi

echo "[1/6] Installing system packages (Python 3.12, PostgreSQL, ffmpeg, build tools)..."
sudo apt-get update -y
sudo apt-get install -y software-properties-common postgresql ffmpeg git ufw build-essential
if ! apt-cache show python3.12 >/dev/null 2>&1; then
  echo "Adding deadsnakes PPA for Python 3.12 on Ubuntu 22.04..."
  sudo add-apt-repository -y ppa:deadsnakes/ppa
  sudo apt-get update -y
fi
sudo apt-get install -y python3.12 python3.12-venv python3.12-dev

echo "[2/6] Setting up Python 3.12 virtualenvs..."
cd "$REPO/apps/ml-engine"
python3.12 -m venv .venv312
./.venv312/bin/pip install --upgrade pip
./.venv312/bin/pip install -r requirements-lite.txt

cd "$REPO/apps/telegram-bot"
python3.12 -m venv .venv312
./.venv312/bin/pip install --upgrade pip
./.venv312/bin/pip install -r requirements.txt

echo "[3/6] Configuring PostgreSQL ($DB_NAME / user=$DB_USER)..."
sudo systemctl enable --now postgresql
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE USER $DB_USER WITH PASSWORD '$DB_PASS';"
sudo -u postgres psql -c "ALTER USER $DB_USER WITH PASSWORD '$DB_PASS';"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;"

# Apply schema/migrations only if base tables do not exist yet (safe if DB dump will be restored)
HAS_USERS="$(PGPASSWORD="$DB_PASS" psql -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" -tAc "SELECT to_regclass('public.users');" || true)"
if [ "$HAS_USERS" != "users" ]; then
  echo "Applying SQL migrations in canonical order..."
  for sql in \
    local-base-schema.sql \
    db-storage-migration.sql \
    speaker-profiles-migration.sql \
    admin-auth-migration.sql \
    admin-role-user-management-migration.sql \
    processing-training-jobs-migration.sql \
    seed-prompts.sql \
    telegram-storage-migration.sql \
    gemini-transcript-migration.sql
  do
    PGPASSWORD="$DB_PASS" psql -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" -f "$REPO/docs/$sql"
  done
else
  echo "Database tables already present — skipping base schema."
fi

echo "[4/6] Securing firewall (SSH rate-limited only; ML Engine & Postgres stay 127.0.0.1-only)..."
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw limit 22/tcp >/dev/null 2>&1 || sudo ufw allow 22/tcp >/dev/null 2>&1 || true
sudo ufw --force enable

echo "[5/6] Configuring bounded journald logs and systemd units..."
sudo mkdir -p /etc/systemd/journald.conf.d
sudo tee /etc/systemd/journald.conf.d/azlingo.conf >/dev/null <<EOF
[Journal]
Storage=persistent
Compress=yes
SystemMaxUse=500M
MaxRetentionSec=14day
EOF
sudo systemctl restart systemd-journald || true

sudo tee /etc/systemd/system/az-ml-engine.service >/dev/null <<EOF
[Unit]
Description=AzLingoBot ML Engine (FastAPI 127.0.0.1:5001)
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$REPO/apps/ml-engine
SyslogIdentifier=az-ml-engine
Environment=PYTHONUNBUFFERED=1
Environment=TELEGRAM_PRUNE_LOCAL=1
ExecStart=$REPO/apps/ml-engine/.venv312/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port 5001
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/az-telegram-bot.service >/dev/null <<EOF
[Unit]
Description=AzLingoBot Unified Telegram Bot
After=network-online.target postgresql.service az-ml-engine.service
Wants=network-online.target az-ml-engine.service

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$REPO/apps/telegram-bot
SyslogIdentifier=az-telegram-bot
Environment=PYTHONUNBUFFERED=1
ExecStart=$REPO/apps/telegram-bot/.venv312/bin/python app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/az-backup.service >/dev/null <<EOF
[Unit]
Description=AzLingoBot Telegram Channel Backup
After=network-online.target postgresql.service

[Service]
Type=oneshot
User=$APP_USER
WorkingDirectory=$REPO
SyslogIdentifier=az-backup
Environment=KEEP_LOCAL=0
ExecStart=/usr/bin/bash $REPO/run/backup.sh
EOF

sudo tee /etc/systemd/system/az-backup.timer >/dev/null <<EOF
[Unit]
Description=Daily AzLingoBot Backup to Telegram Channel

[Timer]
OnCalendar=*-*-* 03:30:00
RandomizedDelaySec=120
Persistent=true

[Install]
WantedBy=timers.target
EOF

echo "[6/6] Reloading systemd..."
sudo systemctl daemon-reload
sudo systemctl enable az-ml-engine az-telegram-bot az-backup.timer

echo ""
echo "Setup complete! Remember:"
echo "  1. Stop app.py on your laptop FIRST (only 1 polling bot allowed per BOT_TOKEN)."
echo "  2. Start services: sudo systemctl start az-ml-engine az-telegram-bot az-backup.timer"
echo "  3. Check logs:     journalctl -u az-ml-engine -u az-telegram-bot -f"
echo "  4. Test backup:    ./run/backup.sh"
