"""GPU Smart Sentence & Suffix-Safe Audio Segmenter (faster-whisper word timestamps).

Replaces blind silence splitting for long audiobooks/podcasts on Colab or Kaggle GPU:
1. Transcribes full audio with ``faster-whisper`` (``word_timestamps=True``, ``vad_filter=True``).
2. Groups words into complete sentences/clauses (3.0–12.0 s) at ``. ? !`` (or ``, ; :`` /
   pause >= 0.45 s when approaching max length).
3. Slices 16 kHz mono ``.wav`` clips with ``+100 ms`` lead and ``+200 ms`` tail padding
   after the final word's timestamp so Azerbaijani suffixes are never clipped.
4. Outputs ``clips/*.wav``, ``metadata.jsonl`` (HF audiofolder), ``transcripts.csv``
   (``import_transcripts.py`` format), and ``train/val/test.parquet``.
"""

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import soundfile as sf

# Ensure apps/ml-engine is importable when run as a script
_ML_ROOT = Path(__file__).resolve().parents[1]
if str(_ML_ROOT) not in sys.path:
    sys.path.insert(0, str(_ML_ROOT))

try:
    from nlp.alphabet import az_lower
    from tts.frontend import normalize_az_text
except Exception:
    def az_lower(t: str) -> str:
        return (t or "").replace("I", "ı").replace("İ", "i").lower()

    def normalize_az_text(t: str) -> str:
        return " ".join((t or "").split())


_SENTENCE_END_RE = re.compile(r"[.!?…]+$")
_CLAUSE_END_RE = re.compile(r"[,;:—]+$")


def _download_youtube_audio(url: str, work_dir: Path, cookies_path: str | None = None) -> Path:
    """Download full audio from YouTube as 16 kHz mono WAV."""
    out_tpl = str(work_dir / "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-x",
        "--audio-format", "wav",
        "--postprocessor-args", "ffmpeg:-ac 1 -ar 16000",
        "-o", out_tpl,
    ]
    if cookies_path and Path(cookies_path).exists():
        cmd += ["--cookies", cookies_path]
    cmd.append(url)
    subprocess.run(cmd, check=True)
    wavs = sorted(work_dir.glob("*.wav"))
    if not wavs:
        raise RuntimeError(f"No WAV downloaded for {url}")
    return wavs[0]


def _ensure_wav_16k(audio_path: Path, work_dir: Path) -> Path:
    """Convert any audio file to 16 kHz mono WAV via ffmpeg if needed."""
    if audio_path.suffix.lower() == ".wav":
        info = sf.info(str(audio_path))
        if info.samplerate == 16000 and info.channels == 1:
            return audio_path
    out_wav = work_dir / f"{audio_path.stem}_16k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(audio_path), "-ac", "1", "-ar", "16000", str(out_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_wav


def group_words_into_sentences(
    words: list[dict],
    min_sec: float = 3.0,
    max_sec: float = 12.0,
    pause_break_sec: float = 0.45,
) -> list[dict]:
    """Group word dicts ``{word, start, end}`` into suffix-safe sentence chunks."""
    chunks: list[dict] = []
    cur: list[dict] = []

    def _flush():
        if not cur:
            return
        start = float(cur[0]["start"])
        end = float(cur[-1]["end"])
        dur = end - start
        raw_text = " ".join(w["word"].strip() for w in cur).strip()
        raw_text = re.sub(r"\s+([,.!?;:])", r"\1", raw_text)
        if dur >= 1.5 and len(raw_text.split()) >= 2:
            chunks.append({"start": start, "end": end, "text": raw_text})
        cur.clear()

    for idx, w in enumerate(words):
        if not cur:
            cur.append(w)
            continue

        prev = cur[-1]
        gap = float(w["start"]) - float(prev["end"])
        cur_dur = float(prev["end"]) - float(cur[0]["start"])
        next_dur = float(w["end"]) - float(cur[0]["start"])
        prev_tok = prev["word"].strip()

        # Hard cap: break before exceeding max_sec
        if next_dur > max_sec and cur_dur >= min_sec:
            _flush()
            cur.append(w)
            continue

        # Sentence-ending punctuation (. ? !) once we reached min_sec
        if _SENTENCE_END_RE.search(prev_tok) and cur_dur >= min_sec:
            _flush()
            cur.append(w)
            continue

        # Clause punctuation (, ; :) or noticeable pause once comfortably long (>= 5.5s)
        if cur_dur >= 5.5 and (_CLAUSE_END_RE.search(prev_tok) or gap >= pause_break_sec):
            _flush()
            cur.append(w)
            continue

        cur.append(w)

    _flush()
    return chunks


