#!/usr/bin/env python3
"""Re-cut the 21-video corpus into SENTENCE-LEVEL TTS clips.

Why: the default ingest splitter (`tools/youtube_ingest.py`, SPLIT_SILENCE_MS=500,
MIN_DURATION=1.5) cut at *every* pause >= 0.5 s, producing 7,799 clips with a
~2.5 s median (28% were 1-2 s). Very short clips hurt TTS prosody (the model
learns choppy, breathless speech and clips long sentences). This tool re-splits
the ORIGINAL raw audio with a larger silence gap so cuts land on real sentence
boundaries, then merges leftover fragments -> clips mostly in the 3-12 s range.

It does NOT touch the canonical dataset (processed/ + metadata/). Output is a
separate folder so both can coexist:

  input : data/telegram-collector-dataset/raw/youtube/<video_id>/original.webm
  output: data/tts-sentence-dataset/youtube/<video_id>/yt_<video_id>_NNNN.wav
          data/tts-sentence-dataset/manifest.csv   (sample_id, video_id, path, duration_s)

Usage:
  apps/ml-engine/.venv312/bin/python run/tts_resegment.py --limit 1   # test 1 video
  apps/ml-engine/.venv312/bin/python run/tts_resegment.py             # all 21
  apps/ml-engine/.venv312/bin/python run/tts_resegment.py --video 3YXX11igaOw
"""

from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATASET_ROOT = REPO / "data" / "telegram-collector-dataset"
RAW_YT = DATASET_ROOT / "raw" / "youtube"
OUT_ROOT = REPO / "data" / "tts-sentence-dataset"
OUT_YT = OUT_ROOT / "youtube"
MANIFEST = OUT_ROOT / "manifest.csv"

# --- sentence-level splitting parameters ---
TARGET_RATE = 22050          # same contract as the rest of the pipeline
MIN_SIL_MS = 800             # only cut at gaps >= 0.8 s (real sentence breaks)
SIL_THRESH_DB = -38          # quiet enough to ignore breaths/noise
KEEP_SIL_MS = 200            # keep a little natural lead/tail silence
MIN_CLIP = 3.0               # merge EVERY clip shorter than this into a neighbour
MAX_CLIP = 15.0              # hard ceiling: split anything longer
DROP_BELOW = 1.2             # drop leftover slivers below this
STREAM_CHUNK_S = 300         # decode in 5-min pieces so RAM stays bounded


def _ffmpeg_bin() -> str:
    return shutil.which("ffmpeg") or str(Path.home() / ".local" / "bin" / "ffmpeg")


def _configure_pydub():
    from pydub import AudioSegment

    ff = _ffmpeg_bin()
    if Path(ff).exists():
        AudioSegment.converter = ff
    return AudioSegment


def _split_overlong(seg, AudioSegment):
    """Split a >MAX_CLIP segment, preferring internal silences, else hard-slice."""
    from pydub.silence import split_on_silence

    max_ms = int(MAX_CLIP * 1000)
    if len(seg) <= max_ms:
        return [seg]
    parts = split_on_silence(
        seg, min_silence_len=400, silence_thresh=SIL_THRESH_DB, keep_silence=150
    ) or [seg]
    out = []
    for p in parts:
        while len(p) > max_ms:
            out.append(p[:max_ms])
            p = p[max_ms:]
        if len(p) > 0:
            out.append(p)
    return out


def _pack(segs, min_ms: int):
    """Merge EVERY segment shorter than min_ms into a neighbour.

    Greedy: attach a short piece to the previous kept clip; if none exists yet,
    carry it forward and prepend it to the next clip. Segments already >= min_ms
    are left untouched, so real sentences keep their own boundaries.
    """
    out: list = []
    carry = None
    for s in segs:
        if carry is not None:
            s = carry + s
            carry = None
        if len(s) < min_ms:
            if out:
                out[-1] = out[-1] + s
            else:
                carry = s
        else:
            out.append(s)
    if carry is not None:
        if out:
            out[-1] = out[-1] + carry
        else:
            out.append(carry)
    return out


