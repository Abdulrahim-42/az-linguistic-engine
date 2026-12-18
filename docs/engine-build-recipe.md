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
Speaker Diarization (voice separation) ........ ⬜ Planned — Colab GPU, pyannote.audio (§7)
```

---

## 3. Step-by-Step Build Sequence

| Stage | Action | Gate / Output |
|---|---|---|
| **S0 ✅** | AZ Frontend: `tts/frontend.py` (numbers, AZN, dates, ordinals, time) + `nlp/` vowel/case fixes | 155/155 prompts normalized cleanly |
| **S1 ✅** | 24/7 Collection + YouTube ingest + Telegram channel storage (`-1005832912899`) + human verification (`Transkript Yoxla`) | Continuous clean audio + verified transcripts |
| **S2 🔶** | Scale verified corpus: target **2–5 hours** verified STT pairs and **1–3 hours** clean single-speaker TTS (`tts_and_stt`) per voice; click `Colab Dataset Export` in Telegram | `train.parquet` / `val.parquet` / `test.parquet` exported |
| **S3 ✅** | Trained **Whisper STT** (`artifacts/models/stt/`) + **VITS Female TTS** (`artifacts/models/tts-female/`) on Colab T4 GPU via `run/colab_train_azlingo.ipynb` | Saved `.safetensors` weights + live playback verified (Male VITS next) |
| **S4 🔶** | Docker PyTorch + Prometheus + Grafana stack live locally (`POST /stt` `local-whisper-az` + `POST /tts` `local-vits-az-female`); 24/7 cloud server pending | Full stack running locally; scale data & deploy to ≥4–8 GB server |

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

---

## 6. Scaling Plans (5–10h Videos & Replacing Gemini Limits)

1. **Unlimited Long-Form Ingestion:** Remove or raise the `max_segments=150` cap (`max_segments=0`) with `prune_local=True` so 5–10 hour audiobooks split completely via streaming 5-min `ffmpeg` chunks without filling the 45 GB VM disk.
2. **GPU Batch Transcription (`faster-whisper` / AzLingo STT):** For 1,000–3,000+ segments, bypass Gemini free-tier RPM/RPD limits by batch-transcribing hydrated Telegram `.wav` clips on Google Colab GPU (`~5–10 min` per 1,000 clips) and importing transcripts back into `provenance_*.json`.
3. **Automated Source Discovery:** Add a daily `systemd` timer watching curated Azerbaijani audiobook channels/playlists (`expand_source_urls()`), skipping already-ingested `video_id`s.
4. **Optional Vocal Isolation (GPU only):** For music-backed sources, run `demucs` vocal separation on Colab GPU rather than the 1 GB Oracle VM (which filters noisy/music clips via `webrtcvad` + spectral flatness).

---

## 7. Planned Stage: Speaker Diarization (Colab GPU)

**Goal:** answer *"who spoke when"* in each clip so **TTS trains on one clean voice per model** while **STT keeps every speaker**.

| Track | Data it uses | Routing rule |
|---|---|---|
| **TTS** | single-speaker chunks only | keep only clips where diarization labels **exactly one speaker** (+ single gender, clean) → per-voice VITS |
| **STT** | the full mix | keep **all** segments — multi-speaker + accent variety → lower WER |

**Why:** today voice separation is **manual per video**. Each ingested video carries a `purpose` tag (default `stt_only` in `ingest_url`, set via `set_video_purpose()`):
- `tts_and_stt` = single clean narrator → usable for TTS
- `stt_only`   = multi-speaker → STT only, excluded from TTS

Diarization automates this: it can **harvest clean single-speaker chunks out of multi-speaker** news/interview audio — the fastest path to more TTS data, especially the currently-missing **male** voice (only 135 clips).

**Tool (Colab GPU only — too heavy for the 1 GB / 2 CPU Oracle VM):**
- `pyannote.audio` model `pyannote/speaker-diarization-3.1` (needs a HuggingFace token + accepting model terms).
- Runs as a Colab notebook stage **after audio hydration**, over the same hydrated clips the QC/STT/TTS stages use.
- **Output:** per-clip speaker turns (`start`, `end`, `speaker`).
- **Routing:** clip with 1 speaker → candidate `tts_and_stt`; anything multi-speaker → `stt_only`.

**Status:** ⬜ **Planned — not implemented.** No diarization code exists yet; this section only records the design so it is not forgotten.

---

## 8. Data Strategy — Sovereignty, STT vs TTS, Per-Voice Profiles

### 8.1 Sovereignty rule (where a model *starts* matters, not where the audio came from)

- **Sovereignty = the model's starting weights.** Data source (YouTube, Gemini) is a *separate* concern (rights + quality).
- ❌ Fine-tuning from `facebook/mms-tts-azj` bakes **Meta weights** into the model → **not sovereign** + `CC-BY-NC-4.0` (**non-commercial, cannot sell**).
- ✅ Sovereign path = **train VITS from scratch** (random init) on **our own audio** → only our weights, free to sell.
- ⚠️ Any model already built from the MMS seed (e.g. `tts-female`) stays **non-sovereign** until retrained from scratch.

### 8.2 STT vs TTS want opposite data

| Track | Speakers used | Why |
|---|---|---|
| **STT** | **Mix everything** — men, women, accents, ages | Diversity lowers WER; a recognizer must understand *everyone* |
| **TTS** | **One voice per model** — never mix genders | Mixing = blurry "average" voice that jumps around; product target = **1 clear voice per gender** |

- **STT:** train on the **whole corpus** (mixed).
- **TTS:** **filter into per-voice sets** before training — `tts_and_stt` clips, **single speaker**, **single gender**, clean.
- "Serve all Azerbaijanis" is achieved by STT diversity **+** producing clear voices; it is **not** achieved by mixing voices into one TTS model.
- Voice **cloning** ("adapt to any random person") is a **separate** model type (e.g. XTTS) — a later feature, not automatic.

### 8.3 Per-voice profile (the unit TTS training consumes)

**1 profile = 1 voice = 1 model.** Each voice is a manifest of its identity + its clips:

```json
{
  "voice_id": "rasim_balayev",
  "gender": "male",
  "name": "Rasim Balayev",
  "age": null,
  "duration_hours": 24.5,
  "clips": [
    { "audio": "raw/rasim_0001.wav", "transcript": "...", "duration": 12.3 }
  ]
}
```

- Identity fields (`gender`, `name`, `age`, `duration_hours`) = the voice's header.
- `clips[]` = the actual training pairs (audio path + text + duration). Training needs **both** the header **and** the clip list.

### 8.4 How the major players trained

| Who | Approach |
|---|---|
| Big tech (Google / Microsoft / Amazon) | Large **multi-speaker** TTS + speaker embeddings → many voices |
| Single-voice products (audiobook / brand voices) | **One model per voice** |
| STT (Whisper, Meta MMS) | **Many speakers is the point** (~680,000 h, thousands of speakers) |

**Our plan:** STT = mixed corpus ✅ · TTS = per-voice (`default_male`, `default_female`) from scratch ✅ · cloning = future feature ⬜

