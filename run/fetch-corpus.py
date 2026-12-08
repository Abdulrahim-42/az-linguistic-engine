#!/usr/bin/env python3
"""Fetch corpus from the private Telegram storage channel back to local data/.

TEMPORARY mode: audio lives in Telegram (until the university server arrives).
Run this BEFORE training, manifest export or dataset-consistency checks.

Usage:
    apps/telegram-bot/.venv312/bin/python run/fetch-corpus.py

Requires in .env: BOT_TOKEN, TELEGRAM_STORAGE_CHAT_ID, DB_*.
"""

import json
import os
import sys

import psycopg
import requests
from psycopg.rows import dict_row

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO, "apps", "telegram-bot"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(REPO, ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_STORAGE_CHAT_ID", "")


def db_connection():
    config = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "az_speech_ml"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
        "row_factory": dict_row,
    }
    return psycopg.connect(**config)


def download(file_id, dest):
    if dest and os.path.exists(dest) and os.path.getsize(dest) > 0:
        return "exists"
    if not file_id or not dest:
        return "skip"
    info = requests.get(
        f"https://api.telegram.org/bot{BOT_TOKEN}/getFile",
        params={"file_id": file_id},
        timeout=30,
    )
    info.raise_for_status()
    file_path = info.json()["result"]["file_path"]
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with requests.get(
        f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}", stream=True, timeout=120
    ) as response:
        response.raise_for_status()
        with open(dest, "wb") as handle:
            for chunk in response.iter_content(1 << 16):
                handle.write(chunk)
    return "downloaded"


def fetch_youtube_provenance():
    """Restore YouTube segments from provenance_*.json storage_file_ids."""
    meta_dir = os.path.join(REPO, "data", "telegram-collector-dataset", "metadata")
    if not os.path.isdir(meta_dir):
        print("No metadata dir — nothing to restore.")
        return
    prov_files = sorted(
        os.path.join(meta_dir, name) for name in os.listdir(meta_dir)
        if name.startswith("provenance_") and name.endswith(".json")
    )
    if not prov_files:
        print("No provenance files found.")
        return

    downloaded = existed = failed = no_id = 0
    for prov_file in prov_files:
        try:
            with open(prov_file, encoding="utf-8") as handle:
                provenance = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"skip {os.path.basename(prov_file)}: {exc}")
            continue
        video_id = provenance.get("video_id", "?")
        for seg in provenance.get("segments", []):
            dest = seg.get("path")
            file_id = seg.get("storage_file_id")
            if not dest:
                continue
            if not file_id:
                no_id += 1
                continue
            try:
                state = download(file_id, dest)
                if state == "downloaded":
                    downloaded += 1
                    print(f"[{video_id}] {os.path.basename(dest)} downloaded")
                elif state == "exists":
                    existed += 1
                else:
                    no_id += 1
            except Exception as exc:
                failed += 1
                print(f"[{video_id}] FAILED {dest}: {exc}")
    print(
        f"\nYouTube segments: downloaded={downloaded} already-local={existed} "
        f"failed={failed} no-file-id={no_id}"
    )


def main():
    if not BOT_TOKEN or not CHAT_ID:
        sys.exit("ERROR: BOT_TOKEN or TELEGRAM_STORAGE_CHAT_ID missing in .env")

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, raw_path, processed_path, raw_file_id, processed_file_id
                FROM submissions
                WHERE raw_file_id IS NOT NULL OR processed_file_id IS NOT NULL
                ORDER BY id
                """
            )
            rows = cur.fetchall()

    if not rows:
        print("No submissions with Telegram file_ids found.")
        fetch_youtube_provenance()
        return

    downloaded = existed = failed = 0
    for row in rows:
        for file_id, dest in (
            (row["raw_file_id"], row["raw_path"]),
            (row["processed_file_id"], row["processed_path"]),
        ):
            try:
                state = download(file_id, dest)
                if state == "downloaded":
                    downloaded += 1
                    print(f"[{row['id']}] downloaded -> {dest}")
                elif state == "exists":
                    existed += 1
                else:
                    print(f"[{row['id']}] skipped (no file_id/path)")
            except Exception as exc:
                failed += 1
                print(f"[{row['id']}] FAILED {dest}: {exc}")

    print(
        f"\nDone. submissions={len(rows)} downloaded={downloaded} "
        f"already-local={existed} failed={failed}"
    )

    fetch_youtube_provenance()


if __name__ == "__main__":
    main()
