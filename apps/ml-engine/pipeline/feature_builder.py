from pathlib import Path

import numpy as np
import soundfile as sf

from services.analyzer_service import analyze_text


def build_sample_features(sample_row: dict):
    audio_path = sample_row.get("audio_path")
    if not audio_path:
        raise ValueError("audio_path is missing in prepared sample row")

    file_path = Path(audio_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Prepared audio file was not found: {file_path}")

    info = sf.info(str(file_path))
    samples, sample_rate = sf.read(str(file_path), always_2d=False)
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim > 1:
        samples = np.mean(samples, axis=1)

    if samples.size == 0:
        samples = np.zeros((1,), dtype=np.float32)

    duration_seconds = round(info.frames / info.samplerate, 3) if info.samplerate else 0.0
    rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0

    text = sample_row.get("text", "")
    linguistic_items = analyze_text(text)
    token_count = len(linguistic_items)
    phoneme_count = sum(len(item.get("phonemes", [])) for item in linguistic_items)
    syllable_count = sum(len(item.get("syllables", [])) for item in linguistic_items)
    suffix_count = sum(len(item.get("suffixes", [])) for item in linguistic_items)

    return {
        "submission_id": int(sample_row.get("submission_id") or 0),
        "speaker_id": sample_row.get("speaker_id"),
        "telegram_user_id": sample_row.get("telegram_user_id"),
        "gender": sample_row.get("gender"),
        "text": text,
        "audio_path": str(file_path),
        "sample_rate": info.samplerate,
        "frames": info.frames,
        "duration_seconds": duration_seconds,
        "rms_amplitude": round(rms, 6),
        "peak_amplitude": round(peak, 6),
        "token_count": token_count,
        "phoneme_count": phoneme_count,
        "syllable_count": syllable_count,
        "suffix_count": suffix_count,
        "linguistic_items": linguistic_items,
    }

