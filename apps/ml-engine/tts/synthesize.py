import os
import sys
import tempfile
import asyncio
import time
from pathlib import Path

import numpy as np
import soundfile as sf

try:
    import torch
except ImportError:
    torch = None

from pydub import AudioSegment
from services.config import FINAL_ENGINES_DIR, ROOT_DIR
from services.final_engine_service import get_final_gender_engine_state
from services.metrics_service import observe_tts
from services.profile_memory_service import (
    get_aggregated_gender_reference_audios,
)
from training.quarantine import enforce_offline_env, verify_local_model_dir
from nlp.phoneme import az_lower
from tts.frontend import normalize_az_text, split_tts_segments

_VITS_CACHE: dict[str, tuple[object, object]] = {}

# torch >= 2.16 dropped the public `torch.jit.script` (moved to torch.jit._script.script),
# which breaks transformers==4.46.3's VITS model (@torch.jit.script at modeling_vits.py:111).
if torch is not None and not hasattr(torch.jit, "script"):
    try:
        import torch.jit._script as _torch_jit_script

        if hasattr(_torch_jit_script, "script"):
            torch.jit.script = _torch_jit_script.script
    except Exception as shim_exc:
        print(f"Warning: torch.jit.script shim failed: {shim_exc}")

try:
    import transformers
    if not hasattr(transformers, "BeamSearchScorer"):
        from transformers.generation.beam_search import BeamSearchScorer
        transformers.BeamSearchScorer = BeamSearchScorer
        if hasattr(transformers, "__all__") and "BeamSearchScorer" not in transformers.__all__:
            transformers.__all__.append("BeamSearchScorer")
except Exception as patch_exc:
    print(f"Warning: transformers BeamSearchScorer patch failed: {patch_exc}")

# Try importing TTS
try:
    from TTS.api import TTS
    TTS_IMPORTED = True
except ImportError as e:
    print(f"Warning: TTS library not found. Falling back to Edge-TTS. Error: {e}")
    TTS_IMPORTED = False

# Global TTS model instance
xtts_model = None
_original_torch_load = torch.load if torch is not None else None
TTS_HOME_DIR = Path(__file__).resolve().parents[1] / "data" / "tts-home"
TTS_HOME_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TTS_HOME", str(TTS_HOME_DIR))

def inject_shared_ffmpeg_path():
    known_bin = Path(
        "C:/Users/ASUS/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-8.1-full_build-shared/bin"
    )
    try:
        if known_bin.exists():
            path_value = os.environ.get("PATH", "")
            known_str = str(known_bin)
            if known_str not in path_value:
                os.environ["PATH"] = known_str + os.pathsep + path_value
    except PermissionError as exc:
        print(f"Warning: could not inspect shared FFmpeg path: {exc}")


inject_shared_ffmpeg_path()

def load_xtts_model():
    global xtts_model
    if not TTS_IMPORTED or torch is None:
        return None
        
    if xtts_model is None:
        try:
            print("Loading XTTS v2 model... This might take a while on first run.")
            # Agree to license automatically
            os.environ["COQUI_TOS_AGREED"] = "1"
            prime_xtts_runtime()
            device = "cuda" if torch.cuda.is_available() else "cpu"
            # Using xtts_v2 which is multilingual
            xtts_model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
            print(f"XTTS model loaded successfully on {device}")
        except Exception as e:
            print(f"Failed to load XTTS model: {e}")
            xtts_model = None
    return xtts_model
def prime_xtts_runtime():
    patch_torch_load_for_xtts()
    try:
        from transformers.generation.utils import GenerationMixin
        from TTS.tts.layers.xtts.gpt_inference import GPT2InferenceModel
        if not hasattr(GPT2InferenceModel, "generate"):
            GPT2InferenceModel.generate = GenerationMixin.generate
        from TTS.tts.layers.xtts import stream_generator
        return stream_generator
    except Exception as exc:
        print(f"Warning: XTTS runtime priming failed: {exc}")
        return None


def patch_torch_load_for_xtts():
    if torch is None or getattr(torch.load, "_az_speech_xtts_patch", False):
        return

    def _patched_torch_load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _original_torch_load(*args, **kwargs)

    _patched_torch_load._az_speech_xtts_patch = True
    torch.load = _patched_torch_load

