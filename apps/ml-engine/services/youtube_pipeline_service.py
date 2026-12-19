"""YouTube pipeline: ingest (download + split) → Gemini transcribe (sovereignty §8).

Wraps tools/youtube_ingest.py (the tested download/split engine) and adds the
transcription stage. Transcripts are written to:
  - metadata/provenance_{video_id}.json  (per segment, status=unverified)
  - metadata/records.csv                (text column of kept segments)

Human verify (admin review) is still required before any transcript becomes
training ground truth — Gemini output is a candidate, never truth.
"""

import csv
import json
import logging
import os
import random
import sys
import zlib
from pathlib import Path

from services import gemini_service, tg_storage_service

logger = logging.getLogger(__name__)


def _load_ingest_tool():
    tools_dir = Path(__file__).resolve().parents[1] / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    import youtube_ingest  # noqa: PLC0411 — tool lives outside the package

    return youtube_ingest


def _provenance_path(video_id: str) -> Path:
    tool = _load_ingest_tool()
    return tool.METADATA_DIR / f"provenance_{video_id}.json"


def _ingest_with_storage(
    source: str,
    local_file: str | None,
    max_segments: int,
    speaker_id: str,
    purpose: str,
    prune_local: bool,
) -> dict:
    """Shared engine: split (download OR local file) and push every kept segment
    to the Telegram storage channel IMMEDIATELY (per segment, during the split loop).

    Returns result dict; raises on failure. Gemini is NOT involved here — the
    data lands in storage whether transcription ever runs or not.
    Re-ingest safety lives in the tool: it carries over storage_file_id/transcripts
    ONLY when the segment bytes (sha256) are identical.
    """
    tool = _load_ingest_tool()

    uploaded = failed_uploads = skipped = 0
    storage_enabled = tg_storage_service.is_configured()

    def on_segment(seg_path, entry):
        nonlocal uploaded, failed_uploads, skipped
        if entry.get("storage_file_id"):
            # tool verified identical bytes → already in the channel
            entry["storage_status"] = "already_uploaded"
            skipped += 1
            return
        if not storage_enabled:
            entry["storage_status"] = "storage_disabled"
            return
        caption = f"{entry.get('path', '').split('/')[-1]} | {speaker_id} | {seg_path.stem}"
        file_id, message_id = tg_storage_service.upload_file_with_message(Path(seg_path), caption=caption)
        if file_id:
            entry["storage_file_id"] = file_id
            if message_id:
                entry["storage_message_id"] = message_id
            entry["storage_status"] = "uploaded"
            entry["uploaded_at"] = _now_iso()
            uploaded += 1
            logger.info("Storage upload [%s]: %s -> %s", speaker_id, seg_path.name, file_id[:24])
        else:
            entry["storage_status"] = "upload_failed"
            failed_uploads += 1

    result = tool.ingest(source, speaker_id, local_file, max_segments, on_segment=on_segment, purpose=purpose)
    prov_path = Path(result["provenance"])
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))

    raw_path = Path(result["raw"]) if result.get("raw") else None
    if (
        storage_enabled
        and raw_path
        and raw_path.exists()
        and not provenance.get("raw_storage_file_id")
        and raw_path.stat().st_size <= tg_storage_service.MAX_BOT_UPLOAD_BYTES
    ):
        try:
            raw_fid, raw_mid = tg_storage_service.upload_file_with_message(
                raw_path,
                caption=f"raw_yt_{result['video_id']}_{raw_path.name}",
                mime_type="application/octet-stream",
            )
            if raw_fid:
                provenance["raw_storage_file_id"] = raw_fid
                if raw_mid:
                    provenance["raw_storage_message_id"] = raw_mid
                provenance["raw_uploaded_at"] = _now_iso()
                _write_prov(prov_path, provenance)
        except Exception as exc:
            logger.warning("Raw upload skipped [%s]: %s", result["video_id"], exc)

    pruned = 0
    if prune_local and storage_enabled:
        pruned = prune_uploaded_local_files(result["video_id"])

    kept = [seg for seg in provenance["segments"] if seg.get("passed_gate")]
    return {
        "status": "ok",
        "url": source,
        "video_id": result["video_id"],
        "title": result["title"],
        "raw": result["raw"],
        "segments_kept": result["segments_kept"],
        "segments_total": result["segments_total"],
        "provenance": result["provenance"],
        "segments": kept,
        "storage_enabled": storage_enabled,
        "uploaded": uploaded,
        "upload_failed": failed_uploads,
        "already_stored": skipped,
        "pruned_local": pruned,
        "note": None
        if storage_enabled
        else "storage disabled — set BOT_TOKEN + TELEGRAM_STORAGE_CHAT_ID in .env",
    }


def ingest_url(
    url: str,
    max_segments: int = 0,
    speaker_id: str = "youtube",
    purpose: str = "stt_only",
    prune_local: bool = True,
) -> dict:
    """Download + split a YouTube URL and push every kept segment to Telegram storage."""
    return _ingest_with_storage(url, None, max_segments, speaker_id, purpose, prune_local)


