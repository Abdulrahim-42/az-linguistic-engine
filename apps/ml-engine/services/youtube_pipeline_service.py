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
import sys
import time
from pathlib import Path

import requests

from services import gemini_service

logger = logging.getLogger(__name__)

# TEMPORARY audio storage: private Telegram channel (AGENTS §6/§7 — metadata in
# Postgres, audio on filesystem/Telegram until the server arrives).
TG_API = "https://api.telegram.org"


def _tg_credentials() -> tuple[str, str]:
    token = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or ""
    chat_id = os.getenv("TELEGRAM_STORAGE_CHAT_ID") or ""
    return token, chat_id


def _upload_to_storage(seg_path: Path, caption: str) -> str | None:
    """Upload one segment to the storage channel. Returns file_id or None."""
    token, chat_id = _tg_credentials()
    if not token or not chat_id:
        return None
    with seg_path.open("rb") as handle:
        response = requests.post(
            f"{TG_API}/bot{token}/sendDocument",
            data={"chat_id": chat_id, "caption": caption[:1024]},
            files={"document": (seg_path.name, handle, "audio/wav")},
            timeout=120,
        )
    if response.status_code == 429:
        retry_after = response.headers.get("retry-after", "3")
        time.sleep(float(retry_after) if retry_after.isdigit() else 3)
        with seg_path.open("rb") as handle:
            response = requests.post(
                f"{TG_API}/bot{token}/sendDocument",
                data={"chat_id": chat_id, "caption": caption[:1024]},
                files={"document": (seg_path.name, handle, "audio/wav")},
                timeout=120,
            )
    response.raise_for_status()
    payload = response.json()
    media = (
        payload["result"].get("document")
        or payload["result"].get("video")
        or payload["result"].get("audio")
        or payload["result"].get("voice")
    )
    if not media:
        raise RuntimeError(f"upload returned no media: {str(payload)[:200]}")
    return media["file_id"]


def _load_ingest_tool():
    tools_dir = Path(__file__).resolve().parents[1] / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    import youtube_ingest  # noqa: PLC0411 — tool lives outside the package

    return youtube_ingest


def _provenance_path(video_id: str) -> Path:
    tool = _load_ingest_tool()
    return tool.METADATA_DIR / f"provenance_{video_id}.json"


def ingest_url(url: str, max_segments: int = 50, speaker_id: str = "youtube") -> dict:
    """Download + split a YouTube URL and push every kept segment to the
    Telegram storage channel IMMEDIATELY (per segment, during the split loop).

    Returns result dict; raises on failure. Gemini is NOT involved here — the
    data lands in storage whether transcription ever runs or not.
    Re-ingest safety lives in the tool: it carries over storage_file_id/transcripts
    ONLY when the segment bytes (sha256) are identical.
    """
    tool = _load_ingest_tool()

    uploaded = failed_uploads = skipped = 0
    token, chat_id = _tg_credentials()
    storage_enabled = bool(token and chat_id)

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
        file_id = _upload_to_storage(Path(seg_path), caption)
        if file_id:
            entry["storage_file_id"] = file_id
            entry["storage_status"] = "uploaded"
            entry["uploaded_at"] = _now_iso()
            uploaded += 1
            logger.info("Storage upload [%s]: %s -> %s", speaker_id, seg_path.name, file_id[:24])
        else:
            entry["storage_status"] = "upload_failed"
            failed_uploads += 1

    result = tool.ingest(url, speaker_id, None, max_segments, on_segment=on_segment)
    provenance = json.loads(Path(result["provenance"]).read_text(encoding="utf-8"))
    kept = [seg for seg in provenance["segments"] if seg.get("passed_gate")]
    return {
        "status": "ok",
        "url": url,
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
        "note": None
        if storage_enabled
        else "storage disabled — set BOT_TOKEN + TELEGRAM_STORAGE_CHAT_ID in .env",
    }


def _update_records_csv(text_by_path: dict[str, str]) -> int:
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
        if len(row) >= 6 and row[5] in text_by_path and not row[3].strip():
            row[3] = text_by_path[row[5]]
            changed += 1
    if changed:
        with records_file.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, delimiter="|").writerows(rows)
    return changed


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
        result = gemini_service.transcribe_file(seg["path"])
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

        # Persist after EVERY segment: an interruption/quota wall must not lose progress
        prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
        _update_records_csv(text_by_path)

    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    _update_records_csv(text_by_path)

    # auto-label speaker gender for this video (best-effort, quota-paced)
    _try_auto_gender(video_id)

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
            if seg.get("transcript_status") == "unverified_gemini" and seg.get("transcript"):
                items.append(
                    {
                        "video_id": provenance.get("video_id"),
                        "title": provenance.get("title"),
                        "path": seg.get("path"),
                        "transcript": seg.get("transcript"),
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

    Buckets per segment by transcript_status: verified / unverified /
    rejected / no_text (never transcribed or Gemini failed — re-transcribable).
    Gender buckets use the video-level speaker_gender label (auto or human).
    """
    tool = _load_ingest_tool()
    stats = {
        "videos": 0,
        "segments": 0,
        "verified": 0,
        "verified_seconds": 0.0,
        "verified_male": 0,
        "verified_female": 0,
        "verified_unknown": 0,
        "verified_unlabeled": 0,
        "unverified": 0,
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
            if status == "verified_human":
                stats["verified"] += 1
                stats["verified_seconds"] += seg.get("duration_s") or 0
                if gender == "male":
                    stats["verified_male"] += 1
                elif gender == "female":
                    stats["verified_female"] += 1
                elif gender == "unknown":
                    stats["verified_unknown"] += 1
                else:
                    stats["verified_unlabeled"] += 1
            elif status == "unverified_gemini":
                stats["unverified"] += 1
            elif status == "rejected_human":
                stats["rejected"] += 1
            else:
                # never transcribed (None) or failed:* → no usable text yet
                stats["no_text"] += 1
    stats["verified_seconds"] = round(stats["verified_seconds"], 1)
    return stats


def _write_prov(prov_path: Path, provenance: dict) -> None:
    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")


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
    logger.info("Video gender (human) [%s]: %s", video_id, gender)
    return {"status": "ok", "video_id": video_id, "speaker_gender": gender, "source": "human"}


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
            result = gemini_service.classify_gender_file(sample["path"])
            if result.get("ok"):
                votes.append(result.get("gender"))
            else:
                last_error = result.get("error")
        attempted += 1
        if not votes:
            # quota/auth/network → retryable next visit
            provenance["speaker_gender_tried"] = "error"
            _write_prov(prov_path, provenance)
            details.append({"video_id": vid, "gender": None, "detail": last_error or "no votes"})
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


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
