# AzLingo 1.0 Architecture, Licensing & Security Position

> Clear guide for contributors, startup partners, and auditors working on AzLingo.
> Open code & documentation policy: source code, `.md` docs, and NLP modules are shareable openly. ONLY `.env` secrets (bot tokens, DB passwords, API keys) stay private.

## 1. Core Goal

**AzLingo replaces paid/foreign runtime TTS & STT APIs with fine-tuned or scratch-trained Azerbaijani PyTorch models running completely offline on our own hardware.**

---

## 2. Licensing & Commercial Ownership Matrix

| Component | Base / Tech | License | Commercial Status | Notes |
|---|---|---|---|---|
| **NLP & Frontend** | `apps/ml-engine/nlp/`, `tts/frontend.py` | Pure Python (AzLingo) | ✅ Commercial-ready | Zero external dependencies or API calls. |
| **AzLingo STT** | `openai/whisper-small` (fine-tuned) | **MIT** | ✅ Commercial-ready | Trained on AzLingo corpus; offline `.safetensors`. |
| **AzLingo TTS v1 (R&D)** | `facebook/mms-tts-azj` (`finetune-hf-vits`) | **CC-BY-NC 4.0** | ⚠️ **Non-Commercial R&D only** | Fine-tuning does NOT remove Meta's Non-Commercial clause. Do not sell v1 weights directly. |
| **AzLingo TTS v2 (Commercial)** | **StyleTTS 2** (`MIT`) / **F5-TTS** (`MIT`) / **VITS from random weights** (`20–50h` own data) | **MIT** or **100% Own** | ✅ Commercial-ready target | Required before paid commercial TTS launch. |
| **Edge-TTS (`az-AZ-*Neural`)** | Microsoft Edge cloud | Proprietary cloud | ❌ **Disabled in strict offline mode** | Set `OFFLINE_ONLY=true` or `ALLOW_EXTERNAL_TTS_FALLBACK=false` so production never calls Microsoft. |

---

## 3. Data Provenance & Speaker Consent Rules

Every audio source must record origin, license/consent, storage location, and allowed usage:

| Source | Storage | Allowed Usage | Notes |
|---|---|---|---|
| **Consented family / voice-actor recordings** | Local + Telegram backup `-1005832912899` | ✅ **STT + Commercial TTS** | Explicit speaker consent (e.g., owner/family voice recordings). |
| **Telegram bot crowd submissions** | Postgres metadata + Telegram channel | ✅ **STT + R&D TTS** | Check user consent terms before commercial single-speaker cloning. |
| **Public YouTube audiobooks** | `provenance_*.json` + `records.csv` | ✅ **STT & R&D only** | Not for commercial single-speaker voice cloning without narrator's written permission. |
| **Gemini candidate transcripts** | `provenance_*.json` (`unverified_gemini`) | ⚠️ **Verification helper only** | Must pass human verification (`Transkript Yoxla`) before training; avoid sending private/consented commercial audio to external APIs. |

---

## 4. Runtime Security & Reproducibility Controls

1. **Strict Offline Mode (`OFFLINE_ONLY=true` / `ALLOW_EXTERNAL_TTS_FALLBACK=false`):**
   - `tts/synthesize.py` refuses external Edge-TTS fallback and returns an explicit `offline-local-unavailable` status if local weights are missing.
   - `training/quarantine.py` sets `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and `HF_TELEMETRY_DISABLED=1`.
2. **SafeTensors & SHA-256 Verification:**
   - Rejects pickle-based weights (`.bin`, `.pt`, `.pth`, `.pkl`, `.ckpt`).
   - Use `stamp_quarantine_manifest()` to record `quarantine_manifest.json` with SHA-256 checksums for every exported model, and set `REQUIRE_MODEL_MANIFEST=true` in production so tampered or unverified weights fail to load.
3. **API Key & Quota Hardening (`docs/api-keys-migration.sql`, `services/api_key_service.py`):**
   - Set `API_KEY_REQUIRED=true` and `ADMIN_API_SECRET=<secret>` in production `.env`.
   - Stores only SHA-256 key hashes in PostgreSQL `api_keys` and meters per-character (TTS/NLP) and per-second (STT) usage in `api_usage_logs`.
4. **Evaluation Gate (Before Production Release):**
   - **STT:** Measured WER/CER on a held-out verified Azerbaijani test set.
   - **TTS:** Blind MOS listening evaluation by native Azerbaijani speakers.
   - **NLP:** Automated `pytest` suite (`apps/ml-engine/tests/`) + linguist spot-check.