def ingest_local_file(
    path: str,
    max_segments: int = 0,
    speaker_id: str = "local",
    purpose: str = "tts_and_stt",
    prune_local: bool = True,
) -> dict:
    """Split an EXISTING (e.g. echo-cleaned) audio file and push segments to
    Telegram storage — same engine as ingest_url, no download.

    Used for cleaned audiobook / Qur'an audio: clean once, then let the normal
    pipeline slice + store it, exactly like a YouTube link."""
    return _ingest_with_storage(path, path, max_segments, speaker_id, purpose, prune_local)


def _extract_video_id_hint(url: str) -> str | None:
    import re

    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def ingest_batch(
    sources: list[str],
    max_segments: int = 0,
    max_videos: int = 10,
    speaker_id: str = "youtube",
    purpose: str = "stt_only",
    transcribe: bool = False,
    prune_local: bool = True,
    skip_existing: bool = True,
) -> dict:
    """Expand video/playlist/channel URLs and ingest each cleanly into Telegram storage."""
    tool = _load_ingest_tool()
    expanded: list[str] = []
    seen: set[str] = set()
    for src in sources:
        clean = (src or "").strip()
        if not clean:
            continue
        if not clean.startswith(("http://", "https://")):
            clean = f"https://www.youtube.com/watch?v={clean}"
        try:
            urls = tool.expand_source_urls(clean, max_videos=max_videos)
        except Exception as exc:
            logger.warning("Failed to expand source %s: %s", clean, exc)
            urls = [clean]
        for url in urls:
            if url not in seen:
                seen.add(url)
                expanded.append(url)

    results = []
    ok_count = skipped_count = failed_count = total_kept = total_transcribed = 0

    for url in expanded:
        vid_hint = _extract_video_id_hint(url)
        if skip_existing and vid_hint and _provenance_path(vid_hint).exists():
            try:
                existing = json.loads(_provenance_path(vid_hint).read_text(encoding="utf-8"))
                if existing.get("segments_kept", 0) > 0:
                    skipped_count += 1
                    results.append(
                        {
                            "url": url,
                            "video_id": vid_hint,
                            "title": existing.get("title"),
                            "status": "skipped_existing",
                            "segments_kept": existing.get("segments_kept", 0),
                        }
                    )
                    continue
            except (OSError, json.JSONDecodeError):
                pass

        try:
            res = ingest_url(
                url,
                max_segments=max_segments,
                speaker_id=speaker_id,
                purpose=purpose,
                prune_local=False,
            )
            vid = res["video_id"]
            tx_summary = None
            if transcribe and res.get("segments_kept", 0) > 0 and gemini_service.is_configured():
                tx_summary = transcribe_video(vid)
                total_transcribed += int((tx_summary or {}).get("transcribed") or 0)
            if prune_local and res.get("storage_enabled"):
                res["pruned_local"] = prune_uploaded_local_files(vid)
            ok_count += 1
            total_kept += int(res.get("segments_kept") or 0)
            results.append(
                {
                    "url": url,
                    "video_id": vid,
                    "title": res.get("title"),
                    "status": "ok",
                    "segments_kept": res.get("segments_kept", 0),
                    "segments_total": res.get("segments_total", 0),
                    "uploaded": res.get("uploaded", 0),
                    "transcribed": (tx_summary or {}).get("transcribed", 0),
                }
            )
        except Exception as exc:
            failed_count += 1
            logger.warning("Batch ingest failed for %s: %s", url, exc)
            results.append({"url": url, "status": "failed", "error": str(exc)[:300]})

    return {
        "status": "ok" if (ok_count or skipped_count) else "failed",
        "sources_expanded": len(expanded),
        "ingested": ok_count,
        "skipped_existing": skipped_count,
        "failed": failed_count,
        "segments_kept": total_kept,
        "transcribed": total_transcribed,
        "results": results,
    }


def _update_records_csv(text_by_path: dict[str, str], *, overwrite: bool = False) -> int:
    """Fill the text column of records.csv rows whose processed_path we transcribed."""
    if not text_by_path:
        return 0
    tool = _load_ingest_tool()
    records_file = tool.RECORDS_FILE
    if not records_file.exists():
        return 0
    rows = list(csv.reader(records_file.open("r", encoding="utf-8"), delimiter="|"))
    changed = 0
    for row in rows[1:]:
        if len(row) >= 6 and row[5] in text_by_path and (overwrite or not row[3].strip()):
            row[3] = text_by_path[row[5]]
            changed += 1
    if changed:
        with records_file.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, delimiter="|").writerows(rows)
    return changed