def resolve_profile_voice(profile_key, speaker_wav):
    engine_name = "xtts"
    if profile_key == "default_male":
        final_engine_state = get_final_gender_engine_state("male")
        if final_engine_state.get("status") == "ready":
            return final_engine_state.get("reference_paths", []), "final-male-xtts"
        return get_aggregated_gender_reference_audios("male"), engine_name
    if profile_key == "default_female":
        final_engine_state = get_final_gender_engine_state("female")
        if final_engine_state.get("status") == "ready":
            return final_engine_state.get("reference_paths", []), "final-female-xtts"
        return get_aggregated_gender_reference_audios("female"), engine_name
    return speaker_wav, engine_name


def _synthesize_with_xtts(text, speaker_wav=None, profile_key="default_female"):
    speaker_wav, selected_engine_name = resolve_profile_voice(profile_key, speaker_wav)

    if isinstance(speaker_wav, list):
        valid_references = [path for path in speaker_wav if path and os.path.exists(path)]
        speaker_wav = valid_references
        if not speaker_wav:
            print(f"No aggregated reference audio found for profile: {profile_key}")
            return None, "error"
    elif not speaker_wav or not os.path.exists(speaker_wav):
        print(f"No aggregated reference audio found for profile: {profile_key}")
        return None, "error"

    model = load_xtts_model()

    if model:
        try:
            xtts_engine_name = selected_engine_name or "xtts"
            print(f"Synthesizing with XTTS bridge: {xtts_engine_name} ...")
            if isinstance(speaker_wav, list):
                print(f"Using {len(speaker_wav)} aggregated reference samples for profile: {profile_key}")
            
            # Smart Chunking
            import re
            sentences = re.split(r'(?<=[.!?])\s+', text)
            
            combined_audio = AudioSegment.empty()
            
            for i, sentence in enumerate(sentences):
                sentence = sentence.strip()
                if len(sentence) < 2: continue
                
                print(f"Processing chunk {i+1}/{len(sentences)}: {sentence[:30]}...")
                
                tmp_sent = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
                tmp_sent.close()
                
                # Synthesize chunk
                model.tts_to_file(text=sentence, speaker_wav=speaker_wav, language="tr", file_path=tmp_sent.name)
                
                # Append
                segment = AudioSegment.from_wav(tmp_sent.name)
                combined_audio += segment
                combined_audio += AudioSegment.silent(duration=300) 
                
                try: os.remove(tmp_sent.name)
                except: pass
                
            final_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
            final_tmp.close()
            combined_audio.export(final_tmp.name, format="wav")
            
            return final_tmp.name, xtts_engine_name
            
        except Exception as e:
            print(f"XTTS Synthesis failed: {e}.")
            return None, "error"

    return None, "error"


EDGE_TTS_VOICES = {
    "male": "az-AZ-BabekNeural",
    "female": "az-AZ-BanuNeural",
}


def edge_tts_synthesize(text, gender="female"):
    import edge_tts

    voice = EDGE_TTS_VOICES.get(gender, EDGE_TTS_VOICES["female"])
    print(f"Synthesizing with Edge-TTS fallback: {voice} ...")

    mp3_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    mp3_tmp.close()
    wav_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    wav_tmp.close()

    async def _run():
        communicate = edge_tts.Communicate(text, voice)
        with open(mp3_tmp.name, "wb") as handle:
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    handle.write(chunk["data"])

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()

    try:
        audio = AudioSegment.from_file(mp3_tmp.name, format="mp3")
        audio.export(wav_tmp.name, format="wav")
    finally:
        try:
            os.remove(mp3_tmp.name)
        except OSError:
            pass

    return wav_tmp.name


def _resolve_local_vits_dir(gender: str) -> Path | None:
    candidates = [ 
        ROOT_DIR / "artifacts" / "models" / f"tts-{gender}" ,
        FINAL_ENGINES_DIR / gender / "vits" ,
        ROOT_DIR / "apps" / "ml-engine" / "data" / "models" / f"tts_{gender}",
    ]
    for path in candidates:
        if path.exists() and any(path.rglob("*.safetensors")):
            return path
    return None


# Prosody: the VITS/MMS tokenizer deletes punctuation, so we synthesise each
# clause on its own and splice in real silence so commas/periods/exclamations
# become audible pauses. A short tail pad prevents the final phoneme clipping.
_VITS_LEAD_PAD_MS = 20
_VITS_TAIL_PAD_MS = 90


def _vits_generate(tokenizer, model, device, clause: str):
    if isinstance(tokenizer, dict):
        ids = [0]
        for ch in clause:
            if ch in tokenizer:
                ids.extend([tokenizer[ch], 0])
        input_ids = torch.tensor([ids], dtype=torch.long).to(device)
        inputs = {"input_ids": input_ids, "attention_mask": torch.ones_like(input_ids)}
    else:
        inputs = tokenizer(clause, return_tensors="pt").to(device)
    with torch.no_grad():
        return model(**inputs).waveform[0].cpu().numpy()


