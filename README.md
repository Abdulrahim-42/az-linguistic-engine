# Azerbaijani Speech System

## Goal
This project builds one unified Azerbaijani speech system with one Telegram bot and one ML engine.

The product has two connected modes:
- `Machine Learning / Speech Learning`
- `Text to Speech`

The learning mode collects Azerbaijani speech data.
The text-to-speech mode uses the speech system that is being built from that data.

## Current Structure

```text
apps/
  ml-engine/
  telegram-bot/
data/
  telegram-collector-dataset/
docs/
run/
.env
```

## Main Parts

### `apps/telegram-bot`
Unified Telegram bot.

Responsibilities:
- show menu
- collect user speech
- save dataset records
- send text to ML engine for TTS
- return generated audio to Telegram

### `apps/ml-engine`
Speech and language engine.

Responsibilities:
- TTS API
- linguistic processing
- future learning and training pipeline
- future Azerbaijani speech model development

### `data/telegram-collector-dataset`
Current dataset storage.

Contains:
- `raw/`
- `processed/`
- `metadata/`
- `prompts/`

### `docs/`
Project documentation and migration notes.

Important files:
- [architecture.md](c:/Users/ASUS/Desktop/text-to-speech/docs/architecture.md)
- [dataset-schema.md](c:/Users/ASUS/Desktop/text-to-speech/docs/dataset-schema.md)
- [female-dataset-readiness.md](c:/Users/ASUS/Desktop/text-to-speech/docs/female-dataset-readiness.md)
- [review-workflow.md](c:/Users/ASUS/Desktop/text-to-speech/docs/review-workflow.md)
- [storage-setup.md](c:/Users/ASUS/Desktop/text-to-speech/docs/storage-setup.md)
- [restructure-log.md](c:/Users/ASUS/Desktop/text-to-speech/docs/restructure-log.md)

## Requirements

- Python `3.11`
- PostgreSQL
- Telegram bot token

## Environment

Main config is stored in:
- [`.env`](c:/Users/ASUS/Desktop/text-to-speech/.env)

Important variables:
- `BOT_TOKEN`
- `ADMIN_TELEGRAM_IDS`
- `SUPER_ADMIN_TELEGRAM_IDS`
- `ADMIN_RESET_KEY`
- `ADMIN_SESSION_MINUTES`
- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `STORAGE_BACKEND`
- `DATA_STORAGE_PATH`
- `ML_ENGINE_URL`
- `TRAINING_MIN_APPROVED_TOTAL`
- `TRAINING_MIN_APPROVED_MALE`
- `TRAINING_MIN_APPROVED_FEMALE`
- `SYNTHESIS_STUB_EPOCHS`
- `SYNTHESIS_STUB_BATCH_SIZE`
- `SYNTHESIS_STUB_INITIAL_LOSS`

## How To Run

Run commands are documented in:
- [RUN.md](c:/Users/ASUS/Desktop/text-to-speech/run/RUN.md)

Main idea:
- start `ml-engine` in one terminal
- start `telegram-bot` in a second terminal

### 1. Start ML Engine
```powershell
cd C:\Users\ASUS\Desktop\text-to-speech\apps\ml-engine
.\.venv_xtts\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 5001
```

### 2. Start Telegram Bot
Open a second terminal:

```powershell
cd C:\Users\ASUS\Desktop\text-to-speech\apps\telegram-bot
.\.venv\Scripts\python.exe app.py
```

## Telegram Flow

### Learning Mode
1. `/start`
2. choose `Machine Learning / Speech Learning`
3. choose gender
4. read the shown Azerbaijani sentence
5. send voice

### TTS Mode
1. `/start`
2. choose `Text to Speech`
3. choose `Female Voice` or `Male Voice`
4. send Azerbaijani text
5. receive generated audio

Current product direction:
- `Male Voice` should become one aggregated Azerbaijani male voice
- `Female Voice` should become one aggregated Azerbaijani female voice
- per-user learned profiles are internal training signals, not final user-facing TTS outputs

Current runtime note:
- `Male Voice` is active through aggregated XTTS reference audio
- the male path now uses multiple approved male reference samples instead of only one latest sample
- the selected male reference set is also written to:
  - `artifacts/aggregated-reference-manifests/male.json`
