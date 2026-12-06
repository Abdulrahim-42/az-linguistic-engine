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

echo "Backup done : $ARCHIVE ($(du -h "$ARCHIVE" | cut -f1))"
echo "Checksum    : $ARCHIVE.sha256"
echo "Audio copy  : $DEST/azlingo-audio-$STAMP.tar.gz (if corpus exists)"
echo ""
echo "3-2-1 reminder:"
echo "  copy #2 -> external HDD : cp $DEST/azlingo-* /mnt/your-hdd/az-backups/"
echo "  copy #3 -> cloud drive  : upload azlingo-* archives (contains .env with secrets -> keep folder private)"
