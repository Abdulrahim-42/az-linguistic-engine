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
MIN_VOICED_RATIO = 0.12
MAX_SPECTRAL_FLATNESS = 0.70
MIN_WEBRTC_SPEECH_RATIO = 0.14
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


def _detect_js_runtimes() -> dict:
    """Detect deno/node binaries (even outside systemd default PATH) for yt-dlp EJS."""
    runtimes: dict = {}
    deno_candidates = [
        shutil.which("deno"),
        str(Path.home() / ".deno" / "bin" / "deno"),
        str(Path.home() / ".local" / "bin" / "deno"),
        "/usr/local/bin/deno",
    ]
    for c in deno_candidates:
        if c and Path(c).is_file():
            runtimes["deno"] = {"path": str(c)}
            break

    node_candidates = [
        shutil.which("node"),
        shutil.which("nodejs"),
        "/usr/bin/node",
        "/usr/bin/nodejs",
        "/usr/local/bin/node",
    ]
    for c in node_candidates:
        if c and Path(c).is_file():
            runtimes["node"] = {"path": str(c)}
            break

    return runtimes


def _ytdlp_base_opts() -> dict:
    """Return shared yt-dlp options: cookies, JS runtime (deno/node), EJS, proxy."""
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "remote_components": ["ejs:github"],
    }
    js_runtimes = _detect_js_runtimes()
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes

    # Browser impersonation (curl_cffi) hardens against YouTube bot checks.
    # YOUTUBE_IMPERSONATE="" disables it; default "chrome" matches YouTube best.
    impersonate = (os.environ.get("YOUTUBE_IMPERSONATE") or "chrome").strip()
    if impersonate:
        try:
            import curl_cffi  # noqa: F401 — required for impersonation
            from yt_dlp.networking.impersonate import ImpersonateTarget

            opts["impersonate"] = ImpersonateTarget.from_str(impersonate)
        except Exception:
            pass  # impersonation is best-effort, never fatal

    if not shutil.which("ffmpeg"):
        local_ffmpeg = Path.home() / ".local" / "bin" / "ffmpeg"
        if local_ffmpeg.is_file():
            opts["ffmpeg_location"] = str(local_ffmpeg.parent)

    # Cookies: an explicit browser (host runs with a logged-in session) wins;
    # otherwise fall back to a Netscape cookies.txt file.
    browser_env = (os.environ.get("YOUTUBE_COOKIES_FROM_BROWSER") or "").strip()
    if browser_env:
        name, _, profile = browser_env.partition(":")
        opts["cookiesfrombrowser"] = (name.lower(), profile or None, None, None)
    else:
        cookie_env = (os.environ.get("YOUTUBE_COOKIES_FILE") or "").strip()
        candidates = []
        if cookie_env:
            p = Path(cookie_env).expanduser()
            candidates.append(p if p.is_absolute() else (REPO_ROOT / p))
        candidates.append(REPO_ROOT / "youtube_cookies.txt")

        for candidate in candidates:
            if candidate.is_file() and candidate.stat().st_size > 0:
                opts["cookiefile"] = str(candidate)
                break

    proxy = (os.environ.get("YOUTUBE_PROXY") or "").strip()
    if proxy:
        opts["proxy"] = proxy
    return opts


