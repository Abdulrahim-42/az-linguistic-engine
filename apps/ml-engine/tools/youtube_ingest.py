"""YouTube ingest — second door into the collection pipeline.

Role: report §7 ingestion gateway (pilot version).
Source -> download -> clean (22050 mono) -> silence split -> records.csv + provenance.

Usage:
  python tools/youtube_ingest.py "https://www.youtube.com/watch?v=..."
  python tools/youtube_ingest.py --local-file /path/audio.mp3 --speaker-id archive

Sovereignty: provenance (url, channel, sha256, date) recorded for every file.
Final TTS voice may NOT use non-consented persons (report §10); YouTube data
is for pipeline training / STT until licensed or consented voices exist.
"""

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

# repo root: apps/ml-engine/tools/x.py -> parents[3] = repo
REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_ROOT = Path(
    os.environ.get("DATA_STORAGE_PATH", str(REPO_ROOT / "data" / "telegram-collector-dataset"))
)
RAW_ROOT = DATASET_ROOT / "raw"
PROCESSED_ROOT = DATASET_ROOT / "processed"
METADATA_DIR = DATASET_ROOT / "metadata"
RECORDS_FILE = METADATA_DIR / "records.csv"

# Same contract as processing_service (bot storage uses 22050 too)
TARGET_RATE = 22050
MIN_DURATION = 1.5
MAX_DURATION = 20.0
MIN_RMS = 0.003
MAX_PEAK = 0.999
SPLIT_SILENCE_MS = 500
SILENCE_THRESH_DB = -35


def ensure_dirs():
    for d in (RAW_ROOT, PROCESSED_ROOT, METADATA_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if not RECORDS_FILE.exists():
        with open(RECORDS_FILE, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter="|").writerow(
                ["id", "speaker_id", "gender", "text", "raw_path", "processed_path", "audio_url", "date"]
            )


def next_record_id():
    if not RECORDS_FILE.exists():
        return 1
    with open(RECORDS_FILE, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter="|"))
    ids = []
    for row in rows[1:]:
        if row and row[0].isdigit():
            ids.append(int(row[0]))
    return max(ids) + 1 if ids else 1


def download_youtube(url: str, workdir: Path) -> tuple[Path, dict]:
    """Download best audio via yt-dlp Python API. Returns (file, info)."""
    import yt_dlp

    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "writeinfojson": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    candidates = sorted(workdir.glob("source.*"))
    if not candidates:
        raise RuntimeError("yt-dlp downloaded nothing")
    audio_path = candidates[0]
    meta = {
        "video_id": info.get("id", "unknown"),
        "title": info.get("title", "unknown"),
        "channel": info.get("uploader") or info.get("channel") or "unknown",
        "duration_seconds": info.get("duration"),
    }
    return audio_path, meta


def load_and_clean(path: Path):
    from pydub import AudioSegment

    audio = AudioSegment.from_file(str(path))
    return audio.set_frame_rate(TARGET_RATE).set_channels(1)


def split_segments(audio):
    from pydub.silence import split_on_silence

    chunks = split_on_silence(
        audio,
        min_silence_len=SPLIT_SILENCE_MS,
        silence_thresh=SILENCE_THRESH_DB,
        keep_silence=150,
    )
    if not chunks and len(audio) >= int(MIN_DURATION * 1000):
        # ZERO pauses in the whole file (loud music / talk without breaks) —
        # split_on_silence returns nothing; treat the whole file as one chunk
        # so the recursive slicing below still saves the speech.
        chunks = [audio]
    segments = []
    max_ms = int(MAX_DURATION * 1000)
    for chunk in chunks:
        dur = len(chunk) / 1000.0
        if dur < MIN_DURATION:
            continue
        # Slice ANY overlong chunk into <= MAX_DURATION pieces instead of
        # dropping it: pause-free speech (music-backed video, fast talkers)
        # must reach the corpus, not the void. A 13-min video used to lose 93%.
        while len(chunk) > max_ms:
            segments.append(chunk[:max_ms])
            chunk = chunk[max_ms:]
        if len(chunk) / 1000.0 >= MIN_DURATION:
            segments.append(chunk)
        # tail shorter than MIN_DURATION (<1.5s) is a fragment — dropped
    return segments


