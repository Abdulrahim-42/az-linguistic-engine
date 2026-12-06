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
    segments = []
    for chunk in chunks:
        dur = len(chunk) / 1000.0
        if dur < MIN_DURATION:
            continue
        if dur > MAX_DURATION:
            # cut long chunk in half once; drop if still too long
            half = len(chunk) // 2
            for part in (chunk[:half], chunk[half:]):
                if MIN_DURATION <= len(part) / 1000.0 <= MAX_DURATION:
                    segments.append(part)
            continue
        segments.append(chunk)
    return segments


def quick_quality_ok(segment) -> tuple[bool, dict]:
    """Cheap gate matching processing_service constants. Full gate = DB job later."""
    samples = segment.get_array_of_samples()
    if not samples:
        return False, {"reason": "empty"}
    peak = max(abs(s) for s in samples) / 32768.0
    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / len(samples)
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


def ingest(source: str, speaker_id: str, local_file: str | None, max_segments: int) -> dict:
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
        audio_path, meta = download_youtube(source, workdir)
        source_label = f"youtube:{source}"

    raw_dir = RAW_ROOT / "youtube" / meta["video_id"]
    proc_dir = PROCESSED_ROOT / "youtube" / meta["video_id"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)

    # raw = untouched original + checksum
    raw_path = raw_dir / f"original{audio_path.suffix}"
    raw_path.write_bytes(audio_path.read_bytes())
    digest = sha256_of(raw_path)

    audio = load_and_clean(raw_path)
    segments = split_segments(audio)[:max_segments]

    rows = []
    segment_log = []
    kept = 0
    for idx, seg in enumerate(segments, 1):
        ok, metrics = quick_quality_ok(seg)
        seg_path = proc_dir / f"yt_{meta['video_id']}_{idx:04d}.wav"
        seg.export(str(seg_path), format="wav")
        entry = {"path": str(seg_path), "duration_s": round(len(seg) / 1000.0, 2), "passed_gate": ok, **metrics}
        segment_log.append(entry)
        if not ok:
            continue
        kept += 1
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

    append_records(rows)

    provenance = {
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
    }
    prov_path = METADATA_DIR / f"provenance_{meta['video_id']}.json"
    prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")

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
    parser.add_argument("--speaker-id", default="youtube", help="speaker folder id (default: youtube)")
    parser.add_argument("--max-segments", type=int, default=50)
    args = parser.parse_args()

    if not args.url and not args.local_file:
        parser.error("provide a URL or --local-file")

    source = args.url or args.local_file
    result = ingest(source, args.speaker_id, args.local_file, args.max_segments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\nNext: admin review in Telegram (or DB import when Postgres is up), then auto-transcribe (T1).")


if __name__ == "__main__":
    sys.exit(main())