def expand_source_urls(source: str, max_videos: int = 20, max_duration_seconds: int = 3600) -> list[str]:
    """Expand a single video, playlist, or channel URL into concrete video URLs."""
    import yt_dlp

    opts = {
        **_ytdlp_base_opts(),
        "extract_flat": "in_playlist",
        "noplaylist": False,
        "playlistend": max_videos * 3,
        "ignoreerrors": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(source, download=False)
    if not info:
        return [source]
    entries = info.get("entries")
    if not entries:
        return [source]

    urls: list[str] = []
    for entry in entries:
        if not entry:
            continue
        if entry.get("live_status") == "is_live":
            continue
        dur = entry.get("duration")
        if max_duration_seconds and dur and dur > max_duration_seconds:
            continue
        vid = entry.get("id")
        url = entry.get("webpage_url") or entry.get("url")
        if vid and (not url or not str(url).startswith("http")):
            url = f"https://www.youtube.com/watch?v={vid}"
        if url and str(url).startswith("http"):
            urls.append(str(url))
        if len(urls) >= max_videos:
            break
    return urls or [source]


def download_youtube(url: str, workdir: Path) -> tuple[Path, dict]:
    """Download best audio via yt-dlp Python API. Returns (file, info)."""
    import yt_dlp

    opts = {
        **_ytdlp_base_opts(),
        "format": "bestaudio/best/140/251/234/bestvideo+bestaudio",
        "outtmpl": str(workdir / "source.%(ext)s"),
        "noplaylist": True,
        "writeinfojson": False,
        "writesubtitles": True,
        "writeautomaticsub": False,
        "subtitleslangs": ["az"],
        "subtitlesformat": "vtt/srt",
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    sub_exts = {".vtt", ".srt", ".ass", ".lrc", ".json"}
    candidates = sorted(
        p for p in workdir.glob("source.*")
        if p.suffix.lower() not in sub_exts
    )
    if not candidates:
        raise RuntimeError("yt-dlp downloaded nothing")
    audio_path = candidates[0]
    sub_files = sorted(p for p in workdir.glob("source*.vtt")) + sorted(p for p in workdir.glob("source*.srt"))
    meta = {
        "video_id": info.get("id", "unknown"),
        "title": info.get("title", "unknown"),
        "channel": info.get("uploader") or info.get("channel") or "unknown",
        "duration_seconds": info.get("duration"),
        "subtitle_path": str(sub_files[0]) if sub_files else None,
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


def _speech_qc_metrics(samples_norm, sample_rate: int, rms: float) -> dict:
    """Compute voiced ratio, spectral flatness, and WebRTC VAD speech ratio."""
    try:
        import numpy as np
        import webrtcvad
    except ImportError:
        return {}

    arr = np.asarray(samples_norm, dtype=np.float32)
    if arr.size == 0 or sample_rate <= 0:
        return {}

    frame_size = max(1, int(sample_rate * 0.02))
    frame_count = arr.size // frame_size
    voiced_ratio = 0.0
    voiced_samples = arr
    if frame_count > 0:
        frames = arr[: frame_count * frame_size].reshape(frame_count, frame_size)
        frame_rms = np.sqrt(np.mean(np.square(frames), axis=1))
        thresh = max(MIN_RMS * 1.5, rms * 0.35)
        mask = frame_rms > thresh
        voiced_ratio = float(np.mean(mask))
        selected = frames[mask].reshape(-1)
        if selected.size > 0:
            voiced_samples = selected

    window = np.hanning(voiced_samples.size)
    spectrum = np.abs(np.fft.rfft(voiced_samples * window)) + 1e-12
    arith_mean = float(np.mean(spectrum))
    spectral_flatness = (
        float(np.exp(np.mean(np.log(spectrum)))) / arith_mean if arith_mean > 0 else 1.0
    )

    vad_rate = 16000
    duration = arr.size / float(sample_rate)
    target_len = max(1, int(round(duration * vad_rate)))
    resampled = np.interp(
        np.linspace(0.0, 1.0, num=target_len, endpoint=False),
        np.linspace(0.0, 1.0, num=arr.size, endpoint=False),
        arr,
    )
    pcm16 = (np.clip(resampled, -1.0, 1.0) * 32767).astype(np.int16)
    vad_frame = int(vad_rate * 0.03)
    vad_frames = pcm16.size // vad_frame
    webrtc_speech_ratio = 0.0
    if vad_frames > 0:
        vad = webrtcvad.Vad(3)
        speech_count = sum(
            1
            for i in range(vad_frames)
            if vad.is_speech(pcm16[i * vad_frame : (i + 1) * vad_frame].tobytes(), vad_rate)
        )
        webrtc_speech_ratio = speech_count / vad_frames

    return {
        "voiced_ratio": round(voiced_ratio, 4),
        "spectral_flatness": round(spectral_flatness, 4),
        "webrtc_speech_ratio": round(webrtc_speech_ratio, 4),
    }


def quick_quality_ok(segment) -> tuple[bool, dict]:
    """Speech & signal QC gate matching processing_service thresholds."""
    samples = segment.get_array_of_samples()
    if not samples:
        return False, {"reason": "empty"}
    # Normalize by actual sample width: YouTube webm/opus decodes as 32-bit,
    # assuming 16-bit (32768) marks everything as "clipped".
    max_amp = float(1 << (8 * segment.sample_width - 1))
    norm = [s / max_amp for s in samples]
    peak = max(abs(x) for x in norm)
    rms = (sum(x * x for x in norm) / len(norm)) ** 0.5
    metrics = {"rms": round(rms, 6), "peak": round(peak, 6)}
    if rms < MIN_RMS:
        metrics["reason"] = "too quiet"
        return False, metrics
    if peak >= MAX_PEAK:
        metrics["reason"] = "clipped"
        return False, metrics

    qc = _speech_qc_metrics(norm, segment.frame_rate, rms)
    metrics.update(qc)
    if qc:
        if qc["webrtc_speech_ratio"] < MIN_WEBRTC_SPEECH_RATIO:
            metrics["reason"] = "no human speech detected (music/noise)"
            return False, metrics
        if qc["voiced_ratio"] < MIN_VOICED_RATIO:
            metrics["reason"] = "too little voiced speech"
            return False, metrics
        if qc["spectral_flatness"] > MAX_SPECTRAL_FLATNESS:
            metrics["reason"] = "noise-like spectrum"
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


def update_records_gender(paths: set[str], gender: str) -> int:
    """Keep records.csv gender column synced with provenance speaker_gender."""
    if not RECORDS_FILE.exists() or not paths:
        return 0
    rows = list(csv.reader(RECORDS_FILE.open("r", encoding="utf-8"), delimiter="|"))
    changed = 0
    for row in rows[1:]:
        if len(row) >= 6 and row[5] in paths and row[2] != gender:
            row[2] = gender
            changed += 1
    if changed:
        with RECORDS_FILE.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter="|").writerows(rows)
    return changed


def ingest(
    source: str,
    speaker_id: str,
    local_file: str | None,
    max_segments: int = 0,
    on_segment=None,
    purpose: str = "stt_only",
) -> dict:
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

    # raw = untouched original + checksum (stream copy, never load full file into RAM)
    raw_path = raw_dir / f"original{audio_path.suffix}"
    shutil.copy2(audio_path, raw_path)
    digest = sha256_of(raw_path)
    # downloaded copy is safe in raw/ now — free the temp workspace (was leaking ~64MB/run)
    shutil.rmtree(workdir, ignore_errors=True)

    def _iter_streamed_segments():
        """Split raw_path via streaming ffmpeg into 5-min 22kHz mono chunks (~13MB each)
        so 1GB-RAM servers never OOM-kill on 1-3h videos."""
        import subprocess
        from pydub import AudioSegment

        ffmpeg_bin = shutil.which("ffmpeg") or str(Path.home() / ".local" / "bin" / "ffmpeg")
        chunk_dir = Path(tempfile.mkdtemp(prefix="yt_chunks_"))
        try:
            cmd = [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_path), "-vn",
                "-ar", str(TARGET_RATE), "-ac", "1",
                "-f", "segment", "-segment_time", "300",
                "-c:a", "pcm_s16le",
                str(chunk_dir / "chunk_%04d.wav"),
            ]
            subprocess.run(cmd, check=True)
            for chunk_path in sorted(chunk_dir.glob("chunk_*.wav")):
                chunk_audio = AudioSegment.from_wav(str(chunk_path))
                for seg in split_segments(chunk_audio):
                    yield seg
                chunk_path.unlink(missing_ok=True)
        finally:
            shutil.rmtree(chunk_dir, ignore_errors=True)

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
    for idx, seg in enumerate(_iter_streamed_segments(), 1):
        if max_segments and max_segments > 0 and idx > max_segments:
            break
        ok, metrics = quick_quality_ok(seg)
        seg_path = proc_dir / f"yt_{meta['video_id']}_{idx:04d}.wav"
        entry = {"path": str(seg_path), "duration_s": round(len(seg) / 1000.0, 2), "passed_gate": ok, **metrics}
        segment_log.append(entry)
        if ok:
            seg.export(str(seg_path), format="wav")
            kept += 1
            entry["sha256"] = sha256_of(seg_path)
            old = old_by_path.get(str(seg_path))
            same_bytes = bool(old and old.get("sha256") and old["sha256"] == entry["sha256"])
            if same_bytes:
                # identical audio → previous transcription/storage still valid
                for key in (
                    "transcript", "transcript_status", "transcripted_at",
                    "storage_file_id", "storage_message_id", "storage_status", "uploaded_at",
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
                    "purpose": prev.get("purpose") or purpose or "stt_only",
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
    parser.add_argument("url", nargs="?", help="YouTube URL (video, playlist, or channel)")
    parser.add_argument("--local-file", help="process an existing audio file instead of downloading")
    parser.add_argument("--batch", help="text file with one URL (or video ID) per line; # = comment")
    parser.add_argument("--speaker-id", default="youtube", help="speaker folder id (default: youtube)")
    parser.add_argument("--max-segments", type=int, default=0, help="max segments per video (0 = unlimited)")
    parser.add_argument("--max-videos", type=int, default=20, help="max videos per playlist/channel")
    parser.add_argument("--purpose", default="stt_only", choices=["stt_only", "tts_and_stt"], help="corpus purpose tag")
    parser.add_argument("--sync-telegram", action="store_true", help="upload segments to Telegram storage during ingest")
    parser.add_argument("--prune-local", action="store_true", help="delete local audio after confirming Telegram storage")
    parser.add_argument("--transcribe", action="store_true", help="also run Gemini candidate transcription")
    args = parser.parse_args()

    if args.batch:
        return run_batch(args)

    if not args.url and not args.local_file:
        parser.error("provide a URL, --batch file or --local-file")

    source = args.url or args.local_file
    if args.sync_telegram or (not args.local_file and any(k in source for k in ("list=", "/playlist", "/@", "/channel/"))):
        ml_engine_dir = Path(__file__).resolve().parents[1]
        if str(ml_engine_dir) not in sys.path:
            sys.path.insert(0, str(ml_engine_dir))
        from services import youtube_pipeline_service

        if args.local_file:
            result = youtube_pipeline_service.ingest_local_file(
                args.local_file,
                max_segments=args.max_segments,
                speaker_id=args.speaker_id,
                purpose=args.purpose,
                prune_local=args.prune_local,
            )
        else:
            result = youtube_pipeline_service.ingest_batch(
                [source],
                max_segments=args.max_segments,
                max_videos=args.max_videos,
                transcribe=args.transcribe,
                prune_local=args.prune_local,
                purpose=args.purpose,
                skip_existing=False,
            )
    else:
        result = ingest(source, args.speaker_id, args.local_file, args.max_segments, purpose=args.purpose)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\nNext: admin review in Telegram (or Transkript Yoxla), then verify.")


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

    if args.sync_telegram or args.transcribe or args.prune_local:
        ml_engine_dir = Path(__file__).resolve().parents[1]
        if str(ml_engine_dir) not in sys.path:
            sys.path.insert(0, str(ml_engine_dir))
        from services import youtube_pipeline_service

        report = youtube_pipeline_service.ingest_batch(
            lines,
            max_segments=args.max_segments,
            max_videos=args.max_videos,
            transcribe=args.transcribe,
            prune_local=args.prune_local,
            purpose=args.purpose,
            skip_existing=True,
        )
        summary_path = batch_path.with_suffix(batch_path.suffix + ".summary.json")
        summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"Report: {summary_path}")
        return 0

    expanded = []
    for url in lines:
        expanded.extend(expand_source_urls(url, max_videos=args.max_videos))
    print(f"Batch: {len(expanded)} video(s) from {batch_path.name}")
    results = []
    for idx, url in enumerate(expanded, 1):
        print(f"[{idx}/{len(expanded)}] {url}")
        try:
            r = ingest(url, args.speaker_id, None, args.max_segments, purpose=args.purpose)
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
