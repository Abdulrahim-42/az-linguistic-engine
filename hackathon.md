# hackathon.md — Bank Voice-IVR demo (on-premise, offline)

> Plan for the hackathon: an Azerbaijani-language voice IVR / notification box, demoed on-premise for a bank.
> This doc lives in **`az-linguistic-engine`** but describes a **separate** build (see §Scope).

---

## 1. Context / goal

| Key | Value |
|---|---|
| Project | `Azərbaycan dilində səsli IVR və bildiriş qutusu` — bank, **on-premise** demo |
| Chain | Phone (Zoiper/Linphone) → **Asterisk** → bot (`app.py`) → **our TTS** → voice |
| Hero asset | **Our own offline (on-premise) Azerbaijani TTS voice** |
| STT | **Optional** (their Stage 5 — droppable; buttons are the fallback) |
| Sell | Offline: "interneti kəsək, zəng davam edir" — nothing leaves the building |

**Where each piece runs (from their plan):**

| Component | Runs on |
|---|---|
| Asterisk + bot (`app.py`) + admin panel | Ubuntu laptop (on-site) |
| TTS model | Laptop if <≈1 s per sentence, else VM (T4) via WireGuard |
| Load measurements (calls/server) | VM (T4) — simulates a bank server |
| Digital twin | Laptop browser |

---

## 2. Scope — this repo vs the hackathon folder

- **`az-linguistic-engine` (this repo)** = the real long-term goal: **data collection + model training**.
- **The hackathon IVR** is implemented in a **separate folder** (e.g. `azlingo-ivr/`) that only *consumes* the output.
- Interface between them = a single artifact: **`checkpoint.pt`** (the trained voice) + `my_tts.py` (`synthesize(text) -> wav`).

```
az-linguistic-engine  ──(train)──►  checkpoint.pt / voice  ──►  azlingo-ivr/ (Asterisk + bot + panel)
   data + training                                              on-site demo
```

---

## 3. Current state (see `AGENTS.md` §6)

- **No working offline TTS voice.** The female VITS (`artifacts/models/tts-female/`) was **deleted 2026-12-15** (trained on noisy data). A Colab backup exists but was judged **unusable**.
- **Edge-TTS** (`az-AZ-BanuNeural` / `az-AZ-BabekNeural`) = the only working TTS → **needs internet** → **not viable** for the offline demo.
- **XTTS** = dead on py3.12.
- **`facebook/mms-tts-azj`** = listed as *planned*, **not yet deployed**.

➡️ **The critical gap for the hackathon is exactly this: a local, offline Azerbaijani voice.**

---

## 4. Data we have (this project)

- **21 YouTube videos** (one clean female narrator, audiobooks) ≈ **~6,000 clips** ≈ **~12 h** of clean speech.
- Ingest purpose should be **`tts_and_stt`** (voice training needs it; the audio is identical either way).
- Pipeline artifacts: `provenance_*.json` + `records.csv` (metadata), `processed/youtube/<id>/*.wav` (clips).

---

## 5. Two parallel tracks (two accounts — Kaggle/Colab)

Run **both at once** on **two different accounts**, so Track A guarantees a demo even if Track B fails.

### Track A — SAFE FLOOR (≈1 h) — Account #1
**Goal:** an offline Azerbaijani voice guaranteed to work.

1. Download / run **`facebook/mms-tts-azj`** (pretrained Azerbaijani VITS, offline, no training).
2. Wrap in `my_tts.py`:
   ```python
   model = load_your_model("checkpoint.pt")

   def synthesize(text, out_path):
       audio, sr = model.tts(text)
       soundfile.write(out_path, audio, sr)     # telephony: also resample to 8 kHz
   ```
3. Wire into the IVR: `TTS_MODE=python python app.py`.
- **Result:** IVR speaks with a real **local** voice; no internet needed.

### Track B — OUR OWN VOICE (≈6–9 h) — Account #2
**Goal:** train a custom voice from the audiobook.

| # | Step | Where | ~Time |
|---|---|---|---|
| 1 | Verify all 21 show `CLIPS` | laptop | 2 min |
| 2 | Package clips → one zip | laptop | 15 min |
| 3 | Upload zip to Kaggle/Colab | laptop | 10–20 min |
| 4 | **Transcribe** clips w/ Whisper **large-v3** → CSV | **GPU** | ~1–1.5 h |
| 5 | Import CSV — `tools/import_transcripts.py` | laptop | 10 min |
| 6 | Auto-QC (drop bad/short) | laptop | 20 min |
| 7 | Export (audio + text) pairs | laptop | 10 min |
| 8 | **Fine-tune VITS** (base `mms-tts-azj` / `finetune-hf-vits`) | **GPU** | ~3–5 h |
| 9 | Deploy local voice → wire into IVR | laptop | ~1 h |

- **Result:** our **own** natural Azerbaijani voice (better than Track A) — if it finishes in time.

---

## 6. Decision point

- If **Track B** hasn't produced a usable voice by the freeze cut-off → **ship Track A**. The demo is guaranteed either way.
- The voice model is the main asset → keep it **private** (do not expose port 5002 to the public internet; WireGuard / own IP only).

---

## 7. Notes / gotchas

- Telephony = **8 kHz narrowband**; pre-synthesize fixed phrases; numbers→words and 8 kHz conversion already exist in `tts.py` / `az_text.py`.
- Whisper labels are **auto-generated** → auto-QC (drop suspicious clips). Human review of ~6k clips is *not* hackathon-feasible.
- GPU sessions (Colab/Kaggle) must **stay open** while running; the laptop can be free/off during GPU work.
