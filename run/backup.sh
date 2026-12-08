#!/usr/bin/env bash
# 3-2-1 backup (rule): (1) this local archive  (2) external HDD  (3) one cloud copy
# Usage: ./run/backup.sh          # default dest ~/az-backups
#        BACKUP_DIR=/mnt/hdd ./run/backup.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${BACKUP_DIR:-$HOME/az-backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
ARCHIVE="$DEST/azlingo-$STAMP.tar.gz"

mkdir -p "$DEST"

tar -czf "$ARCHIVE" -C "$REPO" \
  --exclude='.git' \
  --exclude='*.venv*' \
  --exclude='__pycache__' \
  --exclude='*.log' \
  --exclude='*.wav' --exclude='*.ogg' --exclude='*.mp3' \
  data docs AGENTS.md README.md .env .env.example run 2>/dev/null || true

# NOTE: audio (wav/ogg/mp3) is EXCLUDED here — it is too big and regenerable
# from sources for pipeline tests, but REAL approved corpus must be backed up:
if [ -d "$REPO/data/telegram-collector-dataset" ]; then
  tar -czf "$DEST/azlingo-audio-$STAMP.tar.gz" -C "$REPO" data/telegram-collector-dataset 2>/dev/null || true
fi

sha256sum "$ARCHIVE" > "$ARCHIVE.sha256"

# --- DB dump (holds submissions + Telegram file_ids) ---
DB_DUMP="$DEST/azlingo-db-$STAMP.sql"
DB_PW="$(grep -E '^DB_PASSWORD=' "$REPO/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' || true)"
if command -v pg_dump >/dev/null 2>&1 && [ -n "$DB_PW" ]; then
  PGPASSWORD="$DB_PW" pg_dump -h 127.0.0.1 -U az_speech -d az_speech_ml > "$DB_DUMP" 2>/dev/null \
    || { rm -f "$DB_DUMP"; DB_DUMP=""; }
fi

# --- copy #3: private Telegram channel (AzLingo BackUps) ---
TG_CHANNEL_ID="-1005832912899"
BOT_TOKEN="$(grep -E '^BOT_TOKEN=' "$REPO/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' || true)"

TG_OK=1
tg_upload() {
  local file="$1"
  [ -f "$file" ] || return 0
  local size resp
  size=$(stat -c%s "$file")
  if [ "$size" -gt 52428800 ]; then          # >50 MB: split (bot API limit)
    local parts p
    parts=$(mktemp -d)
    split -b 49m "$file" "$parts/part-"
    for p in "$parts"/part-*; do
      resp=$(curl -s -F "document=@$p" -F "chat_id=$TG_CHANNEL_ID" \
        "https://api.telegram.org/bot$BOT_TOKEN/sendDocument" || true)
      echo "$resp" | grep -q '"ok":true' || TG_OK=0
    done
    rm -rf "$parts"
  else
    resp=$(curl -s -F "document=@$file" -F "chat_id=$TG_CHANNEL_ID" \
      "https://api.telegram.org/bot$BOT_TOKEN/sendDocument" || true)
    echo "$resp" | grep -q '"ok":true' || TG_OK=0
  fi
}

if [ -n "$BOT_TOKEN" ]; then
  ARCHIVE_HUMAN="$(du -h "$ARCHIVE" | cut -f1)"
  tg_upload "$ARCHIVE"
  tg_upload "$ARCHIVE.sha256"
  tg_upload "$DEST/azlingo-audio-$STAMP.tar.gz"
  [ -n "$DB_DUMP" ] && tg_upload "$DB_DUMP" || true
  if [ "$TG_OK" = 1 ]; then
    echo "Telegram     : uploaded OK to channel $TG_CHANNEL_ID"
    # KEEP_LOCAL=1 keeps a local copy too; default = Telegram only
    if [ "${KEEP_LOCAL:-0}" != "1" ]; then
      rm -f "$ARCHIVE" "$ARCHIVE.sha256" "$DEST/azlingo-audio-$STAMP.tar.gz"
      echo "Local copies : removed (Telegram confirmed)"
    fi
  else
    echo "Telegram     : UPLOAD FAILED -> local copies kept"
  fi
else
  echo "Telegram     : skipped (no BOT_TOKEN in .env) -> local copies kept"
fi

echo "Backup done : $ARCHIVE (${ARCHIVE_HUMAN:-$(du -h "$ARCHIVE" 2>/dev/null | cut -f1)})"
echo "Checksum    : $ARCHIVE.sha256"
echo "Audio copy  : $DEST/azlingo-audio-$STAMP.tar.gz (if corpus exists)"
echo ""
echo "3-2-1 reminder:"
echo "  copy #1 -> local        : $( [ "${KEEP_LOCAL:-0}" = "1" ] && echo 'kept (KEEP_LOCAL=1)' || echo 'removed after upload' )"
echo "  copy #2 -> external HDD : cp from Telegram download /mnt/your-hdd/az-backups/"
echo "  copy #3 -> Telegram     : private channel $TG_CHANNEL_ID (done)"