def _remove_records_paths(paths: set[str]) -> int:
    """Delete records.csv rows whose processed_path is in `paths`."""
    if not paths:
        return 0
    tool = _load_ingest_tool()
    records_file = tool.RECORDS_FILE
    if not records_file.exists():
        return 0
    rows = list(csv.reader(records_file.open("r", encoding="utf-8"), delimiter="|"))
    if not rows:
        return 0
    header, body = rows[0], rows[1:]
    kept = [row for row in body if not (len(row) >= 6 and row[5] in paths)]
    removed = len(body) - len(kept)
    if removed:
        with records_file.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="|")
            writer.writerow(header)
            writer.writerows(kept)
    return removed


def delete_video(video_id: str, delete_telegram: bool = True) -> dict:
    """Permanently remove one ingested video: its Telegram channel audio + all metadata.

    - Deletes the channel messages holding this video's segments/raw file. This is
      only possible for videos ingested AFTER message-id tracking was added; older
      videos never stored their Telegram message ids, so their channel audio cannot
      be targeted (reported via `note`).
    - Removes the video's rows from records.csv and deletes its provenance file.
    - Does NOT touch already-exported Parquet datasets or trained model weights.
    """
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    segments = provenance.get("segments", [])

    message_ids: list[int] = [int(s["storage_message_id"]) for s in segments if s.get("storage_message_id")]
    if provenance.get("raw_storage_message_id"):
        message_ids.append(int(provenance["raw_storage_message_id"]))

    deleted = failed = 0
    if delete_telegram:
        for mid in message_ids:
            if tg_storage_service.delete_message(mid):
                deleted += 1
            else:
                failed += 1

    seg_paths = {s.get("path") for s in segments if s.get("path")}
    records_removed = _remove_records_paths(seg_paths)

    local_removed = 0
    for seg in segments:
        seg_path = Path(seg.get("path") or "")
        if seg_path.exists():
            try:
                seg_path.unlink()
                local_removed += 1
            except OSError:
                pass
    raw_path = Path(provenance.get("raw_path") or "")
    if raw_path.exists():
        try:
            raw_path.unlink()
            local_removed += 1
        except OSError:
            pass

    prov_path.unlink()
    remaining = len(list(_load_ingest_tool().METADATA_DIR.glob("provenance_*.json")))

    note = None
    if delete_telegram and segments and not message_ids:
        note = (
            "Channel audio could NOT be removed: this video was ingested before "
            "message-id tracking, so its Telegram message ids were never stored."
        )
    logger.info(
        "Deleted video [%s]: %s channel msg(s) removed, %s records row(s), %s local file(s)",
        video_id,
        deleted,
        records_removed,
        local_removed,
    )
    return {
        "status": "ok",
        "video_id": video_id,
        "segments": len(segments),
        "channel_messages_targeted": len(message_ids),
        "channel_messages_deleted": deleted,
        "channel_messages_failed": failed,
        "records_csv_rows_removed": records_removed,
        "local_files_removed": local_removed,
        "videos_remaining": remaining,
        "note": note,
    }


def remove_flagged_segments(video_id: str, delete_telegram: bool = True) -> dict:
    """Remove ONLY a video's QC-flagged segments (audio + metadata), keep the good ones.

    Drops every `flagged_qc` segment from the provenance, deletes its Telegram channel
    message (only possible when `storage_message_id` was recorded) + local file, and
    removes its records.csv rows. The video itself and its verified segments are kept.
    """
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    segments = provenance.get("segments", [])

    flagged = [s for s in segments if s.get("transcript_status") == "flagged_qc"]
    kept = [s for s in segments if s.get("transcript_status") != "flagged_qc"]
    if not flagged:
        return {
            "status": "ok",
            "video_id": video_id,
            "removed_segments": 0,
            "kept_segments": len(kept),
            "channel_messages_deleted": 0,
            "local_files_removed": 0,
            "records_csv_rows_removed": 0,
            "note": "no flagged segments",
        }

    message_ids: list[int] = [int(s["storage_message_id"]) for s in flagged if s.get("storage_message_id")]
    deleted = failed = 0
    if delete_telegram:
        for mid in message_ids:
            if tg_storage_service.delete_message(mid):
                deleted += 1
            else:
                failed += 1

    seg_paths = {s.get("path") for s in flagged if s.get("path")}
    records_removed = _remove_records_paths(seg_paths)

    local_removed = 0
    for seg in flagged:
        seg_path = Path(seg.get("path") or "")
        if seg_path.exists():
            try:
                seg_path.unlink()
                local_removed += 1
            except OSError:
                pass

    provenance["segments"] = kept
    provenance["segments_kept"] = len(kept)
    provenance["flagged_removed_at"] = _now_iso()
    provenance["flagged_removed_count"] = provenance.get("flagged_removed_count", 0) + len(flagged)
    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")

    note = None
    if delete_telegram and not message_ids:
        note = (
            "Telegram kanalındakı səs silinə bilmədi: bu video mesaj-id izləmədən əvvəl "
            "ingest edilib, ona görə mesaj id-ləri saxlanmayıb. Dataset-dən silindi."
        )
    logger.info(
        "Removed flagged segments [%s]: %s segment(s), %s channel msg(s), %s records row(s), %s local file(s)",
        video_id,
        len(flagged),
        deleted,
        records_removed,
        local_removed,
    )
    return {
        "status": "ok",
        "video_id": video_id,
        "removed_segments": len(flagged),
        "kept_segments": len(kept),
        "channel_messages_targeted": len(message_ids),
        "channel_messages_deleted": deleted,
        "channel_messages_failed": failed,
        "records_csv_rows_removed": records_removed,
        "local_files_removed": local_removed,
        "note": note,
    }