def _allow_external_tts_fallback() -> bool:
    if os.environ.get("OFFLINE_ONLY", "false").strip().lower() in {"1", "true", "yes"}:
        return False
    return os.environ.get("ALLOW_EXTERNAL_TTS_FALLBACK", "true").strip().lower() in {"1", "true", "yes"}


def _require_model_manifest() -> bool:
    return os.environ.get("REQUIRE_MODEL_MANIFEST", "false").strip().lower() in {"1", "true", "yes"}


def _synthesize_with_local_vits(text: str, gender: str):
    if torch is None:
        return None, "none"
    model_dir = _resolve_local_vits_dir(gender)
    if model_dir is None:
        return None, "none"

    enforce_offline_env()
    verify_local_model_dir(model_dir, require_manifest=_require_model_manifest())
    key = str(model_dir)
    if key not in _VITS_CACHE: 
        import json 
        from transformers import AutoTokenizer, VitsModel 

        try:
            tokenizer = AutoTokenizer.from_pretrained(key, local_files_only=True)
        except Exception:
            vocab_path = model_dir / "vocab.json"
            if not vocab_path.exists():
                raise
            tokenizer = json.loads(vocab_path.read_text(encoding="utf-8"))
        model = VitsModel.from_pretrained(key, local_files_only=True)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = model.to(device).eval()
        _VITS_CACHE[key] = (tokenizer, model)

    tokenizer, model = _VITS_CACHE[key]
    device = next(model.parameters()).device
    sr = int(getattr(model.config, "sampling_rate", 16000) or 16000)

    # az_lower fixes Azerbaijani I->ı / İ->i which Python's str.lower() gets wrong.
    spoken = az_lower(text) or text
    vocab = tokenizer if isinstance(tokenizer, dict) else (tokenizer.get_vocab() if hasattr(tokenizer, "get_vocab") else {})
    if "," in vocab:
        segments = [(spoken, 0)]
    else:
        segments = split_tts_segments(spoken) or [(spoken, 0)]

    lead = np.zeros(int(sr * _VITS_LEAD_PAD_MS / 1000), dtype=np.float32)
    pieces: list[np.ndarray] = []
    for clause, pause_ms in segments:
        waveform = _vits_generate(tokenizer, model, device, clause)
        if waveform.size == 0:
            continue
        pieces.append(lead)
        pieces.append(waveform.astype(np.float32, copy=False))
        tail_ms = _VITS_TAIL_PAD_MS + int(pause_ms)
        if tail_ms > 0:
            pieces.append(np.zeros(int(sr * tail_ms / 1000), dtype=np.float32))

    if not pieces:
        return None, "none"
    waveform = np.concatenate(pieces)

    wav_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    wav_tmp.close()
    sf.write(wav_tmp.name, waveform, sr)
    return wav_tmp.name, f"local-vits-az-{gender}"


def _audio_duration_s(wav_path: str) -> float:
    try:
        info = sf.info(wav_path)
        return (info.frames / float(info.samplerate)) if info.samplerate else 0.0
    except Exception:
        return 0.0


def synthesize_voice(text, speaker_wav=None, profile_key="default_female"):
    if not text or not text.strip():
        return None, "error"

    spoken_text = normalize_az_text(text) or text.strip()
    gender = "male" if profile_key == "default_male" else "female"
    started = time.time()

    try:
        audio_file, engine_name = _synthesize_with_local_vits(spoken_text, gender)
        if audio_file:
            observe_tts(engine_name, "ok", time.time() - started, _audio_duration_s(audio_file))
            return audio_file, engine_name
    except Exception as exc:
        print(f"Local VITS path unavailable: {exc}")

    try:
        audio_file, engine_name = _synthesize_with_xtts(spoken_text, speaker_wav, profile_key)
        if audio_file:
            observe_tts(engine_name, "ok", time.time() - started, _audio_duration_s(audio_file))
            return audio_file, engine_name
    except Exception as exc:
        print(f"XTTS path unavailable: {exc}")

    if not _allow_external_tts_fallback():
        observe_tts("none", "error", time.time() - started, 0.0)
        return None, "offline-local-unavailable"

    try:
        audio_file = edge_tts_synthesize(spoken_text, gender)
        observe_tts("edge-tts-az", "ok", time.time() - started, _audio_duration_s(audio_file))
        return audio_file, "edge-tts-az"
    except Exception as exc:
        print(f"Edge-TTS fallback failed: {exc}")
        observe_tts("none", "error", time.time() - started, 0.0)
        return None, "error"
