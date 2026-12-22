"""Real PyTorch Azerbaijani STT Fine-Tuner (Whisper / Wav2Vec2).

Reads Polars-exported Parquet splits (train.parquet / val.parquet), verifies the
seed model through the §6 quarantine gate (offline + safetensors + sha256), and
runs mixed-precision PyTorch training with WER/CER evaluation.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
import soundfile as sf

from training.quarantine import enforce_offline_env, stamp_quarantine_manifest, verify_local_model_dir
from tts.frontend import normalize_for_stt_eval


def _load_audio_16k(path: str, target_sr: int = 16000) -> np.ndarray:
    samples, sr = sf.read(path, always_2d=False)
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    if sr != target_sr and arr.size > 0:
        duration = arr.size / float(sr)
        target_len = max(1, int(round(duration * target_sr)))
        arr = np.interp(
            np.linspace(0.0, 1.0, num=target_len, endpoint=False),
            np.linspace(0.0, 1.0, num=arr.size, endpoint=False),
            arr,
        ).astype(np.float32)
    return arr


def load_stt_records(parquet_path: str | Path) -> list[dict]:
    """Read a Parquet split with Polars and keep rows whose audio file exists locally."""
    df = pl.read_parquet(parquet_path)
    records = []
    for row in df.iter_rows(named=True):
        audio_path = row.get("audio_path") or ""
        text = (row.get("normalized_text") or row.get("text") or "").strip()
        if audio_path and text and Path(audio_path).exists():
            records.append(
                {
                    "sample_id": row.get("sample_id"),
                    "audio_path": audio_path,
                    "text": text,
                }
            )
    return records


def train_stt(
    *,
    dataset_dir: str | Path,
    model_dir: str | Path,
    output_dir: str | Path,
    arch: str = "whisper",
    epochs: int = 5,
    batch_size: int = 8,
    learning_rate: float = 1e-5,
) -> dict:
    """Fine-tune Whisper or Wav2Vec2 offline on verified Azerbaijani pairs."""
    enforce_offline_env()
    quarantine_info = verify_local_model_dir(model_dir)

    try:
        import jiwer
        import torch
        from datasets import Dataset
        from transformers import (
            AutoProcessor,
            Seq2SeqTrainer,
            Seq2SeqTrainingArguments,
            Trainer,
            TrainingArguments,
            Wav2Vec2ForCTC,
            WhisperForConditionalGeneration,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch training dependencies not installed. Install apps/ml-engine/requirements-train.txt "
            f"on your GPU/training environment first ({exc})."
        ) from exc

    ds_root = Path(dataset_dir)
    train_rows = load_stt_records(ds_root / "train.parquet")
    val_rows = load_stt_records(ds_root / "val.parquet")
    if not train_rows:
        raise ValueError(f"No local audio files found in {ds_root / 'train.parquet'}. Hydrate corpus first.")

    out_path = Path(output_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    use_fp16 = device == "cuda"

    processor = AutoProcessor.from_pretrained(str(model_dir), local_files_only=True)
    train_ds = Dataset.from_list(train_rows)
    val_ds = Dataset.from_list(val_rows or train_rows[: max(1, len(train_rows) // 10)])

    started = time.time()
    if arch == "whisper":
        try:
            model = WhisperForConditionalGeneration.from_pretrained(
                str(model_dir), local_files_only=True, use_kernels=False
            )
        except TypeError:
            model = WhisperForConditionalGeneration.from_pretrained(
                str(model_dir), local_files_only=True
            )
        model.generation_config.language = "azerbaijani"
        model.generation_config.task = "transcribe"
        model.generation_config.forced_decoder_ids = None

        def _prep_whisper(batch):
            audio_arrays = [_load_audio_16k(p) for p in batch["audio_path"]]
            feats = processor.feature_extractor(audio_arrays, sampling_rate=16000).input_features
            labels = processor.tokenizer(batch["text"]).input_ids
            return {"input_features": feats, "labels": labels}

        train_ds = train_ds.with_transform(_prep_whisper)
        val_ds = val_ds.with_transform(_prep_whisper)

        def _whisper_collator(features):
            feats = [{"input_features": f["input_features"]} for f in features]
            batch = processor.feature_extractor.pad(feats, return_tensors="pt")
            lbls = [{"input_ids": f["labels"]} for f in features]
            lbl_batch = processor.tokenizer.pad(lbls, return_tensors="pt")
            labels = lbl_batch["input_ids"].masked_fill(lbl_batch.attention_mask.ne(1), -100)
            batch["labels"] = labels
            return batch

        def _compute_metrics(pred):
            pred_ids = pred.predictions
            label_ids = np.where(pred.label_ids != -100, pred.label_ids, processor.tokenizer.pad_token_id)
            pred_str = [normalize_for_stt_eval(s) for s in processor.tokenizer.batch_decode(pred_ids, skip_special_tokens=True)]
            ref_str = [normalize_for_stt_eval(s) for s in processor.tokenizer.batch_decode(label_ids, skip_special_tokens=True)]
            return {"wer": jiwer.wer(ref_str, pred_str), "cer": jiwer.cer(ref_str, pred_str)}

        args = Seq2SeqTrainingArguments(
            output_dir=str(out_path / "checkpoints"),
            per_device_train_batch_size=batch_size,
            per_device_eval_batch_size=batch_size,
            learning_rate=learning_rate,
            num_train_epochs=epochs,
            fp16=use_fp16,
            predict_with_generate=True,
            remove_unused_columns=False,
            eval_strategy="epoch",
            save_strategy="epoch",
            load_best_model_at_end=True,
            metric_for_best_model="wer",
            greater_is_better=False,
            report_to=[],
        )
        trainer = Seq2SeqTrainer(
            model=model,
            args=args,
            train_dataset=train_ds,
            eval_dataset=val_ds,
            data_collator=_whisper_collator,
            compute_metrics=_compute_metrics,
        )
    elif arch == "wav2vec2":
        model = Wav2Vec2ForCTC.from_pretrained(
            str(model_dir),
            local_files_only=True,
            use_kernels=False,
            ctc_loss_reduction="mean",
            pad_token_id=processor.tokenizer.pad_token_id,
        )
        model.freeze_feature_encoder()

        def _prep_w2v(batch):
            audio_arrays = [_load_audio_16k(p) for p in batch["audio_path"]]
            inputs = processor(audio_arrays, sampling_rate=16000)
            labels = processor.tokenizer(batch["text"]).input_ids
            return {"input_values": inputs.input_values, "labels": labels}

        train_ds = train_ds.with_transform(_prep_w2v)
        val_ds = val_ds.with_transform(_prep_w2v)

        def _ctc_collator(features):
            inp = [{"input_values": f["input_values"]} for f in features]
            lbl = [{"input_ids": f["labels"]} for f in features]
            batch = processor.pad(inp, padding=True, return_tensors="pt")
            lbl_batch = processor.tokenizer.pad(lbl, padding=True, return_tensors="pt")
            batch["labels"] = lbl_batch["input_ids"].masked_fill(lbl_batch.attention_mask.ne(1), -100)
            return batch

        def _compute_metrics(pred):
            pred_ids = np.argmax(pred.predictions, axis=-1)
            label_ids = np.where(pred.label_ids != -100, pred.label_ids, processor.tokenizer.pad_token_id)
            pred_str = [normalize_for_stt_eval(s) for s in processor.batch_decode(pred_ids)]
            ref_str = [normalize_for_stt_eval(s) for s in processor.batch_decode(label_ids, group_tokens=False)]
            return {"wer": jiwer.wer(ref_str, pred_str), "cer": jiwer.cer(ref_str, pred_str)}

        args = TrainingArguments(
            output_dir=str(out_path / "checkpoints"),
            per_device_train_batch_size=batch_size,
            per_device_eval_batch_size=batch_size,
            learning_rate=learning_rate,
            num_train_epochs=epochs,
            fp16=use_fp16,
            remove_unused_columns=False,
            eval_strategy="epoch",
            save_strategy="epoch",
            load_best_model_at_end=True,
            metric_for_best_model="wer",
            greater_is_better=False,
            report_to=[],
        )
        trainer = Trainer(
            model=model,
            args=args,
            train_dataset=train_ds,
            eval_dataset=val_ds,
            data_collator=_ctc_collator,
            compute_metrics=_compute_metrics,
        )
    else:
        raise ValueError(f"Unsupported STT arch '{arch}'. Use 'whisper' or 'wav2vec2'.")

    trainer.train()
    eval_metrics = trainer.evaluate()
    model.save_pretrained(str(out_path), safe_serialization=True)
    processor.save_pretrained(str(out_path))
    stamp_quarantine_manifest(out_path, source_name=f"az-stt-{arch}", license_name="sovereign-own-weights")

    report = {
        "status": "completed",
        "arch": arch,
        "device": device,
        "train_samples": len(train_rows),
        "val_samples": len(val_rows),
        "elapsed_seconds": round(time.time() - started, 2),
        "seed_quarantine": quarantine_info,
        "eval_metrics": eval_metrics,
        "output_dir": str(out_path),
    }
    (out_path / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Offline sovereign PyTorch STT fine-tuning")
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--arch", default="whisper", choices=["whisper", "wav2vec2"])
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=1e-5)
    args = parser.parse_args()
    res = train_stt(
        dataset_dir=args.dataset_dir,
        model_dir=args.model_dir,
        output_dir=args.output_dir,
        arch=args.arch,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