def transcribe_video(video_id: str, limit: int | None = None, force: bool = False) -> dict:
    """Gemini-transcribe all kept segments of an ingested video (sovereignty §8).

    Returns a summary dict — never raises for missing key/quota problems.
    """
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {prov_path.name}"}
    if not gemini_service.is_configured():
        return {
            "status": "not_configured",
            "error": "GEMINI_API_KEY not set in .env — get one at aistudio.google.com",
        }

    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    targets = [
        seg
        for seg in provenance.get("segments", [])
        if seg.get("passed_gate") and (force or not seg.get("transcript"))
    ]
    if limit:
        targets = targets[:limit]

    if not targets:
        # backfill path: nothing to transcribe, but gender may still be unlabeled
        _try_auto_gender(video_id)
        return {
            "status": "ok",
            "video_id": video_id,
            "total": 0,
            "transcribed": 0,
            "failed": 0,
            "message": "all segments already transcribed (or none kept)",
        }

    transcribed = failed = 0
    text_by_path: dict[str, str] = {}
    for index, seg in enumerate(targets, 1):
        seg_path = Path(seg.get("path") or "")
        if seg_path.exists():
            result = gemini_service.transcribe_file(seg_path)
        elif seg.get("storage_file_id") and tg_storage_service.is_configured():
            try:
                audio_bytes = tg_storage_service.download_bytes(seg["storage_file_id"])
                result = gemini_service.transcribe_bytes(audio_bytes or b"", "audio/wav")
            except Exception as exc:
                result = {"ok": False, "error": f"telegram download failed: {exc}"}
        else:
            result = {"ok": False, "error": f"file not found: {seg_path}"}
        if result.get("ok"):
            seg["transcript"] = result["text"]
            seg["transcript_status"] = "unverified_gemini"  # human verify gate
            seg["transcripted_at"] = _now_iso()
            transcribed += 1
            text_by_path[seg["path"]] = result["text"]
            logger.info("Gemini [%s %s/%s]: %s", video_id, index, len(targets), result["text"][:80])
        else:
            seg["transcript_status"] = f"failed: {result.get('error', 'unknown')[:200]}"
            failed += 1
            logger.warning("Gemini failed [%s %s]: %s", video_id, seg["path"], result.get("error"))
            if result.get("error", "").startswith(("GEMINI_API_KEY", "model '", "Gemini auth")):
                # Config problem — no point continuing through the whole video
                break

        # Re-read provenance before writing so concurrent bulk-approve / gender edits
        # made while Gemini is running are NEVER overwritten by stale in-memory state.
        fresh_prov = json.loads(prov_path.read_text(encoding="utf-8"))
        fresh_seg = next((s for s in fresh_prov.get("segments", []) if s.get("path") == seg.get("path")), None)
        if fresh_seg is not None:
            for k in ("transcript", "transcript_status", "transcripted_at"):
                if k in seg:
                    fresh_seg[k] = seg[k]
        prov_path.write_text(json.dumps(fresh_prov, ensure_ascii=False, indent=2), encoding="utf-8")
        _update_records_csv(text_by_path)

    _update_records_csv(text_by_path)

    # auto-label speaker gender for this video (best-effort, quota-paced)
    _try_auto_gender(video_id)

    if os.getenv("TELEGRAM_PRUNE_LOCAL", "0").strip() == "1":
        prune_uploaded_local_files(video_id)

    return {
        "status": "ok" if transcribed else ("failed" if failed else "ok"),
        "video_id": video_id,
        "title": provenance.get("title"),
        "total": len(targets),
        "transcribed": transcribed,
        "failed": failed,
        "note": "transcripts are unverified candidates — human check required (sovereignty §8)",
    }


