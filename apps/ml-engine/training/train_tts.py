"""Real PyTorch Azerbaijani TTS Fine-Tuner (VITS / MMS-TTS family).

Reads Polars-exported Parquet splits (filtering clean single-speaker / gender
samples), enforces the §6 quarantine gate on the seed VITS model, normalizes
text via tts.frontend.normalize_az_text(), and saves SafeTensors weights.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
import soundfile as sf

from training.quarantine import enforce_offline_env, stamp_quarantine_manifest, verify_local_model_dir
from tts.frontend import normalize_az_text


def load_tts_records(parquet_path: str | Path, gender: str | None = None) -> list[dict]:
    df = pl.read_parquet(parquet_path)
    if gender:
        df = df.filter(pl.col("gender") == gender.strip().lower())
    # Prefer tts_eligible rows when available, else allow verified single-gender rows
    tts_only = df.filter(pl.col("tts_eligible")) if "tts_eligible" in df.columns else df
    target_df = tts_only if not tts_only.is_empty() else df
    rows = []
    for row in target_df.iter_rows(named=True):
        audio_path = row.get("audio_path") or ""
        text = normalize_az_text(row.get("normalized_text") or row.get("text") or "")
        if audio_path and text and Path(audio_path).exists():
            rows.append({"sample_id": row.get("sample_id"), "audio_path": audio_path, "text": text})
    return rows


def _resample_linear(arr: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    if src_sr == dst_sr or arr.size == 0:
        return arr.astype(np.float32, copy=False)
    duration = arr.size / float(src_sr)
    target_len = max(1, int(round(duration * dst_sr)))
    return np.interp(
        np.linspace(0.0, 1.0, num=target_len, endpoint=False),
        np.linspace(0.0, 1.0, num=arr.size, endpoint=False),
        arr,
    ).astype(np.float32)


def train_tts(
    *,
    dataset_dir: str | Path,
    model_dir: str | Path,
    output_dir: str | Path,
    gender: str = "female",
    epochs: int = 20,
    batch_size: int = 4,
    learning_rate: float = 2e-5,
    allow_decoder_only: bool = False,
) -> dict:
    """Fine-tune a VITS / MMS-TTS-AZ model offline on clean Azerbaijani speech.

    IMPORTANT (verified against transformers VitsModel):
    Standard transformers.VitsModel.forward() is inference-only (`labels` raises
    NotImplementedError, `torch.ceil` blocks duration gradients, and there is no
    posterior encoder + Monotonic Alignment Search). For full S3 VITS training
    on GPU, use a MAS+posterior+discriminator trainer (e.g. finetune-hf-vits).
    Pass allow_decoder_only=True only for experimental flow/decoder adaptation.
    """
    if not allow_decoder_only:
        raise NotImplementedError(
            "transformers.VitsModel.forward() does not support full VITS alignment training "
            "(no posterior encoder / MAS, and torch.ceil blocks duration gradients). "
            "Use a full VITS+MAS trainer (e.g. finetune-hf-vits) for S3 training, or pass "
            "--allow-decoder-only for experimental decoder/flow adaptation."
        )
    enforce_offline_env()
    quarantine_info = verify_local_model_dir(model_dir)

    try:
        import torch
        import torch.nn.functional as F
        from torch.utils.data import DataLoader, Dataset
        from transformers import AutoTokenizer, VitsModel
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch training dependencies not installed. Install apps/ml-engine/requirements-train.txt "
            f"on your GPU/training environment first ({exc})."
        ) from exc

    ds_root = Path(dataset_dir)
    train_rows = load_tts_records(ds_root / "train.parquet", gender=gender)
    if not train_rows:
        raise ValueError(f"No local {gender} TTS audio files found in {ds_root / 'train.parquet'}.")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
    model = VitsModel.from_pretrained(str(model_dir), local_files_only=True).to(device)
    target_sr = int(getattr(model.config, "sampling_rate", 16000) or 16000)

    class _TTSDataset(Dataset):
        def __init__(self, items):
            self.items = items

        def __len__(self):
            return len(self.items)

        def __getitem__(self, idx):
            item = self.items[idx]
            samples, sr = sf.read(item["audio_path"], always_2d=False)
            arr = np.asarray(samples, dtype=np.float32)
            if arr.ndim > 1:
                arr = np.mean(arr, axis=1)
            arr = _resample_linear(arr, sr, target_sr)
            return item["text"], torch.from_numpy(arr)

    def _collate(batch):
        texts, wavs = zip(*batch)
        tok = tokenizer(list(texts), return_tensors="pt", padding=True)
        max_len = max(w.numel() for w in wavs)
        padded = torch.zeros((len(wavs), max_len), dtype=torch.float32)
        lengths = torch.tensor([w.numel() for w in wavs], dtype=torch.long)
        for idx, wav in enumerate(wavs):
            padded[idx, : wav.numel()] = wav
        return tok["input_ids"], tok["attention_mask"], padded, lengths

    def _multires_stft_loss(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        loss = pred.new_tensor(0.0)
        for n_fft, hop in ((512, 128), (1024, 256)):
            if pred.size(-1) < n_fft:
                continue
            win = torch.hann_window(n_fft, device=pred.device)
            p_spec = torch.stft(pred, n_fft, hop_length=hop, window=win, return_complex=True).abs()
            t_spec = torch.stft(target, n_fft, hop_length=hop, window=win, return_complex=True).abs()
            loss = loss + F.l1_loss(torch.log(p_spec + 1e-5), torch.log(t_spec + 1e-5))
        return loss + F.l1_loss(pred, target)

    loader = DataLoader(_TTSDataset(train_rows), batch_size=batch_size, shuffle=True, collate_fn=_collate)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, betas=(0.8, 0.99))

    out_path = Path(output_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    started = time.time()
    history = []

    model.train()
    for epoch in range(1, epochs + 1):
        epoch_loss = 0.0
        steps = 0
        for input_ids, attention_mask, target_wav, _ in loader:
            input_ids = input_ids.to(device)
            attention_mask = attention_mask.to(device)
            target_wav = target_wav.to(device)

            optimizer.zero_grad()
            out = model(input_ids=input_ids, attention_mask=attention_mask)
            pred_wav = out.waveform
            common_len = min(pred_wav.size(-1), target_wav.size(-1))
            if common_len < 512:
                continue
            loss = _multires_stft_loss(pred_wav[:, :common_len], target_wav[:, :common_len])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()

            epoch_loss += float(loss.detach().cpu())
            steps += 1
        avg_loss = round(epoch_loss / max(steps, 1), 4)
        history.append({"epoch": epoch, "loss": avg_loss, "steps": steps})

    model.save_pretrained(str(out_path), safe_serialization=True)
    tokenizer.save_pretrained(str(out_path))
    stamp_quarantine_manifest(out_path, source_name=f"az-tts-vits-{gender}", license_name="sovereign-own-weights")

    report = {
        "status": "completed",
        "gender": gender,
        "device": device,
        "train_samples": len(train_rows),
        "epochs": epochs,
        "elapsed_seconds": round(time.time() - started, 2),
        "seed_quarantine": quarantine_info,
        "history": history,
        "final_loss": history[-1]["loss"] if history else None,
        "output_dir": str(out_path),
    }
    (out_path / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Offline sovereign PyTorch VITS/MMS-TTS fine-tuning")
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gender", default="female", choices=["male", "female"])
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument(
        "--allow-decoder-only",
        action="store_true",
        help="Experimental only: VitsModel.forward() lacks MAS/posterior encoder.",
    )
    args = parser.parse_args()
    res = train_tts(
        dataset_dir=args.dataset_dir,
        model_dir=args.model_dir,
        output_dir=args.output_dir,
        gender=args.gender,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
        allow_decoder_only=args.allow_decoder_only,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