def quick_quality_ok(segment) -> tuple[bool, dict]:
    """Cheap gate matching processing_service constants. Full gate = DB job later."""
    samples = segment.get_array_of_samples()
    if not samples:
        return False, {"reason": "empty"}
    # Normalize by actual sample width: YouTube webm/opus decodes as 32-bit,
    # assuming 16-bit (32768) marks everything as "clipped".
    max_amp = float(1 << (8 * segment.sample_width - 1))
    peak = max(abs(s) for s in samples) / max_amp
    mean_sq = sum((s / max_amp) ** 2 for s in samples) / len(samples)
    rms = mean_sq ** 0.5
    metrics = {"rms": round(rms, 6), "peak": round(peak, 6)}
    if rms < MIN_RMS:
        metrics["reason"] = "too quiet"
        return False, metrics
    if peak >= MAX_PEAK:
        metrics["reason"] = "clipped"
        return False, metrics
    return True, metrics


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def append_records(rows: list[dict]):
    record_id = next_record_id()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(RECORDS_FILE, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="|")
        for r in rows:
            writer.writerow(
                [record_id, r["speaker_id"], r["gender"], r["text"], r["raw_path"], r["processed_path"], r["audio_url"], now]
            )
            record_id += 1


def _existing_processed_paths() -> set:
    if not RECORDS_FILE.exists():
        return set()
    with open(RECORDS_FILE, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter="|"))
    return {row[5] for row in rows[1:] if len(row) >= 6}


def _clear_records_text(paths: set):
    """Overwritten audio invalidates any transcript recorded for the old bytes."""
    if not RECORDS_FILE.exists():
        return
    rows = list(csv.reader(RECORDS_FILE.open("r", encoding="utf-8"), delimiter="|"))
    changed = 0
    for row in rows[1:]:
        if len(row) >= 6 and row[5] in paths and row[3].strip():
            row[3] = ""
            changed += 1
    if changed:
        with RECORDS_FILE.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter="|").writerows(rows)


