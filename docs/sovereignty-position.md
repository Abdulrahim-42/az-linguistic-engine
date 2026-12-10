# AzLingo 1.0 Architecture & Model Ownership Position

> Clear guide for contributors, startup partners, and AIs working on AzLingo 1.0.
> Open code & documentation policy: source code, `.md` docs, and trained AzLingo model modules are shareable openly. ONLY `.env` secrets (bot tokens, DB passwords, API keys) stay private.

## 1. Core Goal (one sentence)

**AzLingo 1.0 replaces paid/foreign runtime TTS & STT APIs with our own fine-tuned Azerbaijani PyTorch models trained on our own corpus using cloud/Colab GPUs.**

## 2. The Three Software Categories

| Category | Examples | Verdict | Why |
|---|---|---|---|
| Python / ML stack | FastAPI, Polars, PyTorch, HuggingFace `transformers`, `finetune-hf-vits` | ✅ Core stack | Standard open-source ML tooling; contains zero runtime lock-in. |
| Open-weight pretrained seeds | `openai/whisper-small`, `facebook/wav2vec2-xls-r-300m`, `facebook/mms-tts-azj` | ✅ Approved base seeds | Standard startup ML practice: start from multilingual/AZ acoustic priors, fine-tune on AzLingo's corpus on Google Colab GPUs, save our own weights. |
| Hosted third-party speech APIs | Edge-TTS (`az-AZ-BabekNeural` / `BanuNeural`), ElevenLabs, OpenAI TTS | ⚠️ Dev fallback only | Edge-TTS bridges development while we collect data & train; AzLingo 1.0 production drops external speech APIs in favor of local PyTorch inference. |

## 3. Production Track Summary

| Track | Base Seed (Colab GPU) | Own Output | Runtime Target |
|---|---|---|---|
| **AzLingo STT** | `openai/whisper-small` or `wav2vec2-xls-r-300m` | Fine-tuned PyTorch checkpoint (`artifacts/models/stt/`) | `POST /stt` (`stt_service.py`) |
| **AzLingo TTS** | `facebook/mms-tts-azj` (`finetune-hf-vits` VITS) | Fine-tuned male/female PyTorch VITS (`local-vits-az`) | `POST /tts` (`tts/synthesize.py`) |
| **Frontend (AZ)** | Pure Python code | `tts/frontend.py` + `nlp/{phoneme,syllable,tokenizer}.py` | CPU (runs everywhere) |
| **Edge-TTS** | Microsoft Edge cloud | Temporary dev fallback | Removed from primary path once VITS passes listening check |

## 4. Model Integrity vs. Practical Engineering

- **Why fine-tune instead of random initialization:** Training VITS or Whisper from random weights needs ~10–50+ hours per voice/task. Starting from open pretrained checkpoints (`mms-tts-azj`, `whisper-small`) lets AzLingo 1.0 produce working Azerbaijani models with **1–5 hours** of clean verified speech, then scale further as data grows.
- **Safety hygiene (lightweight, non-blocking):** Prefer `safetensors` checkpoints, record `sha256` + dataset version in model metadata, and keep `.env` secrets out of notebooks, logs, and git commits. Offline quarantine env vars (`HF_HUB_OFFLINE=1` etc.) remain supported in `training/quarantine.py` as optional inference flags, never as blockers against Colab or open development.

## 5. Gemini API Role (Data Labeling Helper)

| Key | Value |
|---|---|
| Service | Google Gemini API (`GEMINI_API_KEY` in `.env`) |
| Purpose | Generate candidate Azerbaijani transcripts & initial video speaker-gender hints |
| Ground truth rule | Candidate text starts as `unverified_gemini` and becomes training data only after human verification (`Transkript Yoxla` or admin review) |
| Resilience | Non-blocking fallback chain (`gemini_service.py`); audio ingestion and Telegram storage work even if Gemini quota hits 429 |

## 6. Rules for Contributors & AIs

1. **Public-ready docs & code, private secrets:** Write `.md` docs, architecture guides, and module code cleanly for open sharing; never commit `.env`, API keys, tokens, DB dumps, or raw personal audio.
2. **Real PyTorch only:** Never simulate or stub training metrics. All real STT/TTS model training runs on Colab/GPU (`run/colab_train_azlingo.ipynb`, `training/train_stt.py`).
3. **Human-readable explanations:** Explain architecture choices in plain engineering terms (corpus -> Parquet -> Colab PyTorch weights -> Oracle server inference).
4. **Honest status labeling:** Clearly distinguish `Edge-TTS fallback` from trained `AzLingo 1.0` PyTorch weights until VITS checkpoints are deployed on the server.
