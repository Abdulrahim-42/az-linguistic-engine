# AzLingo 1.0 — Google Colab GPU Training Guide

This guide explains in plain language how **AzLingo 1.0** turns your Telegram voice & YouTube corpus into your own **Azerbaijani STT (Speech-to-Text)** and **TTS (Text-to-Speech)** PyTorch models.

---

## 1. The Big Picture (How Everything Fits Together)

Your system splits work into two machines so neither runs out of memory:

1. **Oracle VM (`24/7`, 1 GB RAM) — Data Factory & Live API**
   - Telegram bot collects student/volunteer speech and ingests clean Azerbaijani YouTube audio.
   - Every audio clip is saved permanently in your private Telegram storage channel (`-1005832912899`), while metadata + verified text live in PostgreSQL.
   - Polars exports clean `train.parquet`, `val.parquet`, and `test.parquet` splits.
2. **Google Colab (`GPU`, 15–40 GB VRAM) — PyTorch Model Training**
   - Downloads only the verified `.wav` clips from Telegram using `storage_file_id`.
   - Fine-tunes real PyTorch neural networks (`Whisper` for STT, `VITS / MMS-TTS` for TTS) on GPU.
   - Produces your own saved model checkpoints (`artifacts/models/stt/` and `artifacts/models/tts/`) that no longer depend on Edge-TTS or paid APIs.

---

## 2. How Much Data You Need Before Training

| Model | Data Filter (`purpose`) | Minimum to Test Pipeline | Solid AzLingo 1.0 Quality | Notes |
|---|---|---|---|---|
| **Whisper STT** | All verified (`stt_only` + `tts_and_stt`) | ~30–60 minutes | **3–10+ hours** diverse speakers | YouTube multi-speaker news, interviews, audiobooks are great here |
| **VITS TTS (1 voice)** | Single clean voice (`tts_and_stt`, single gender) | ~20–30 minutes | **1–3+ hours** clean single narrator | Audiobooks / clear studio narrators only — avoid noisy multi-speaker clips |

Keep labeling more YouTube audiobooks and checking transcripts with **`Transkript Yoxla`** in the bot. Better transcripts = noticeably lower WER and cleaner pronunciation.

---

## 3. Step-by-Step Walkthrough

### Step 1 — Export Your Dataset Split in Telegram
1. Open your Telegram bot as `super_admin`.
2. Tap **`Colab Dataset Export`**.
3. The ML Engine runs Polars (`POST /dataset/export-parquet`) and writes `train.parquet`, `val.parquet`, and `test.parquet` under `artifacts/training-datasets/<version>/` on your Oracle VM.

Copy those 3 `.parquet` files to your laptop (or directly upload them to Google Drive / Colab):
```bash
scp myserver:~/az-linguistic-engine/artifacts/training-datasets/<version>/*.parquet ./
```

### Step 2 — Open the Colab Notebook with GPU Enabled
1. Upload or open `run/colab_train_azlingo.ipynb` in [Google Colab](https://colab.research.google.com/).
2. In Colab menu: **`Runtime` → `Change runtime type` → `T4 GPU`** (or `L4`/`A100` if available).
3. Add your `TELEGRAM_BOT_TOKEN` in Colab Secrets (the key icon in the left sidebar) or enter it securely when prompted. *(Never paste tokens directly into code cells or save them into git.)*

### Step 3 — Hydrate Audio + Inspect with Polars
- Upload `train.parquet`, `val.parquet`, `test.parquet` into Colab.
- Run the Polars inspection cell to verify total hours, genders, and `purpose` counts.
- Run the Telegram hydration cell: it downloads the verified `.wav` files by `storage_file_id` and updates `audio_path` in the Colab Parquet files.

### Step 4 — Train AzLingo STT (Whisper PyTorch)
- The STT cell downloads `openai/whisper-small` (`safetensors` weights) and runs `apps/ml-engine/training/train_stt.py`.
- Watch training & validation **WER (Word Error Rate)** drop across epochs.
- After training finishes, check `eval_report.json` and run the quick microphone/sample transcription test cell.

### Step 5 — Train AzLingo TTS (`finetune-hf-vits` on `facebook/mms-tts-azj`)
- **Why `finetune-hf-vits` instead of vanilla `transformers.VitsModel`?**
  HuggingFace `transformers` ships `VitsModel` for *inference only*. Real VITS training requires Monotonic Alignment Search (MAS), the posterior waveform encoder, and the HiFi-GAN discriminator — all implemented in HuggingFace's `finetune-hf-vits` trainer.
- Filter rows to one clean gender/speaker (`purpose == "tts_and_stt"`, e.g. `female` or `male` audiobook voice), convert `facebook/mms-tts-azj` as the initial checkpoint, and fine-tune on GPU.
- Play the generated Azerbaijani audio cell right inside Colab to verify pronunciation, stress, and naturalness.

### Step 6 — Export Your Trained AzLingo 1.0 Weights
- The final cell zips:
  - `azlingo-stt-v1/` (fine-tuned Whisper weights + tokenizer)
  - `azlingo-tts-female-v1/` or `azlingo-tts-male-v1/` (fine-tuned VITS weights)
- Download `azlingo-v1-weights.zip` (or save to Google Drive) and copy it into your inference server's `artifacts/models/` directory so `POST /stt` and `POST /tts` (`local-vits-az`) serve your own AzLingo 1.0 engine.

---

## 4. Security Reminder When Sharing Publicly

- ✅ Safe to share publicly: Python modules, `run/colab_train_azlingo.ipynb`, all `docs/*.md` files, and trained model architecture notes.
- ❌ Never share or commit: `.env`, `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, database passwords, or `pg_dump` files.