- `Female Voice` will become active after approved female dataset is collected

### Hidden Admin Mode
1. add your Telegram numeric id to `ADMIN_TELEGRAM_IDS` in `.env`
2. add super admins to `SUPER_ADMIN_TELEGRAM_IDS` in `.env`
2. set a reset secret in `ADMIN_RESET_KEY`
3. use hidden command `/admin`
4. on first login create your own PIN
5. later use the same `/admin` command and enter the PIN
6. if needed use `/admin_reset` to reset the PIN with the reset key
7. use `/admin_logout` to close the admin session

Admin role abilities:
- `admin`: review queue, user list, block/unblock users, change PIN, logout
- `super_admin`: all admin abilities plus admin role management, dataset summary, training job creation, training status view, synthesis trainer status view

## Database

PostgreSQL stores metadata only.

Main tables:
- `users`
- `prompts`
- `submissions`
- `speaker_profiles`

Training readiness is now calculated from approved submissions with configurable thresholds:
- total approved samples
- approved male samples
- approved female samples

API endpoint:
- `GET /training/readiness`
- `POST /training/export-manifest`
- `POST /training/export-aggregated-manifest/{gender}`
- `POST /training/prepare-inputs`
- `POST /training/prepare-aggregated-inputs/{gender}`
- `POST /training/pipeline/run`
- `GET /profiles/learned`
- `GET /dataset/missing-processed`
- `POST /dataset/repair-missing-processed`
- `POST /synthesis/training/prepare`
- `POST /synthesis/training/prepare-aggregated/{gender}`
- `POST /synthesis/trainer/run`
- `GET /synthesis/trainer/status`

Audio files are not stored inside PostgreSQL.
They are stored in the dataset storage path.

Training manifests are exported as JSON files under:
- `artifacts/training-manifests/`

Each manifest contains:
- dataset version
- readiness snapshot
- approved sample list
- processed/raw paths and speaker metadata

Final aggregated gender manifests are also exported in the same directory, for example:
- `male_final_*.json`
- `female_final_*.json`

These are used for final same-gender engine preparation instead of generic mixed approved-dataset export.

The same flow now continues into:
- `artifacts/training-prepared/male_final_*`
- `artifacts/synthesis-training/male_final_*`

This means the male path already has:
- final aggregated manifest
- prepared final inputs
- final synthesis training bundle
- trainer state / checkpoint / registry

Prepared training inputs are exported under:
- `artifacts/training-prepared/<dataset_version>/`

Each prepared directory contains:
- `metadata.csv`
- `manifest.json`
- `summary.json`

Custom pipeline run artifacts are exported under:
- `artifacts/training-runs/<dataset_version>/`
- `artifacts/voice-profile-memory/<dataset_version>/`

Each run currently produces:
- `sample_features.json`
- `speaker_profiles.json`
- `voice_profile_memory.json`
- `run_summary.json`

Voice profile memory now also keeps learned trainer metadata such as:
- `trainer_metrics`
- `learning_status`
- `last_trained_at`
- `training_dir`

Custom synthesis training bundles are exported under:
- `artifacts/synthesis-training/<dataset_version>/`

Each bundle currently contains:
- `training_manifest.json`
- `speaker_map.json`
- `batch_plan.json`
- `train_config.json`
- `checkpoints/`

Trainer stub output:
- `trainer_state.json`
- `checkpoints/checkpoint_state.json`
- `trainer_registry.json`

Stub trainer now also tracks:
- batch size
- target epochs
- batches per epoch
- total planned steps
- epoch progress plan
- speaker-aware batch plan from prepared dataset
- resume from previous checkpoint state
- previous global step
- simulated new steps
- data-driven metric placeholders (`loss`, `speaker_consistency_score`, `pronunciation_score`, `prosody_alignment_score`)
- per-speaker trainer metrics and stability scores written back into profile memory

## Current Status

Working now:
- unified Telegram bot
- speech collection flow
- PostgreSQL metadata flow
- first TTS API contract
- default male/female profile layer

Next major direction:
- train learned Azerbaijani speaker profiles
- connect collected voices more directly to TTS speaker selection
- expand linguistic learning for phonetics, morphology, syntax, and related language rules

## Notes For Future

- local storage is for development
- future main storage can move to university server
- project architecture is already prepared for that move
