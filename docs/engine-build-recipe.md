# Engine Build Recipe — AzLingo 1.0 (Azerbaijani STT + TTS)

> Practical roadmap from data collection to trained AzLingo 1.0 PyTorch weights.
> Runtime server: 24/7 Oracle VM (`myserver`) runs collection + Telegram storage + Polars export (`CPU`, 1 GB RAM + 2 GB swap). GPU training runs on Google Colab.

---

## 1. Targets (AzLingo 1.0 Production KPIs)

| KPI | Target | Notes |
|---|---|---|
| TTS naturalness | MOS ≥ 4.0 / 5 (listening test) | Target for `local-vits-az` |
| TTS speed | RTF < 0.2 on CPU/GPU | FastAPI `POST /tts` |
| TTS voices | Clean male & female voices | Replace Edge-TTS fallback |
| STT read speech | WER < 8% | Target for fine-tuned Whisper |
| STT spontaneous speech | WER < 20% | Everyday / YouTube speech |
| Ownership | Own fine-tuned PyTorch weights | No paid external speech API in production |

**Model Architectures:**

| Track | Base Seed (Colab GPU) | Custom Layer |
|---|---|---|
| **TTS** | `facebook/mms-tts-azj` (`finetune-hf-vits`, VITS architecture) | `tts/frontend.py` normalizer + `nlp/` G2P + fine-tuned acoustic/vocoder weights |
| **STT** | `openai/whisper-small` (or `facebook/wav2vec2-xls-r-300m`) | `training/train_stt.py` fine-tuned on verified AzLingo Parquet splits |

---

## 2. Current Build Status

```
Bot + FastAPI + Postgres + Telegram Storage ... ✅ Live on Oracle VM
AZ Text Normalizer + Phoneme Frontend ......... ✅ tts/frontend.py + nlp/
Polars Parquet Dataset Exporter ............... ✅ POST /dataset/export-parquet + Telegram button
Prometheus Metrics (/metrics) ................. ✅ CPU, RAM, RTF, corpus gauges
Verified Speech Corpus ........................ 🔶 Growing (target: 2–5h+ per track)
Colab GPU Training (Whisper STT + VITS TTS) ... ⬜ Ready to run: run/colab_train_azlingo.ipynb
```

---

## 3. Step-by-Step Build Sequence

| Stage | Action | Gate / Output |
|---|---|---|
| **S0 ✅** | AZ Frontend: `tts/frontend.py` (numbers, AZN, dates, ordinals, time) + `nlp/` vowel/case fixes | 155/155 prompts normalized cleanly |
| **S1 ✅** | 24/7 Collection + YouTube ingest + Telegram channel storage (`-1005832912899`) + human verification (`Transkript Yoxla`) | Continuous clean audio + verified transcripts |
| **S2 🔶** | Scale verified corpus: target **2–5 hours** verified STT pairs and **1–3 hours** clean single-speaker TTS (`tts_and_stt`) per voice; click `Colab Dataset Export` in Telegram | `train.parquet` / `val.parquet` / `test.parquet` exported |
| **S3 ⬜** | Open `run/colab_train_azlingo.ipynb` in Google Colab (T4/L4/A100 GPU) → hydrate audio from Telegram → fine-tune **Whisper STT** + **VITS TTS (`mms-tts-azj`)** | Saved weights in `artifacts/models/{stt,tts}/`, WER & audio check pass |
| **S4 ⬜** | Deploy AzLingo 1.0 weights back to server (`POST /stt` + `local-vits-az` in `tts/synthesize.py`), monitor RTF/RAM via `/metrics` | Live AzLingo 1.0 STT + TTS serving real users |

---

## 4. What We Explicitly Avoid

- ❌ Fake training jobs or simulated metrics (removed from the codebase)
- ❌ Heavy PyTorch/CUDA downloads inside the 1 GB RAM Oracle VM (keep runtime lean; train on Colab GPU)
- ❌ Training TTS on noisy multi-speaker clips (`stt_only` stays for STT; `tts_and_stt` single-narrator clean speech goes to TTS)
- ❌ Committing `.env` secrets, bot tokens, or personal user audio to git

---

## 5. Definition of AzLingo 1.0 Release

1. Fine-tuned Whisper STT checkpoint live behind `POST /stt` with measured test WER
2. Fine-tuned VITS TTS checkpoint(s) (`local-vits-az`) serving `POST /tts` without relying on Edge-TTS
3. Public documentation (`docs/colab-training-guide.md`, `README.md`) & open codebase cleanly separated from `.env` secrets
