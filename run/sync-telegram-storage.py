#!/usr/bin/env python3
"""Sync all local audio (crowd submissions + YouTube segments) to Telegram storage,
and optionally delete local audio files ONLY after confirming Telegram file_ids exist.

Usage:
    apps/ml-engine/.venv312/bin/python run/sync-telegram-storage.py
    apps/ml-engine/.venv312/bin/python run/sync-telegram-storage.py --delete-local
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ML_ENGINE_DIR = REPO / "apps" / "ml-engine"
if str(ML_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ML_ENGINE_DIR))

from services import tg_storage_service  # noqa: E402
from services.dataset_consistency_service import rebuild_processed_audio  # noqa: E402
from services.processing_service import get_db_connection  # noqa: E402


DATASET_ROOT = Path(
    os.environ.get("DATA_STORAGE_PATH", str(REPO / "data" / "telegram-collector-dataset"))
)
METADATA_DIR = DATASET_ROOT / "metadata"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sync_crowd_submissions(*, delete_local: bool) -> dict:
    stats = {"checked": 0, "rebuilt": 0, "uploaded": 0, "deleted": 0, "failed": 0}
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, raw_path, processed_path, raw_file_id, processed_file_id, status
                FROM submissions
                ORDER BY id ASC
                """
            )
            rows = cur.fetchall() or []

        for row in rows:
            stats["checked"] += 1
            sid = row["id"]
            raw_path = Path(row["raw_path"]) if row.get("raw_path") else None
            proc_path = Path(row["processed_path"]) if row.get("processed_path") else None
            raw_fid = row.get("raw_file_id")
            proc_fid = row.get("processed_file_id")

            # Rebuild missing processed .wav from local raw .ogg (or from Telegram raw_file_id)
            if not proc_fid and proc_path and not proc_path.exists():
                temp_raw = None
                src_raw = raw_path if (raw_path and raw_path.exists()) else None
                if src_raw is None and raw_fid and raw_path:
                    temp_raw = tg_storage_service.download_file(raw_fid, raw_path)
                    src_raw = temp_raw
                if src_raw and src_raw.exists():
                    try:
                        rebuild_processed_audio(str(src_raw), str(proc_path))
                        stats["rebuilt"] += 1
                        print(f"[crowd #{sid}] rebuilt processed audio -> {proc_path.name}")
                    except Exception as exc:
                        stats["failed"] += 1
                        print(f"[crowd #{sid}] rebuild FAILED: {exc}")

            if not raw_fid and raw_path and raw_path.exists():
                try:
                    raw_fid = tg_storage_service.upload_file(
                        raw_path, caption=f"raw crowd #{sid} {raw_path.name}"
                    )
                    if raw_fid:
                        with conn.cursor() as cur:
                            cur.execute(
                                "UPDATE submissions SET raw_file_id = %s WHERE id = %s",
                                (raw_fid, sid),
                            )
                        stats["uploaded"] += 1
                        print(f"[crowd #{sid}] uploaded raw -> {raw_fid[:24]}")
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"[crowd #{sid}] raw upload FAILED: {exc}")

            if not proc_fid and proc_path and proc_path.exists():
                try:
                    proc_fid = tg_storage_service.upload_file(
                        proc_path, caption=f"processed crowd #{sid} {proc_path.name}"
                    )
                    if proc_fid:
                        with conn.cursor() as cur:
                            cur.execute(
                                "UPDATE submissions SET processed_file_id = %s WHERE id = %s",
                                (proc_fid, sid),
                            )
                        stats["uploaded"] += 1
                        print(f"[crowd #{sid}] uploaded processed -> {proc_fid[:24]}")
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"[crowd #{sid}] processed upload FAILED: {exc}")

            if delete_local:
                if raw_fid and raw_path and raw_path.exists():
                    raw_path.unlink()
                    stats["deleted"] += 1
                if proc_fid and proc_path and proc_path.exists():
                    proc_path.unlink()
                    stats["deleted"] += 1

    return stats


