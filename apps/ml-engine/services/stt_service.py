"""Sovereign offline Azerbaijani STT inference service (Whisper / Wav2Vec2).

Never calls any foreign cloud API. Looks for locally trained or quarantined
SafeTensors weights under artifacts/final-engines/stt/ or data/models/stt/.
"""

import io
import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from services.config import FINAL_ENGINES_DIR, ROOT_DIR
from services.metrics_service import observe_stt
from training.quarantine import enforce_offline_env, verify_local_model_dir
from tts.frontend import normalize_for_stt_eval

_MODEL_CACHE: dict[str, object] = {}


def resolve_stt_model_dir() -> Path | None:
    # Explicit override (systemd STT_MODEL_DIR) — lets the 1 GB server run the
    # lightweight dev model (artifacts/models/stt-base) while the trained
    # 926 MB weights stay at artifacts/models/stt for bigger hardware.
    env_dir = os.environ.get("STT_MODEL_DIR", "").strip()
    if env_dir:
        path = Path(env_dir)
        if path.exists() and any(path.rglob("*.safetensors")):
            return path
    candidates = [
        ROOT_DIR / "artifacts" / "models" / "stt",
        FINAL_ENGINES_DIR / "stt",
        ROOT_DIR / "apps" / "ml-engine" / "data" / "models" / "stt",
    ]
    for path in candidates:
        if path.exists() and any(path.rglob("*.safetensors")):
            return path
    return None


def _resample_16k(samples: np.ndarray, sr: int) -> np.ndarray:
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    if sr != 16000 and arr.size > 0:
        duration = arr.size / float(sr)
        target_len = max(1, int(round(duration * 16000)))
        arr = np.interp(
            np.linspace(0.0, 1.0, num=target_len, endpoint=False),
            np.linspace(0.0, 1.0, num=arr.size, endpoint=False),
            arr,
        ).astype(np.float32)
    return arr


def _load_stt_bundle(model_dir: Path):
    key = str(model_dir)
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]

    enforce_offline_env()
    verify_local_model_dir(model_dir)

    import torch
    from transformers import (
        AutoConfig,
        AutoProcessor,
        Wav2Vec2ForCTC,
        WhisperFeatureExtractor,
        WhisperForConditionalGeneration,
        WhisperProcessor,
        WhisperTokenizerFast,
    )

    cfg = AutoConfig.from_pretrained(str(model_dir), local_files_only=True)
    try:
        processor = AutoProcessor.from_pretrained(str(model_dir), local_files_only=True)
    except Exception:
        from types import SimpleNamespace
        feat = WhisperFeatureExtractor.from_pretrained(str(model_dir), local_files_only=True)
        tok = WhisperTokenizerFast(tokenizer_file=str(model_dir / "tokenizer.json"))
        processor = SimpleNamespace(feature_extractor=feat, tokenizer=tok, batch_decode=tok.batch_decode)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    if getattr(cfg, "model_type", "") == "whisper":
        model = WhisperForConditionalGeneration.from_pretrained(str(model_dir), local_files_only=True).to(device)
        arch = "whisper"
    else:
        model = Wav2Vec2ForCTC.from_pretrained(str(model_dir), local_files_only=True).to(device)
        arch = "wav2vec2"
    model.eval()
    bundle = {"model": model, "processor": processor, "arch": arch, "device": device}
    _MODEL_CACHE[key] = bundle
    return bundle


def transcribe_audio_bytes(data: bytes) -> dict:
    """Transcribe WAV/FLAC/OGG audio bytes using local sovereign PyTorch STT."""
    if not data:
        return {"status": "failed", "error": "empty audio"}

    model_dir = resolve_stt_model_dir()
    if model_dir is None:
        return {
            "status": "not_ready",
            "engine": "none",
            "error": (
                "No local quarantined/trained STT weights found under "
                "artifacts/final-engines/stt/ or apps/ml-engine/data/models/stt/."
            ),
        }

    try:
        import torch  # noqa: F401
    except ImportError:
        return {
            "status": "not_ready",
            "engine": "none",
            "error": "PyTorch runtime not installed (see apps/ml-engine/requirements-train.txt).",
        }

    started = time.time()
    samples, sr = sf.read(io.BytesIO(data), always_2d=False)
    audio_16k = _resample_16k(samples, sr)
    audio_s = len(audio_16k) / 16000.0 if len(audio_16k) else 0.0

    try:
        bundle = _load_stt_bundle(model_dir)
        model = bundle["model"]
        processor = bundle["processor"]
        device = bundle["device"]
        arch = bundle["arch"]
        engine_name = f"local-{arch}-az"

        with torch.no_grad():
            if arch == "whisper":
                inputs = processor.feature_extractor(audio_16k, sampling_rate=16000, return_tensors="pt")
                feats = inputs.input_features.to(device)
                gen_ids = model.generate(feats, language="azerbaijani", task="transcribe")
                raw_text = processor.tokenizer.batch_decode(gen_ids, skip_special_tokens=True)[0].strip()
            else:
                inputs = processor(audio_16k, sampling_rate=16000, return_tensors="pt")
                logits = model(inputs.input_values.to(device)).logits
                pred_ids = torch.argmax(logits, dim=-1)
                raw_text = processor.batch_decode(pred_ids)[0].strip()

        elapsed = time.time() - started
        observe_stt(engine_name, "ok", elapsed, audio_s)
        return {
            "status": "ok",
            "engine": engine_name,
            "text": raw_text,
            "normalized_text": normalize_for_stt_eval(raw_text),
            "duration_s": round(audio_s, 3),
            "rtf": round(elapsed / max(audio_s, 1e-6), 4),
        }
    except Exception as exc:
        elapsed = time.time() - started
        observe_stt("local-stt-az", "error", elapsed, audio_s)
        return {"status": "failed", "engine": "local-stt-az", "error": str(exc)[:400]}