def sentence_segments(webm: Path, AudioSegment):
    """Yield sentence-level clips (>= MIN_CLIP) from a raw webm.

    Two passes: first pack the raw silence-chunks into clips merging every piece
    shorter than MIN_CLIP, then re-split the (now possibly long) results at their
    internal silences, then pack once more so no clipped sliver survives.
    """
    from pydub.silence import split_on_silence

    ff = _ffmpeg_bin()
    tmp = Path(tempfile.mkdtemp(prefix="reseg_"))
    pieces = []
    try:
        subprocess.run(
            [
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(webm), "-vn",
                "-ar", str(TARGET_RATE), "-ac", "1",
                "-f", "segment", "-segment_time", str(STREAM_CHUNK_S),
                "-c:a", "pcm_s16le",
                str(tmp / "chunk_%04d.wav"),
            ],
            check=True,
        )
        for cp in sorted(tmp.glob("chunk_*.wav")):
            chunk = AudioSegment.from_wav(str(cp))
            chunks = split_on_silence(
                chunk,
                min_silence_len=MIN_SIL_MS,
                silence_thresh=SIL_THRESH_DB,
                keep_silence=KEEP_SIL_MS,
            ) or [chunk]
            for s in chunks:
                pieces.extend(_split_overlong(s, AudioSegment))
            cp.unlink(missing_ok=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    min_ms = int(MIN_CLIP * 1000)
    packed = _pack(pieces, min_ms)
    final = []
    for s in packed:
        final.extend(_split_overlong(s, AudioSegment))
    final = _pack(final, min_ms)
    for s in final:
        if len(s) / 1000.0 >= DROP_BELOW:
            yield s


def process_video(video_dir: Path, AudioSegment) -> list[dict]:
    video_id = video_dir.name
    webm = video_dir / "original.webm"
    if not webm.exists():
        src = sorted(video_dir.glob("original.*"))
        if not src:
            print(f"[{video_id}] no original.* — skip")
            return []
        webm = src[0]

    out_dir = OUT_YT / video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.wav"):  # clear a previous run so no stale clips linger
        stale.unlink()
    rows = []
    for idx, seg in enumerate(sentence_segments(webm, AudioSegment), 1):
        stem = f"yt_{video_id}_{idx:04d}"
        wav = out_dir / f"{stem}.wav"
        seg.export(str(wav), format="wav")
        rows.append(
            {
                "sample_id": f"yt:{video_id}:{stem}",
                "video_id": video_id,
                "path": str(wav),
                "duration_s": round(len(seg) / 1000.0, 2),
            }
        )
    total = sum(r["duration_s"] for r in rows)
    print(f"[{video_id}] {len(rows)} clips, {total/60:.1f} min")
    return rows


def main():
    ap = argparse.ArgumentParser(description="Re-cut raw audio into sentence-level TTS clips.")
    ap.add_argument("--limit", type=int, default=0, help="process only the first N videos")
    ap.add_argument("--video", default=None, help="process only this video_id")
    args = ap.parse_args()

    AudioSegment = _configure_pydub()

    if args.video:
        video_dirs = [RAW_YT / args.video]
    else:
        video_dirs = sorted(p for p in RAW_YT.iterdir() if p.is_dir())
    if args.limit:
        video_dirs = video_dirs[: args.limit]

    OUT_YT.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict] = []
    for vd in video_dirs:
        if not vd.exists():
            print(f"[{vd.name}] not found — skip")
            continue
        all_rows.extend(process_video(vd, AudioSegment))

    with open(MANIFEST, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sample_id", "video_id", "path", "duration_s"])
        w.writeheader()
        w.writerows(all_rows)

    if not all_rows:
        print("no clips produced")
        return
    durs = sorted(r["duration_s"] for r in all_rows)
    n = len(durs)
    total = sum(durs)
    buckets = [(0, 2), (2, 3), (3, 4), (4, 6), (6, 10), (10, 15), (15, 1e9)]
    print("\n=== SUMMARY ===")
    print(f"videos       : {len(video_dirs)}")
    print(f"clips        : {n}")
    print(f"total audio  : {total/60:.1f} min ({total/3600:.2f} h)")
    print(f"median       : {durs[n//2]:.2f} s   min {durs[0]:.2f}   max {durs[-1]:.2f}")
    for lo, hi in buckets:
        c = sum(1 for d in durs if lo <= d < hi)
        print(f"  {lo:>4.0f}-{('%g' % hi) if hi < 1e9 else '+':<5} s : {c:5d} ({100*c/n:.1f}%)")
    print(f"\nmanifest     : {MANIFEST}")


if __name__ == "__main__":
    sys.exit(main())
