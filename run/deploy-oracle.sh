#!/usr/bin/env bash
# Safe deploy to Oracle VM: NEVER overwrites .env, cookies, artifacts, or live server data/
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-myserver}"

rsync -av --delete \
  --exclude='.env' \
  --exclude='.venv*' \
  --exclude='artifacts/' \
  --exclude='data/' \
  --exclude='*.log' \
  --exclude='youtube_cookies.txt' \
  --exclude='*cookies*.txt' \
  "${REPO_DIR}/" "${TARGET}:~/az-linguistic-engine/"

ssh "${TARGET}" "sudo systemctl restart az-ml-engine az-telegram-bot && sudo systemctl status az-ml-engine az-telegram-bot --no-pager"