def pending_transcripts(limit: int = 300) -> dict:
    """Segments still marked unverified_gemini — the human-verify queue (§8)."""
    tool = _load_ingest_tool()
    items: list[dict] = []
    prov_files = sorted(
        tool.METADATA_DIR.glob("provenance_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for prov_path in prov_files:
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for seg in provenance.get("segments", []):
            # unverified_gemini / unverified_whisper = awaiting first human look
            # (tools/import_transcripts.py); flagged_qc = Whisper QC disagreed with
            # the stored text (tool: tools/apply_qc_results.py).
            if seg.get("transcript_status") in ("unverified_gemini", "unverified_whisper", "flagged_qc") and seg.get("transcript"):
                items.append(
                    {
                        "video_id": provenance.get("video_id"),
                        "title": provenance.get("title"),
                        "path": seg.get("path"),
                        "transcript": seg.get("transcript"),
                        "transcript_status": seg.get("transcript_status"),
                        "duration_s": seg.get("duration_s"),
                        "storage_file_id": seg.get("storage_file_id"),
                        "speaker_gender": provenance.get("speaker_gender"),
                        "speaker_gender_source": provenance.get("speaker_gender_source"),
                    }
                )
                if len(items) >= limit:
                    return {"status": "ok", "total": len(items), "items": items}
    return {"status": "ok", "total": len(items), "items": items}


def corpus_stats() -> dict:
    """Read-only YouTube corpus counters for Dataset Summary (display only).

    Buckets per segment by transcript_status: verified (human + machine) /
    unverified (Gemini or imported Whisper candidate) / flagged / rejected /
    no_text (never transcribed or Gemini failed — re-transcribable). Gender
    buckets use the video-level speaker_gender label (auto or human).
    """
    tool = _load_ingest_tool()
    stats = {
        "videos": 0,
        "segments": 0,
        "verified": 0,
        "verified_human": 0,
        "verified_machine": 0,
        "verified_seconds": 0.0,
        "verified_male": 0,
        "verified_female": 0,
        "verified_unknown": 0,
        "verified_unlabeled": 0,
        "unverified": 0,
        "flagged": 0,
        "rejected": 0,
        "no_text": 0,
        "unlabeled_videos": 0,
    }
    for prov_path in tool.METADATA_DIR.glob("provenance_*.json"):
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        segments = provenance.get("segments", [])
        if not segments:
            continue
        stats["videos"] += 1
        gender = (provenance.get("speaker_gender") or "").strip().lower()
        if gender not in ("male", "female", "unknown"):
            stats["unlabeled_videos"] += 1
        for seg in segments:
            stats["segments"] += 1
            status = seg.get("transcript_status") or ""
            if status in ("verified_human", "verified_machine"):
                stats["verified"] += 1
                stats["verified_seconds"] += seg.get("duration_s") or 0
                if status == "verified_machine":
                    stats["verified_machine"] += 1
                else:
                    stats["verified_human"] += 1
                if gender == "male":
                    stats["verified_male"] += 1
                elif gender == "female":
                    stats["verified_female"] += 1
                elif gender == "unknown":
                    stats["verified_unknown"] += 1
                else:
                    stats["verified_unlabeled"] += 1
            elif status in ("unverified_gemini", "unverified_whisper"):
                stats["unverified"] += 1
            elif status == "flagged_qc":
                stats["flagged"] += 1
            elif status == "rejected_human":
                stats["rejected"] += 1
            else:
                # never transcribed (None) or failed:* → no usable text yet
                stats["no_text"] += 1
    stats["verified_seconds"] = round(stats["verified_seconds"], 1)
    return stats


def _write_prov(prov_path: Path, provenance: dict) -> None:
    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")


def random_clip(video_id: str) -> dict:
    """Pick a random kept segment of a video whose file exists on disk.

    Powers the bot's «▶️ Səs Göndər» / «STT Yoxla» buttons: returns the local
    path plus the Telegram storage_file_id (bot sends from TG when possible).
    """
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    try:
        provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "failed", "error": f"provenance unreadable: {exc}"}
    segments = [
        s
        for s in provenance.get("segments", [])
        if s.get("passed_gate", True) and s.get("path") and Path(s["path"]).exists()
    ]
    if not segments:
        return {
            "status": "failed",
            "error": "segment faylları diskdə yoxdur (bəlkə silinib) — yenidən yükləyin",
        }
    seg = random.choice(segments)
    return {
        "status": "ok",
        "video_id": video_id,
        "title": provenance.get("title"),
        "path": seg["path"],
        "storage_file_id": seg.get("storage_file_id"),
        "duration_s": seg.get("duration_s"),
    }


def unlabeled_videos() -> list[dict]:
    """Videos with kept segments but no speaker_gender decision yet."""
    tool = _load_ingest_tool()
    out = []
    for prov_path in sorted(
        tool.METADATA_DIR.glob("provenance_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        segments = provenance.get("segments", [])
        if not segments:
            continue
        gender = (provenance.get("speaker_gender") or "").strip().lower()
        if gender in ("male", "female", "unknown"):
            continue
        out.append(
            {
                "video_id": provenance.get("video_id"),
                "title": provenance.get("title"),
                "segments": len(segments),
                "tried": provenance.get("speaker_gender_tried"),
            }
        )
    return out


def set_video_gender(video_id: str, gender: str) -> dict:
    """Manual (human) gender decision for one video. gender ∈ male|female|unknown."""
    gender = (gender or "").strip().lower()
    if gender not in ("male", "female", "unknown"):
        return {"status": "failed", "error": f"unknown gender value: {gender}"}
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    provenance["speaker_gender"] = gender
    provenance["speaker_gender_source"] = "human"
    provenance["speaker_gender_at"] = _now_iso()
    provenance.pop("speaker_gender_tried", None)
    _write_prov(prov_path, provenance)
    seg_paths = {s.get("path") for s in provenance.get("segments", []) if s.get("path")}
    _load_ingest_tool().update_records_gender(seg_paths, gender)
    logger.info("Video gender (human) [%s]: %s", video_id, gender)
    return {"status": "ok", "video_id": video_id, "speaker_gender": gender, "source": "human"}


def list_all_videos() -> list[dict]:
    """Return every ingested video with gender, purpose, and segment/verification counts."""
    tool = _load_ingest_tool()
    out: list[dict] = []
    for prov_path in sorted(
        tool.METADATA_DIR.glob("provenance_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):
        try:
            prov = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        segs = [s for s in (prov.get("segments") or []) if s.get("passed_gate")]
        if not segs:
            continue
        kept = len(segs)
        transcribed = sum(1 for s in segs if (s.get("transcript") or "").strip())
        verified = sum(1 for s in segs if s.get("transcript_status") == "verified_human")
        flagged = sum(1 for s in segs if s.get("transcript_status") == "flagged_qc")
        seconds = round(sum(float(s.get("duration_s") or 0.0) for s in segs), 1)
        out.append(
            {
                "video_id": prov.get("video_id") or prov_path.stem.replace("provenance_", ""),
                "title": prov.get("title") or "-",
                "speaker_gender": (prov.get("speaker_gender") or "unknown").strip().lower(),
                "speaker_gender_source": prov.get("speaker_gender_source") or "unset",
                "purpose": prov.get("purpose") or "stt_only",
                "kept": kept,
                "transcribed": transcribed,
                "verified_human": verified,
                "flagged": flagged,
                "seconds": seconds,
            }
        )
    return out


def qc_sample(n: int = 20, seed: int | None = None) -> dict:
    """Return N random `verified_machine` segments (audio file_id + stored text).

    Used by the admin bot's QC spot-check: the admin listens to each clip and
    compares it against the stored text to estimate how trustworthy Whisper's
    `agree` verdict really is (all current verified clips are machine-only).
    """
    import random

    tool = _load_ingest_tool()
    pool: list[dict] = []
    for prov_path in sorted(tool.METADATA_DIR.glob("provenance_*.json")):
        try:
            prov = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        video_id = prov.get("video_id") or prov_path.stem.replace("provenance_", "")
        gender = (prov.get("speaker_gender") or "unknown").strip().lower()
        for seg in prov.get("segments") or []:
            if seg.get("transcript_status") != "verified_machine":
                continue
            text = (seg.get("transcript") or "").strip()
            file_id = seg.get("storage_file_id")
            if not text or not file_id:
                continue
            stem = Path(seg.get("path") or "").stem
            pool.append(
                {
                    "video_id": video_id,
                    "sample_id": f"yt:{video_id}:{stem}",
                    "text": text,
                    "storage_file_id": file_id,
                    "duration_s": seg.get("duration_s"),
                    "gender": gender,
                }
            )
    rng = random.Random(seed)
    rng.shuffle(pool)
    picked = pool[: max(1, int(n))] if pool else []
    return {"status": "ok", "pool_size": len(pool), "returned": len(picked), "samples": picked}


def set_video_purpose(video_id: str, purpose: str) -> dict:
    """Set training purpose for one video: purpose ∈ stt_only | tts_and_stt."""
    purpose = (purpose or "").strip().lower()
    if purpose not in ("stt_only", "tts_and_stt"):
        return {"status": "failed", "error": f"unknown purpose value: {purpose}"}
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    provenance["purpose"] = purpose
    provenance["purpose_updated_at"] = _now_iso()
    _write_prov(prov_path, provenance)
    logger.info("Video purpose [%s]: %s", video_id, purpose)
    return {"status": "ok", "video_id": video_id, "purpose": purpose}


def auto_label_gender(video_id: str | None = None) -> dict:
    """Gemini auto-labels speaker gender per video (2-sample consensus).

    Eligible: kept segments exist, no speaker_gender decision yet, and the
    last attempt wasn't 'inconclusive' (Gemini couldn't tell → human decides,
    no quota burn). Quota/auth errors mark 'error' → retried next visit.
    Votes: first + last kept segment; disagreement → inconclusive.
    """
    tool = _load_ingest_tool()
    if video_id:
        paths = [_provenance_path(video_id)]
    else:
        paths = sorted(
            tool.METADATA_DIR.glob("provenance_*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    labeled = attempted = 0
    details = []
    for prov_path in paths:
        if not prov_path.exists():
            continue
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        segments = [s for s in provenance.get("segments", []) if s.get("passed_gate") and s.get("path")]
        if not segments:
            continue
        gender = (provenance.get("speaker_gender") or "").strip().lower()
        if gender in ("male", "female", "unknown"):
            continue
        if provenance.get("speaker_gender_tried") == "inconclusive":
            continue
        vid = provenance.get("video_id")
        samples = [segments[0]]
        if len(segments) > 1:
            samples.append(segments[-1])
        votes = []
        last_error = None
        for sample in samples:
            sample_path = Path(sample["path"])
            if sample_path.exists():
                result = gemini_service.classify_gender_file(sample_path)
            elif sample.get("storage_file_id") and tg_storage_service.is_configured():
                try:
                    audio_bytes = tg_storage_service.download_bytes(sample["storage_file_id"])
                    result = gemini_service.classify_gender_bytes(audio_bytes or b"", "audio/wav")
                except Exception as exc:
                    result = {"ok": False, "error": f"telegram download failed: {exc}"}
            else:
                result = {"ok": False, "error": f"file not found: {sample_path}"}
            if result.get("ok"):
                votes.append(result.get("gender"))
            else:
                last_error = result.get("error")
        attempted += 1
        if not votes or len(votes) < len(samples):
            # partial/full quota/auth/network error → do not accept a 1-vote guess
            provenance["speaker_gender_tried"] = "error"
            _write_prov(prov_path, provenance)
            details.append({"video_id": vid, "gender": None, "detail": last_error or f"incomplete votes {votes}"})
            err = last_error or ""
            if "429" in err or "retries exhausted" in err or "auth" in err:
                # persistent/global failure — no point grinding the remaining videos
                break
            continue
        if len(votes) == 2 and votes[0] != votes[1]:
            provenance["speaker_gender_tried"] = "inconclusive"
            _write_prov(prov_path, provenance)
            details.append({"video_id": vid, "gender": None, "detail": f"inconclusive votes {votes}"})
            logger.info("Auto gender [%s]: votes %s disagree → human decides", vid, votes)
            continue
        decided = votes[0]
        if decided == "unknown":
            provenance["speaker_gender_tried"] = "inconclusive"
            _write_prov(prov_path, provenance)
            details.append({"video_id": vid, "gender": None, "detail": "gemini said unknown"})
            continue
        provenance["speaker_gender"] = decided
        provenance["speaker_gender_source"] = "gemini_auto"
        provenance["speaker_gender_at"] = _now_iso()
        provenance.pop("speaker_gender_tried", None)
        _write_prov(prov_path, provenance)
        seg_paths = {s.get("path") for s in provenance.get("segments", []) if s.get("path")}
        tool.update_records_gender(seg_paths, decided)
        labeled += 1
        details.append({"video_id": vid, "gender": decided, "detail": "ok"})
        logger.info("Auto gender [%s]: %s (votes=%s)", vid, decided, votes)
    return {"status": "ok", "attempted": attempted, "labeled": labeled, "details": details}


def _try_auto_gender(video_id: str) -> None:
    """Best-effort: label this video's speaker gender right after transcription."""
    try:
        auto_label_gender(video_id)
    except Exception as exc:
        logger.warning("Auto gender labeling failed [%s]: %s", video_id, exc)


def verify_transcript(video_id: str, path: str, action: str) -> dict:
    """Human verify gate for one Gemini transcript (sovereignty §8).

    approve → transcript_status=verified_human (text kept, training-eligible)
    reject  → transcript_status=rejected_human, text erased everywhere
              (provenance + records.csv) so it can be re-transcribed later.
    """
    if action not in ("approve", "reject"):
        return {"status": "failed", "error": f"unknown action: {action}"}
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    seg = next((s for s in provenance.get("segments", []) if s.get("path") == path), None)
    if seg is None:
        return {"status": "failed", "error": f"segment not found in {prov_path.name}: {path}"}
    if action == "approve":
        seg["transcript_status"] = "verified_human"
        seg["verified_at"] = _now_iso()
        if seg.get("transcript"):
            _update_records_csv({path: seg["transcript"]})
    else:
        seg["transcript_status"] = "rejected_human"
        seg["rejected_at"] = _now_iso()
        seg.pop("transcript", None)
        _load_ingest_tool()._clear_records_text({path})
    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Transcript %s [%s]: %s", action, video_id, path)
    return {
        "status": "ok",
        "action": action,
        "video_id": video_id,
        "path": path,
        "transcript_status": seg["transcript_status"],
    }


def verify_video_bulk(video_id: str) -> dict:
    """Approve all transcribed segments of a video in one shot (after human spot-check)."""
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    updates = {}
    approved_count = 0
    now = _now_iso()
    for seg in provenance.get("segments", []):
        text = (seg.get("transcript") or "").strip()
        status = seg.get("transcript_status")
        if seg.get("passed_gate") and text and status not in ("verified_human", "rejected_human"):
            seg["transcript_status"] = "verified_human"
            seg["verified_at"] = now
            updates[seg["path"]] = text
            approved_count += 1
    if updates:
        _update_records_csv(updates)
        prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": "ok", "video_id": video_id, "approved_count": approved_count}

def edit_transcript(video_id: str, path: str, new_text: str) -> dict:
    """Save human-edited transcript text and mark the segment verified_human."""
    cleaned = " ".join((new_text or "").strip().split())
    if not cleaned:
        return {"status": "failed", "error": "transcript text cannot be empty"}
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return {"status": "failed", "error": f"provenance not found: {video_id}"}
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    seg = next((s for s in provenance.get("segments", []) if s.get("path") == path), None)
    if seg is None:
        return {"status": "failed", "error": f"segment not found in {prov_path.name}: {path}"}
    seg["transcript"] = cleaned
    seg["transcript_status"] = "verified_human"
    seg["verified_at"] = _now_iso()
    seg["transcript_edited_by_human"] = True
    _write_prov(prov_path, provenance)
    _update_records_csv({path: cleaned}, overwrite=True)
    logger.info("Transcript edited+verified [%s]: %s", video_id, path)
    return {
        "status": "ok",
        "action": "edit",
        "video_id": video_id,
        "path": path,
        "transcript_status": seg["transcript_status"],
    }


def prune_uploaded_local_files(video_id: str) -> int:
    """Remove local YouTube segment WAVs and raw files already backed up in Telegram."""
    prov_path = _provenance_path(video_id)
    if not prov_path.exists():
        return 0
    provenance = json.loads(prov_path.read_text(encoding="utf-8"))
    removed = 0
    for seg in provenance.get("segments", []):
        seg_path = Path(seg.get("path") or "")
        if seg_path.exists() and (seg.get("storage_file_id") or not seg.get("passed_gate", True)):
            try:
                seg_path.unlink()
                removed += 1
            except OSError:
                pass
    raw_path = Path(provenance.get("raw_path") or "")
    if raw_path.exists() and provenance.get("raw_storage_file_id"):
        try:
            raw_path.unlink()
            removed += 1
        except OSError:
            pass
    for parent in {raw_path.parent, *(Path(s.get("path") or "").parent for s in provenance.get("segments", []))}:
        if parent.exists() and parent.is_dir() and not any(parent.iterdir()):
            try:
                parent.rmdir()
            except OSError:
                pass
    return removed


def _stable_yt_submission_id(video_id: str, path: str, used_ids: set[int]) -> int:
    """Return a unique negative integer ID so integer-expecting pipeline stages never collide."""
    candidate = -((zlib.crc32(f"{video_id}:{path}".encode("utf-8")) & 0x7FFFFFFF) or 1)
    while candidate in used_ids:
        candidate -= 1
    used_ids.add(candidate)
    return candidate


def get_verified_training_samples() -> list[dict]:
    """Return all verified YouTube segments formatted for training manifests.

    Includes both human-verified (`verified_human`) and Whisper-QC-confirmed
    (`verified_machine`) transcripts — the text is unchanged in either case.
    """
    tool = _load_ingest_tool()
    samples: list[dict] = []
    used_ids: set[int] = set()
    for prov_path in sorted(tool.METADATA_DIR.glob("provenance_*.json")):
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        video_id = provenance.get("video_id") or prov_path.stem.replace("provenance_", "")
        gender = (provenance.get("speaker_gender") or "unknown").strip().lower()
        if gender not in {"male", "female", "unknown"}:
            gender = "unknown"
        default_purpose = provenance.get("purpose") or "stt_only"
        raw_path = provenance.get("raw_path")
        audio_url = provenance.get("source_url") or provenance.get("source_label")
        for seg in provenance.get("segments", []):
            if not seg.get("passed_gate"):
                continue
            if seg.get("transcript_status") not in ("verified_human", "verified_machine"):
                continue
            text = (seg.get("transcript") or "").strip()
            path = seg.get("path")
            if not text or not path:
                continue
            sub_id = _stable_yt_submission_id(video_id, path, used_ids)
            storage_file_id = seg.get("storage_file_id")
            samples.append(
                {
                    "submission_id": sub_id,
                    "sample_id": f"yt:{video_id}:{Path(path).stem}",
                    "speaker_id": f"yt_{video_id}",
                    "telegram_user_id": None,
                    "gender": gender,
                    "username": None,
                    "first_name": provenance.get("channel") or video_id,
                    "prompt_text": text,
                    "raw_path": raw_path,
                    "processed_path": path,
                    "audio_url": audio_url,
                    "storage_backend": "telegram" if storage_file_id else "local",
                    "storage_root": str(tool.DATASET_ROOT),
                    "storage_file_id": storage_file_id,
                    "source_type": "youtube",
                    "purpose": seg.get("purpose") or default_purpose,
                    "video_id": video_id,
                    "created_at": seg.get("verified_at") or seg.get("transcripted_at") or provenance.get("ingested_at"),
                }
            )
    return samples


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
