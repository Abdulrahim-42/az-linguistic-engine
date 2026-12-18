"""Clean echo/reverb and background noise locally without VoiceFixer 'bzz' artifacts.

Pipeline:
1. ffmpeg: convert any audio/video to 24kHz mono WAV + highpass=f=75 rumble filter
2. nara_wpe: statistical WPE dereverberation (removes room echo without vocoder buzz)
3. noisereduce: gentle stationary noise cleanup (prop_decrease=0.65)
4. ffmpeg: loudnorm=I=-16:TP=-1.5:LRA=11

Usage:
  ./apps/ml-engine/.venv312/bin/python run/enhance_audio.py run/quran_sample.wav -o run/quran_sample_clean.wav
"""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import noisereduce as nr
import numpy as np
import soundfile as sf
from nara_wpe.utils import istft, stft
from nara_wpe.wpe import wpe


def enhance_audio(
    input_path: Path,
    output_path: Path,
    *,
    taps: int = 10,
    delay: int = 3,
    iterations: int = 3,
    prop_decrease: float = 0.65,
    chunk_seconds: int = 60,
) -> Path:
    """Dereverb, denoise, and loudness-normalize an audio/video file in chunks."""
    ffmpeg_bin = shutil.which("ffmpeg") or str(Path.home() / ".local" / "bin" / "ffmpeg")
    if not ffmpeg_bin or not Path(ffmpeg_bin).exists():
        raise FileNotFoundError("ffmpeg not found in PATH or ~/.local/bin/ffmpeg")

    input_path = input_path.expanduser().resolve()
    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="az_enhance_") as td:
        td_path = Path(td)
        wav_24k = td_path / "input_24k.wav"
        cleaned_wav = td_path / "cleaned.wav"

        subprocess.run(
            [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(input_path), "-vn",
                "-af", "highpass=f=75", "-ar", "24000", "-ac", "1",
                str(wav_24k),
            ],
            check=True,
        )

        audio, sr = sf.read(str(wav_24k), dtype="float32")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)

        chunk_len = max(1, chunk_seconds) * sr
        out_chunks: list[np.ndarray] = []
        total_chunks = max(1, (len(audio) + chunk_len - 1) // chunk_len)

        for idx, start in enumerate(range(0, len(audio), chunk_len), 1):
            chunk = audio[start : start + chunk_len]
            if len(chunk) < sr:
                out_chunks.append(chunk)
                continue
            y = np.expand_dims(chunk, axis=0)
            Y = stft(y, size=512, shift=128)      # (channels, frames, freq)
            Y_wpe = np.transpose(Y, (2, 0, 1))    # (freq, channels, frames)
            Z_wpe = wpe(Y_wpe, taps=taps, delay=delay, iterations=iterations)
            Z_istft = np.transpose(Z_wpe, (1, 2, 0))  # (channels, frames, freq)
            derev = istft(Z_istft, size=512, shift=128).reshape(-1)[: len(chunk)]

            cleaned = nr.reduce_noise(
                y=derev, sr=sr, prop_decrease=prop_decrease, stationary=True
            )
            out_chunks.append(cleaned.astype(np.float32))
            if total_chunks > 1 and (idx % 10 == 0 or idx == total_chunks):
                print(f"Processed chunk {idx}/{total_chunks}")

        result = np.concatenate(out_chunks) if out_chunks else audio
        sf.write(str(cleaned_wav), result, sr)

        subprocess.run(
            [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(cleaned_wav),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "24000", "-ac", "1",
                str(output_path),
            ],
            check=True,
        )

    return output_path


def main():
    parser = argparse.ArgumentParser(description="Clean echo & noise locally (zero VoiceFixer bzz)")
    parser.add_argument("input", type=Path, help="Input audio/video file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output WAV path")
    parser.add_argument("--taps", type=int, default=10, help="WPE filter taps (try 15 for heavy echo)")
    parser.add_argument("--iterations", type=int, default=3, help="WPE iterations (try 5 for heavy echo)")
    parser.add_argument("--prop-decrease", type=float, default=0.65, help="Noise reduction strength 0.0-1.0")
    args = parser.parse_args()

    out = args.output or args.input.with_name(f"{args.input.stem}_clean.wav")
    final_path = enhance_audio(
        args.input,
        out,
        taps=args.taps,
        iterations=args.iterations,
        prop_decrease=args.prop_decrease,
    )
    print("Saved cleaned audio:", final_path)


if __name__ == "__main__":
    main()