def sync_youtube_corpus(*, delete_local: bool) -> dict:
    stats = {
        "videos": 0,
        "segments_uploaded": 0,
        "raw_uploaded": 0,
        "already_stored": 0,
        "missing_local_no_id": 0,
        "deleted": 0,
        "failed": 0,
        "skipped_oversize_raw": [],
    }
    prov_files = sorted(METADATA_DIR.glob("provenance_*.json"))
    for prov_path in prov_files:
        provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        video_id = provenance.get("video_id") or prov_path.stem.replace("provenance_", "")
        stats["videos"] += 1
        dirty = False

        # Upload segment WAVs missing storage_file_id
        for seg in provenance.get("segments", []):
            seg_path = Path(seg["path"]) if seg.get("path") else None
            if seg.get("storage_file_id"):
                stats["already_stored"] += 1
            elif seg.get("passed_gate", True) and seg_path and seg_path.exists():
                try:
                    if not seg.get("sha256"):
                        seg["sha256"] = _sha256(seg_path)
                    caption = f"{seg_path.name} | youtube_{video_id} | {seg_path.stem}"
                    file_id = tg_storage_service.upload_file(seg_path, caption=caption)
                    if file_id:
                        seg["storage_file_id"] = file_id
                        seg["storage_status"] = "uploaded"
                        seg["uploaded_at"] = _now_iso()
                        dirty = True
                        stats["segments_uploaded"] += 1
                        print(f"[yt {video_id}] uploaded {seg_path.name} -> {file_id[:24]}")
                        # Gentle pacing to stay well below Telegram FloodWait
                        time.sleep(0.35)
                except Exception as exc:
                    seg["storage_status"] = f"upload_failed: {str(exc)[:200]}"
                    dirty = True
                    stats["failed"] += 1
                    print(f"[yt {video_id}] upload FAILED {seg_path.name}: {exc}")
            elif seg.get("passed_gate", True):
                stats["missing_local_no_id"] += 1
                print(f"[yt {video_id}] WARNING: missing locally and no storage_file_id: {seg.get('path')}")

            if dirty:
                prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
                dirty = False

        # Upload raw source audio if <= Telegram Bot API 49 MB limit
        raw_path = Path(provenance["raw_path"]) if provenance.get("raw_path") else None
        if raw_path and raw_path.exists() and not provenance.get("raw_storage_file_id"):
            size = raw_path.stat().st_size
            if size <= tg_storage_service.MAX_BOT_UPLOAD_BYTES:
                try:
                    raw_fid = tg_storage_service.upload_file(
                        raw_path,
                        caption=f"raw_yt_{video_id}_{raw_path.name}",
                        mime_type="application/octet-stream",
                    )
                    if raw_fid:
                        provenance["raw_storage_file_id"] = raw_fid
                        provenance["raw_uploaded_at"] = _now_iso()
                        prov_path.write_text(
                            json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                        stats["raw_uploaded"] += 1
                        print(f"[yt {video_id}] uploaded raw {raw_path.name} -> {raw_fid[:24]}")
                        time.sleep(0.35)
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"[yt {video_id}] raw upload FAILED {raw_path.name}: {exc}")
            else:
                stats["skipped_oversize_raw"].append({"video_id": video_id, "path": str(raw_path), "bytes": size})
                print(
                    f"[yt {video_id}] raw {raw_path.name} is {size / (1024 * 1024):.1f} MB "
                    "(exceeds 50 MB Bot API limit — keeping locally)"
                )

        if delete_local:
            for seg in provenance.get("segments", []):
                seg_path = Path(seg["path"]) if seg.get("path") else None
                if not seg_path or not seg_path.exists():
                    continue
                if seg.get("storage_file_id") or not seg.get("passed_gate", True):
                    seg_path.unlink()
                    stats["deleted"] += 1
            if raw_path and raw_path.exists() and provenance.get("raw_storage_file_id"):
                raw_path.unlink()
                stats["deleted"] += 1

    # Remove empty audio directories under raw/ and processed/
    if delete_local:
        for base in (DATASET_ROOT / "raw", DATASET_ROOT / "processed"):
            if not base.exists():
                continue
            for root, dirs, files in os.walk(base, topdown=False):
                p = Path(root)
                if p == base:
                    continue
                if not any(p.iterdir()):
                    p.rmdir()

    return stats


def main():
    parser = argparse.ArgumentParser(description="Backfill audio to Telegram storage and optionally prune local copies.")
    parser.add_argument(
        "--delete-local",
        action="store_true",
        help="Delete local audio files after confirming Telegram file_id is recorded.",
    )
    args = parser.parse_args()

    if not tg_storage_service.is_configured():
        sys.exit("ERROR: BOT_TOKEN or TELEGRAM_STORAGE_CHAT_ID not configured in .env")

    crowd_stats = sync_crowd_submissions(delete_local=args.delete_local)
    yt_stats = sync_youtube_corpus(delete_local=args.delete_local)
    print("\n=== SYNC SUMMARY ===")
    print("Crowd:", json.dumps(crowd_stats))
    print("YouTube:", json.dumps(yt_stats))


if __name__ == "__main__":
    main()