def ingest(source: str, speaker_id: str, local_file: str | None, max_segments: int, on_segment=None) -> dict:
    """Download + split. on_segment(seg_path, entry), if given, runs for every
    KEPT segment right after it is written — used to push audio to the Telegram
    storage channel immediately (data survives even if the pipeline dies later)."""
    ensure_dirs()
    provenance_id = uuid.uuid4().hex[:12]
    workdir = Path(tempfile.mkdtemp(prefix="yt_ingest_"))

    if local_file:
        audio_path = Path(local_file).expanduser().resolve()
        if not audio_path.exists():
            raise FileNotFoundError(audio_path)
        meta = {"video_id": provenance_id, "title": audio_path.name, "channel": "local-file", "duration_seconds": None}
        source_label = f"local:{audio_path}"
    else:
        try:
            audio_path, meta = download_youtube(source, workdir)
        except Exception:
            shutil.rmtree(workdir, ignore_errors=True)
            raise
        source_label = f"youtube:{source}"

    raw_dir = RAW_ROOT / "youtube" / meta["video_id"]
    proc_dir = PROCESSED_ROOT / "youtube" / meta["video_id"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)

    # raw = untouched original + checksum
    raw_path = raw_dir / f"original{audio_path.suffix}"
    raw_path.write_bytes(audio_path.read_bytes())
    digest = sha256_of(raw_path)
    # downloaded copy is safe in raw/ now — free the temp workspace (was leaking ~64MB/run)
    shutil.rmtree(workdir, ignore_errors=True)

    audio = load_and_clean(raw_path)
    segments = split_segments(audio)[:max_segments]

    rows = []
    segment_log = []
    kept = 0
    prov_path = METADATA_DIR / f"provenance_{meta['video_id']}.json"
    # previous run of this video: reuse work only when the BYTES are identical
    old_by_path = {}
    prev = {}
    if prov_path.exists():
        try:
            prev = json.loads(prov_path.read_text(encoding="utf-8"))
            old_by_path = {e["path"]: e for e in prev.get("segments", [])}
        except (OSError, json.JSONDecodeError):
            old_by_path = {}
            prev = {}
    already = _existing_processed_paths()
    overwritten_changed: set[str] = set()
    for idx, seg in enumerate(segments, 1):
        ok, metrics = quick_quality_ok(seg)
        seg_path = proc_dir / f"yt_{meta['video_id']}_{idx:04d}.wav"
        seg.export(str(seg_path), format="wav")
        entry = {"path": str(seg_path), "duration_s": round(len(seg) / 1000.0, 2), "passed_gate": ok, **metrics}
        segment_log.append(entry)
        if ok:
            kept += 1
            entry["sha256"] = sha256_of(seg_path)
            old = old_by_path.get(str(seg_path))
            same_bytes = bool(old and old.get("sha256") and old["sha256"] == entry["sha256"])
            if same_bytes:
                # identical audio → previous transcription/storage still valid
                for key in (
                    "transcript", "transcript_status", "transcripted_at",
                    "storage_file_id", "storage_status", "uploaded_at",
                ):
                    if old.get(key) is not None:
                        entry[key] = old[key]
            elif str(seg_path) in already:
                # path existed but bytes differ → old text/file_id refer to OLD audio
                overwritten_changed.add(str(seg_path))
            rows.append(
                {
                    "speaker_id": speaker_id,
                    "gender": "unknown",
                    "text": "",  # filled by transcribe stage later (T1)
                    "raw_path": str(raw_path),
                    "processed_path": str(seg_path),
                    "audio_url": source_label,
                }
            )
            # Push to storage IMMEDIATELY: the first segments reach the Telegram
            # channel while the rest of the video is still being processed.
            if on_segment is not None:
                try:
                    on_segment(seg_path, entry)
                except Exception as exc:
                    entry["storage_status"] = f"upload_failed: {exc}"[:300]
                    print(f"segment {idx}: storage upload failed: {exc}")
        # Persist provenance after EVERY segment: an interruption must not lose
        # what was already uploaded (storage_file_id lives in the entry).
        prov_path.write_text(
            json.dumps(
                {
                    "ingested_at": datetime.now(timezone.utc).isoformat(),
                    "source_url": None if local_file else source,
                    "source_label": source_label,
                    "video_id": meta["video_id"],
                    "title": meta["title"],
                    "channel": meta["channel"],
                    "source_duration_seconds": meta["duration_seconds"],
                    "raw_path": str(raw_path),
                    "raw_sha256": digest,
                    "segments_kept": kept,
                    "segments_total": len(segment_log),
                    "segments": segment_log,
                    "license_note": "public web source; provenance recorded per report §7. TTS voice usage requires consent per §10.",
                    "pipeline_stage": "ingested_pending_db_validation",
                    # gender decision must survive re-ingest (else: re-label
                    # quota cost + readiness flicker). Source: prev provenance.
                    **{
                        k: prev[k]
                        for k in (
                            "speaker_gender",
                            "speaker_gender_source",
                            "speaker_gender_at",
                            "speaker_gender_tried",
                        )
                        if prev.get(k) is not None
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    # re-ingest of the same video must not duplicate records.csv rows
    fresh_rows = [r for r in rows if r["processed_path"] not in already]
    if len(fresh_rows) != len(rows):
        print(f"re-ingest: {len(rows) - len(fresh_rows)} segment(s) already in records.csv, skipped")
    append_records(fresh_rows)
    if overwritten_changed:
        _clear_records_text(overwritten_changed)
        print(f"re-ingest: cleared stale transcript text for {len(overwritten_changed)} overwritten segment(s)")

    # provenance (with per-segment storage_file_id) was already written in the loop
    return {
        "video_id": meta["video_id"],
        "title": meta["title"],
        "raw": str(raw_path),
        "segments_kept": kept,
        "segments_total": len(segment_log),
        "provenance": str(prov_path),
    }


def main():
    parser = argparse.ArgumentParser(description="Ingest Azerbaijani audio into the collection pipeline")
    parser.add_argument("url", nargs="?", help="YouTube URL")
    parser.add_argument("--local-file", help="process an existing audio file instead of downloading")
    parser.add_argument("--batch", help="text file with one URL (or video ID) per line; # = comment")
    parser.add_argument("--speaker-id", default="youtube", help="speaker folder id (default: youtube)")
    parser.add_argument("--max-segments", type=int, default=50)
    args = parser.parse_args()

    if args.batch:
        return run_batch(args)

    if not args.url and not args.local_file:
        parser.error("provide a URL, --batch file or --local-file")

    source = args.url or args.local_file
    result = ingest(source, args.speaker_id, args.local_file, args.max_segments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\nNext: admin review in Telegram (or DB import when Postgres is up), then auto-transcribe (T1).")


def run_batch(args):
    batch_path = Path(args.batch).expanduser().resolve()
    if not batch_path.exists():
        raise SystemExit(f"Batch file not found: {batch_path}")

    lines = []
    for raw in batch_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith(("http://", "https://")):
            line = f"https://www.youtube.com/watch?v={line}"  # allow bare video IDs
        lines.append(line)

    print(f"Batch: {len(lines)} source(s) from {batch_path.name}")
    results = []
    for idx, url in enumerate(lines, 1):
        print(f"[{idx}/{len(lines)}] {url}")
        try:
            r = ingest(url, args.speaker_id, None, args.max_segments)
            r["url"] = url
            r["ok"] = True
        except Exception as exc:
            r = {"url": url, "ok": False, "error": str(exc)[:300]}
            print(f"    FAILED: {exc}")
        results.append(r)
        if r.get("ok"):
            print(f"    -> {r['segments_kept']}/{r['segments_total']} segments kept ({r['title'][:50]})")

    ok = [r for r in results if r["ok"]]
    total = sum(r.get("segments_kept", 0) for r in ok)
    summary = {"sources_ok": len(ok), "sources_failed": len(results) - len(ok), "segments_total_kept": total}
    summary_path = batch_path.with_suffix(batch_path.suffix + ".summary.json")
    summary_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nBATCH DONE: {summary}")
    print(f"Report: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