def segment_audio_gpu(
    audio_paths: list[Path],
    out_dir: Path,
    gender: str = "female",
    model_size: str = "large-v3",
    min_sec: float = 3.0,
    max_sec: float = 12.0,
    lead_pad_ms: int = 100,
    tail_pad_ms: int = 200,
) -> dict:
    """Transcribe and slice ``audio_paths`` into sentence-aligned 16 kHz WAVs + metadata."""
    from faster_whisper import WhisperModel
    import polars as pl

    out_dir.mkdir(parents=True, exist_ok=True)
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / "_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        model = WhisperModel(model_size, device="cuda", compute_type="float16")
    except Exception:
        model = WhisperModel(model_size, device="cuda", compute_type="float32")
    records: list[dict] = []

    for src_path in audio_paths:
        wav_path = _ensure_wav_16k(src_path, work_dir)
        audio_data, sr = sf.read(str(wav_path), dtype="float32")
        total_samples = len(audio_data)

        segments_iter, _ = model.transcribe(
            audio_data,
            language="az",
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
        )

        words: list[dict] = []
        for seg in segments_iter:
            if not seg.words:
                continue
            for w in seg.words:
                if w.word and w.word.strip():
                    words.append({"word": w.word, "start": w.start, "end": w.end})

        chunks = group_words_into_sentences(words, min_sec=min_sec, max_sec=max_sec)
        stem = src_path.stem
        for idx, ch in enumerate(chunks, start=1):
            s_idx = max(0, int((ch["start"] - lead_pad_ms / 1000.0) * sr))
            e_idx = min(total_samples, int((ch["end"] + tail_pad_ms / 1000.0) * sr))
            clip_audio = audio_data[s_idx:e_idx]
            dur = len(clip_audio) / float(sr)
            if dur < 1.8:
                continue

            clean_text = az_lower(normalize_az_text(ch["text"]))
            word_count = len(clean_text.split())
            if word_count < 3:
                continue

            clip_name = f"{stem}_{idx:04d}.wav"
            clip_path = clips_dir / clip_name
            sf.write(str(clip_path), clip_audio, sr)

            records.append({
                "sample_id": f"gpu:{stem}:{idx:04d}",
                "file_name": clip_name,
                "audio_path": str(clip_path),
                "text": clean_text,
                "normalized_text": clean_text,
                "speaker_id": stem,
                "gender": gender,
                "purpose": "tts_and_stt",
                "word_count": word_count,
                "duration_s": round(dur, 3),
            })

    # Write metadata.jsonl (for HF audiofolder) & transcripts.csv
    with (out_dir / "metadata.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps({"file_name": r["file_name"], "text": r["text"], "speaker_id": 0}, ensure_ascii=False) + "\n")

    with (out_dir / "transcripts.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sample_id", "text"])
        w.writeheader()
        for r in records:
            w.writerow({"sample_id": r["sample_id"], "text": r["text"]})

    # Write train / val / test Parquet splits (96% / 2% / 2%)
    if records:
        df = pl.DataFrame(records)
        n = len(df)
        n_test = max(1, int(n * 0.02))
        n_val = max(1, int(n * 0.02))
        n_train = max(1, n - n_val - n_test)
        df.slice(0, n_train).write_parquet(out_dir / "train.parquet")
        df.slice(n_train, n_val).write_parquet(out_dir / "val.parquet")
        df.slice(n_train + n_val, n_test).write_parquet(out_dir / "test.parquet")

    total_hours = sum(r["duration_s"] for r in records) / 3600.0
    summary = {"clips": len(records), "total_hours": round(total_hours, 2), "out_dir": str(out_dir)}
    print("Smart GPU segmentation complete:", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Suffix-safe GPU sentence audio segmenter")
    parser.add_argument("--input", type=str, help="Audio file or directory of audio files")
    parser.add_argument("--url", type=str, help="YouTube URL to download and segment")
    parser.add_argument("--cookies", type=str, default=None, help="Optional youtube_cookies.txt path")
    parser.add_argument("--out-dir", type=str, required=True, help="Output dataset directory")
    parser.add_argument("--gender", type=str, default="female", choices=["female", "male"])
    parser.add_argument("--model-size", type=str, default="large-v3")
    parser.add_argument("--min-sec", type=float, default=3.0)
    parser.add_argument("--max-sec", type=float, default=12.0)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_paths: list[Path] = []

    if args.url:
        dl_dir = out_dir / "_dl"
        dl_dir.mkdir(parents=True, exist_ok=True)
        audio_paths.append(_download_youtube_audio(args.url, dl_dir, args.cookies))
    if args.input:
        p = Path(args.input)
        if p.is_dir():
            for ext in ("*.wav", "*.mp3", "*.m4a", "*.flac", "*.ogg", "*.opus"):
                audio_paths.extend(sorted(p.glob(ext)))
        elif p.exists():
            audio_paths.append(p)

    if not audio_paths:
        raise SystemExit("Provide --input <file_or_dir> or --url <youtube_url>")

    segment_audio_gpu(
        audio_paths=audio_paths,
        out_dir=out_dir,
        gender=args.gender,
        model_size=args.model_size,
        min_sec=args.min_sec,
        max_sec=args.max_sec,
    )


if __name__ == "__main__":
    main()
