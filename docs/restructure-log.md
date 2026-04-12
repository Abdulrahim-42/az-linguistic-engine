# Restructure Log

## 2026-03-14 - Initial Deep Analysis

### Goal
Project structure is inconsistent and mixed. We will first analyze and document the restructure plan, then apply changes step by step with user confirmation before each major action.

### Current Structural Problems
1. Multiple separate applications are mixed in the repository root:
   - `AZ-AI-ECOSYSTEM`
   - `TelegramVoiceCollector`
   - `VoiceRecorder`
   - `datasets`
2. Dataset files are duplicated across multiple locations.
3. Runtime artifacts and local environment files are present inside the repository:
   - `node_modules`
   - `venv`
   - `tmp`
   - generated audio files
   - Python cache files
4. Root startup flow is fragile and tightly coupled through a single shell command in `package.json`.
5. Git working tree is polluted by tracked environment/runtime files.
6. Documentation is fragmented and there is no single clear project entrypoint.

### Proposed Target Structure
```text
apps/
  api-node/
  python-engine/
  telegram-collector/
  voice-recorder/
data/
docs/
```

### Decision For This Step
This step only documents the findings and target direction.
No source files were moved.
No runtime logic was changed.
No cleanup was executed yet.

### Next Suggested Step
Create a detailed mapping document from current folders to target folders, then confirm the first physical restructure operation with the user.

## 2026-03-14 - Cleanup Operation 1

### User-Approved Cleanup Scope
The user approved removal of clearly unnecessary local/runtime artifacts and one duplicated root dataset directory.

### Planned Removals
- `AZ-AI-ECOSYSTEM/node-api/node_modules`
- `AZ-AI-ECOSYSTEM/python-engine/venv`
- all `__pycache__` directories
- generated audio files under `AZ-AI-ECOSYSTEM/node-api/tmp`
- root `datasets` directory

### Notes
This cleanup is intended to reduce repository noise before the actual folder restructure.
Application source files are not targeted in this step.

### Completed Result
Completed the approved cleanup.

Removed items:
- `AZ-AI-ECOSYSTEM/node-api/node_modules`
- `AZ-AI-ECOSYSTEM/python-engine/venv`
- `AZ-AI-ECOSYSTEM/node-api/tmp` generated audio files
- root `datasets` directory
- Python `__pycache__` directories under the current engine modules

### Important Git Note
Some removed files were previously tracked by git, so they now appear as deletions in `git status`.
This is expected after cleanup and should be handled in a later commit as part of the restructure process.

## 2026-03-14 - Cleanup Operation 2

### User-Approved Cleanup Scope
The user approved a second cleanup pass targeting legacy helper scripts, debug/test artifacts, and redundant dataset copies.

### Planned Removals
- Python debug and test files:
  - `AZ-AI-ECOSYSTEM/python-engine/debug_xtts.py`
  - `AZ-AI-ECOSYSTEM/python-engine/test_analyzer.py`
  - `AZ-AI-ECOSYSTEM/python-engine/test_api_full.py`
  - `AZ-AI-ECOSYSTEM/python-engine/test_output.wav`
  - `AZ-AI-ECOSYSTEM/python-engine/test_tts_import.py`
  - `AZ-AI-ECOSYSTEM/python-engine/test_tts_request.py`
  - `AZ-AI-ECOSYSTEM/python-engine/train_gpt.py`
  - `AZ-AI-ECOSYSTEM/test_tts.py`
- Legacy batch scripts:
  - `AZ-AI-ECOSYSTEM/run_project.bat`
  - `AZ-AI-ECOSYSTEM/run_server.bat`
  - `AZ-AI-ECOSYSTEM/start_all.bat`
  - `AZ-AI-ECOSYSTEM/kill_all.bat`
- Redundant dataset copies to reduce duplication while preserving one primary dataset location

### Notes
This step still avoids touching core application source files.
Primary focus is structural cleanup and reducing maintenance noise.

### Completed Result
Completed the approved second cleanup pass.

Removed items:
- Python debug/test artifacts under `AZ-AI-ECOSYSTEM/python-engine`
- `AZ-AI-ECOSYSTEM/test_tts.py`
- legacy batch scripts:
  - `AZ-AI-ECOSYSTEM/run_project.bat`
  - `AZ-AI-ECOSYSTEM/run_server.bat`
  - `AZ-AI-ECOSYSTEM/start_all.bat`
  - `AZ-AI-ECOSYSTEM/kill_all.bat`
- redundant dataset copy:
  - `VoiceRecorder/datasets`

### Dataset Decision
Kept `AZ-AI-ECOSYSTEM/datasets` as the main project dataset.
Kept `TelegramVoiceCollector/dataset` because it contains collector-specific user/audio data and is not a simple duplicate.

## 2026-03-17 - Physical Move Operation 1

### User-Approved Move Scope
The user approved the first physical restructure move to establish a cleaner top-level layout.

### Planned Moves
- `AZ-AI-ECOSYSTEM/node-api` -> `apps/api-node`
- `AZ-AI-ECOSYSTEM/python-engine` -> `apps/python-engine`
- `TelegramVoiceCollector` -> `apps/telegram-collector`
- `VoiceRecorder` -> `apps/voice-recorder`
- `AZ-AI-ECOSYSTEM/datasets` -> `data/main-dataset`

### Notes
This step reorganizes directory locations only.
It does not yet update import paths, scripts, or documentation references after the move.

### Completed Result
Completed the first physical directory move.

Created top-level structure:
- `apps/`
- `data/`

Moved directories:
- `AZ-AI-ECOSYSTEM/node-api` -> `apps/api-node`
- `AZ-AI-ECOSYSTEM/python-engine` -> `apps/python-engine`
- `TelegramVoiceCollector` -> `apps/telegram-collector`
- `VoiceRecorder` -> `apps/voice-recorder`
- `AZ-AI-ECOSYSTEM/datasets` -> `data/main-dataset`

### Remaining Legacy Container
`AZ-AI-ECOSYSTEM` still exists and currently contains legacy docs, docker files, report files, and helper scripts that were not moved in this step.

### Important Follow-Up
Build scripts, documentation paths, and any hardcoded file references still need to be updated to match the new structure.

## 2026-03-17 - Product-Focused Cleanup Operation 3

### Product Direction
The project is now being aligned around a single Azerbaijani speech platform:
- one Telegram bot as the user-facing system
- one machine-learning engine for language/audio processing

### Functional Scope
The bot will:
- generate random Azerbaijani texts
- collect user voice responses on Telegram
- forward audio into the data/training flow

The ML engine will:
- preprocess speech data
- support STT/TTS workflows
- learn Azerbaijani speech/language patterns such as intonation, lexicon, morphology, syntax, and phonetics

### Planned Structural Cleanup
- rename `apps/api-node` to `apps/telegram-bot`
- rename `apps/python-engine` to `apps/ml-engine`
- remove legacy `apps/voice-recorder`
- remove nested duplicate dataset skeleton inside the engine:
  - `apps/ml-engine/AZ-AI-ECOSYSTEM`
- update root `package.json` start script to use the new structure

### Notes
This step keeps the collector dataset for Telegram-sourced recordings.
Each completed action continues to be documented in this log.

### Completed Result
Completed the product-focused cleanup.

Renamed directories:
- `apps/api-node` -> `apps/telegram-bot`
- `apps/python-engine` -> `apps/ml-engine`

Removed legacy directories:
- `apps/voice-recorder`
- nested duplicate engine directory:
  - `apps/ml-engine/AZ-AI-ECOSYSTEM`

Updated configuration:
- root `package.json` start script now points to:
  - `apps/ml-engine`
  - `apps/telegram-bot`

### Current Product Structure
- `apps/telegram-bot`
- `apps/ml-engine`
- `apps/telegram-collector`
- `data/main-dataset`
- `docs/`

### Open Architectural Question
`apps/telegram-bot` and `apps/telegram-collector` are still split.
The next major decision is whether to merge collector logic into the main Telegram bot so the whole product truly becomes one bot-oriented system.

## 2026-03-17 - Telegram Bot Merge Operation 4

### User-Approved Merge Scope
The user approved merging `apps/telegram-collector` into the main bot structure.

### Merge Goal
Keep one Telegram bot-oriented application structure, while preserving collector code and collected audio data.

### Planned Merge
- move collector source under `apps/telegram-bot/collector`
- move collector dataset under `data/telegram-collector-dataset`
- remove standalone `apps/telegram-collector`
- update moved collector code so its dataset path points to the shared `data/` area

### Notes
This step merges structure first.
Functional unification of the Node bot flow and the Python collector flow can be done in a later coding phase.

### Completed Structural Result
Merged the standalone collector application into the main bot structure:
- moved collector code under `apps/telegram-bot/collector`
- removed standalone `apps/telegram-collector`
- updated `apps/telegram-bot/collector/bot.py` to use a shared `data/` path

### Issue Discovered During Verification
While verifying the move, the previous collector dataset directory could not be found in the repository after cleanup.
Searches for collector-specific files such as `users.json` and collector user folders returned no results.

### Current State
- main bot structure exists under `apps/telegram-bot`
- ML engine remains under `apps/ml-engine`
- shared speech dataset remains under `data/main-dataset`
- collector runtime code exists under `apps/telegram-bot/collector`
- collector dataset appears to be missing and may need to be recreated or restored from an external backup/source

## 2026-03-17 - Dataset Contract Operation 5

### Goal
Create a clean shared dataset structure for Telegram-collected Azerbaijani speech and align the collector bot to that structure before database integration.

### Planned Structure
- `data/telegram-collector-dataset/raw/`
- `data/telegram-collector-dataset/processed/`
- `data/telegram-collector-dataset/metadata/`
- `data/telegram-collector-dataset/prompts/`

### Planned Metadata Files
- `data/telegram-collector-dataset/metadata/users.json`
- `data/telegram-collector-dataset/metadata/records.csv`
- `data/telegram-collector-dataset/prompts/sentences.txt`

### Planned Code Alignment
- update collector bot paths to use the new dataset layout
- keep raw Telegram audio separate from processed training-ready WAV audio
- preserve metadata as structured files before introducing a database

### Completed Result
Created the new collector dataset contract under `data/telegram-collector-dataset`.

Created directories:
- `data/telegram-collector-dataset/raw`
- `data/telegram-collector-dataset/processed`
- `data/telegram-collector-dataset/metadata`
- `data/telegram-collector-dataset/prompts`

Created metadata files:
- `data/telegram-collector-dataset/metadata/users.json`
- `data/telegram-collector-dataset/metadata/records.csv`
- `data/telegram-collector-dataset/prompts/sentences.txt`

Updated code:
- `apps/telegram-bot/collector/bot.py` now writes:
  - original Telegram audio into `raw/`
  - normalized WAV output into `processed/`
  - structured metadata into `metadata/records.csv`
  - user state into `metadata/users.json`

Created documentation:
- `docs/dataset-schema.md`

### Database Readiness
The project now has a stable pre-database dataset contract.
The next clean step is to design and add a metadata database that indexes users, prompts, submissions, and training-state transitions.

## 2026-03-17 - PostgreSQL Operation 6

### Goal
Start metadata database integration with PostgreSQL in a simple step-by-step way.

### Completed Result
- PostgreSQL local setup was started by the user
- database `az_speech_ml` was created
- initial tables were created successfully:
  - `users`
  - `prompts`
  - `submissions`

### Table Purpose
- `users`: Telegram user and speaker identity
- `prompts`: texts shown to users
- `submissions`: collected speech metadata linked to users and prompts

### Next Suggested Step
Insert prompt texts into the `prompts` table, then connect the collector bot to PostgreSQL so new users and submissions are written into the database automatically.

### Prompt Seed Preparation
- detected `155` prompt lines in `data/telegram-collector-dataset/prompts/sentences.txt`
- generated SQL seed file:
  - `docs/seed-prompts.sql`

### Next Execution Step
Run the generated SQL seed file in pgAdmin Query Tool to populate the `prompts` table.

## 2026-03-17 - Runtime Check Operation 7

### Goal
Check whether the current bot stack can be started after the restructuring work.

### Completed Checks
- installed Node dependencies under `apps/telegram-bot`
- attempted Python dependency installation for `apps/ml-engine`
- attempted import-level runtime verification for both bot and ML engine

### Result
- `apps/telegram-bot` dependency installation succeeded
- `apps/ml-engine` dependency installation did not complete successfully
- main blocker is the Python speech stack required by `TTS`

### Blocking Issues Found
1. Current local Python version is `3.14.3`
2. `TTS` package from the current requirements does not provide a compatible build for this Python version
3. `ml-engine` import currently fails before startup because required packages such as `soundfile` are missing
4. An additional Windows console encoding issue appears in one fallback print path inside the Python server

### Practical Conclusion
The Telegram bot side is close to runnable, but the full system cannot start correctly until the ML engine Python environment is moved to a compatible version and dependencies are reinstalled there.

## 2026-03-21 - Python 3.11 Environment Operation 8

### Goal
Move the ML engine to a compatible Python 3.11 environment and re-test runtime readiness.

### Completed Result
- confirmed Python 3.11 exists locally
- created `apps/ml-engine/.venv`
- installed ML engine dependencies into that virtual environment
- added missing `pydub` dependency to `apps/ml-engine/requirements.txt`
- verified that `apps/ml-engine` now passes import-level startup:
  - `ml_engine_import_ok`

### Current Runtime State
- there are no leftover Python or Node processes running
- ports `5001` and `3000` are currently free
- the ML engine is much closer to runnable

### Remaining Practical Gaps
1. a clean HTTP smoke test for the ML engine still needs to be re-run
2. the Telegram bot polling test depends on live Telegram network access and valid token connectivity
3. the next functional milestone is connecting collector writes to PostgreSQL

## 2026-03-21 - ML Engine Smoke Test Operation 9

### Goal
Verify that the ML engine can start and respond over HTTP after the Python 3.11 environment fix.

### Completed Result
- started the ML engine through the Python 3.11 virtual environment
- ran an internal HTTP smoke test against:
  - `http://127.0.0.1:5001/docs`
- received successful response:
  - `200`

### Practical Conclusion
The ML engine is now runnable locally.
The next meaningful milestone is wiring the Telegram collector flow into PostgreSQL so collected users and submissions are persisted to the database automatically.

## 2026-03-21 - Collector PostgreSQL Integration Operation 10

### Goal
Connect the Telegram collector flow to PostgreSQL so user registrations and speech submissions are persisted in the database automatically.

### Planned Changes
- add PostgreSQL driver dependency for the collector runtime
- add database configuration via environment variables
- write collector helper functions for:
  - upserting users
  - resolving prompt ids
  - inserting submissions
- keep file-based metadata as a parallel safety log during this stage

### Completed Result
- added PostgreSQL environment variables to `.env`
- added collector PostgreSQL dependency:
  - `psycopg[binary]`
- updated collector bot to:
  - upsert users into `users`
  - resolve or create prompts in `prompts`
  - insert voice submissions into `submissions`
- kept file-based JSON/CSV metadata as a parallel fallback log
- fixed collector Cloudinary upload id usage to rely on `base_filename`

### Validation
- collector bot Python syntax check passed successfully

### Current Practical State
The collector code path is now prepared to write into PostgreSQL.
The next meaningful step is a runtime-level collector test with valid database password and Telegram connectivity.

## 2026-03-21 - Collector DB Connectivity Check Operation 11

### Goal
Verify that the collector runtime can authenticate and connect to PostgreSQL using the configured `.env` values.

### Completed Result
- created `apps/telegram-bot/collector/.venv`
- installed collector dependencies in that environment
- adjusted `audioop-lts` requirement for Python version compatibility
- executed a direct PostgreSQL connection test from the collector environment
- successful query result received:
  - `SELECT 1` -> `1`

### Practical Conclusion
Collector PostgreSQL connectivity is working.
The next practical step is a live collector runtime test to verify that a Telegram user registration and a voice submission are written into:
- `users`
- `submissions`

## 2026-03-21 - Collector Runtime Config Fix Operation 12

### Goal
Fix collector runtime configuration before live Telegram testing.

### Completed Result
- updated collector bot to load the root project `.env` explicitly
- made collector token resolution compatible with shared config:
  - `TELEGRAM_TOKEN` or `BOT_TOKEN`
- verified collector config import successfully:
  - token is present
  - database config resolves correctly

### Practical Conclusion
Collector runtime is now ready for a live Telegram flow test.

## 2026-03-22 - Reset Preparation Operation 13

### Goal
Prepare the project for a clean rebuild around one unified Telegram bot with two product modes:
- speech-to-text / machine-learning data collection and learning
- text-to-speech based on what the ML system has learned

### Completed Result
- stopped leftover duplicate Telegram bot polling processes
- verified no old bot/runtime Python or Node processes remain active

### Architectural Direction
The next cleanup should remove old split-bot runtime pieces that no longer match the new product design.

## 2026-03-22 - Reset Cleanup Operation 14

### Goal
Remove legacy and no-longer-needed files so the project can be rebuilt cleanly around one unified Telegram bot and one ML engine.

### Planned Removal Scope
- `apps/telegram-bot/src`
- `apps/telegram-bot/node_modules`
- `apps/telegram-bot/tmp`
- `AZ-AI-ECOSYSTEM`
- stale Python cache directories under the active app structure

### Kept Core Structure
- `apps/telegram-bot/collector`
- `apps/ml-engine`
- `data`
- `docs`

### Completed Result
- removed legacy split-bot runtime source:
  - `apps/telegram-bot/src`
- removed old Node runtime install:
  - `apps/telegram-bot/node_modules`
- removed temporary generated bot files:
  - `apps/telegram-bot/tmp`
- removed old legacy monorepo container:
  - `AZ-AI-ECOSYSTEM`

### Current Core Structure
- `apps/telegram-bot/collector`
- `apps/ml-engine`
- `data`
- `docs`

### Notes
Some Python cache folders may still exist under active app directories, but the major outdated project structure has been removed.
The repository is now much closer to a clean rebuild around one unified Telegram bot and one ML engine.

## 2026-03-22 - Unified Bot Skeleton Operation 15

### Goal
Create a new single Telegram bot entrypoint that matches the new product direction:
- one bot
- one machine-learning / speech-learning mode
- one text-to-speech mode

### Planned Changes
- create `apps/telegram-bot/app.py` as the new main bot entrypoint
- create a top-level bot requirements file aligned with the Python bot runtime
- add a two-option main menu:
  - `Machine Learning / Speech Learning`
  - `Text to Speech`

### Notes
This step creates the correct central architecture first.
Feature migration from old collector logic into the unified bot will be done incrementally in later steps.

### Completed Result
- created new unified Telegram bot entrypoint:
  - `apps/telegram-bot/app.py`
- created top-level Python bot requirements file:
  - `apps/telegram-bot/requirements.txt`
- added a single main menu with two product modes:
  - `Machine Learning / Speech Learning`
  - `Text to Speech`
- added placeholder mode routing for:
  - text input
  - voice input

### Validation
- `apps/telegram-bot/app.py` passed Python syntax compilation

### Practical Conclusion
The project now has the correct central bot architecture.
The next step is to migrate real collector behavior from `apps/telegram-bot/collector/bot.py` into the unified `apps/telegram-bot/app.py`.

## 2026-03-22 - Unified Learning Mode Integration Operation 16

### Goal
Make the `Machine Learning / Speech Learning` mode in the new unified bot actually use the collector pipeline.

### Completed Result
- connected unified bot learning mode to collector runtime logic
- learning mode now routes:
  - registration flow
  - gender selection
  - prompt flow
  - voice submission handling
- expanded `apps/telegram-bot/requirements.txt` so the unified bot can run with the needed Python dependencies
- created `apps/telegram-bot/.venv`
- installed unified bot dependencies there

### Validation
- unified bot import check passed:
  - `unified_bot_import_ok`
- unified bot syntax compilation passed

### Practical Conclusion
The new central bot is now runnable and its learning mode is connected to the real collector pipeline.
The next major step is to migrate the text-to-speech behavior into this same unified bot.

## 2026-03-22 - Live Polling Conflict Finding

### Goal
Verify the unified bot in live Telegram polling mode.

### Result
- bot startup reached:
  - `getMe`
  - `deleteWebhook`
  - `Application started`
- polling then failed with:
  - `409 Conflict`
  - `terminated by other getUpdates request`

### Conclusion
The unified bot code is starting correctly, but the token is already being used by another active Telegram polling instance outside the current local process.
This blocks live menu verification until the duplicate instance is stopped or the token is rotated.

## 2026-03-22 - Unified Bot Runtime Diagnostics

### Goal
Make `/start` runtime issues easier to see and verify during live Telegram testing.

### Completed Result
- added startup logging to the unified bot
- added explicit logging for:
  - `/start`
  - text messages
  - voice messages
- added diagnostic commands:
  - `/menu`
  - `/ping`
- added a global bot error handler so silent runtime failures are printed in the terminal

### Practical Conclusion
The bot runtime is now easier to debug.
If Telegram shows no response, the terminal should now reveal whether:
- the message reached the bot
- the wrong bot is being tested
- or a handler is throwing an exception

## 2026-03-22 - Storage Path Configuration For Future University Server

### Goal
Prepare the audio storage layer so the project can move from local development storage to a future university server without rewriting the collector logic.

### Completed Result
- replaced the hard-coded dataset path in the collector with environment-based storage configuration
- added `.env` storage variables:
  - `STORAGE_BACKEND`
  - `DATA_STORAGE_PATH`
- added storage runtime logging so the active storage root is visible at bot startup
- documented the storage approach in:
  - `docs/storage-setup.md`

### Practical Conclusion
The project now follows a cleaner storage architecture:
- PostgreSQL keeps metadata
- audio files live in a configurable storage path
- when the university server is ready, migration should require only a storage-path change and bot restart

## 2026-03-22 - Submission Storage Metadata Alignment

### Goal
Align the database schema with the new configurable storage architecture.

### Completed Result
- added new `submissions` columns:
  - `storage_backend`
  - `storage_root`
- updated collector inserts so every new submission stores storage metadata
- added reusable SQL migration file:
  - `docs/db-storage-migration.sql`
- backfilled existing submission rows with initial storage values

### Validation
- PostgreSQL schema check confirmed both new columns exist
- collector Python syntax compilation passed

### Practical Conclusion
The project database now knows not only where files are, but also what storage backend they belong to.
This will make the future move to a university server cleaner and easier to track.

## 2026-03-22 - Storage Root Cleanup

### Goal
Normalize `submissions.storage_root` so all existing rows point to the dataset root instead of mixed per-file paths.

### Completed Result
- corrected previously empty `storage_root` values
- normalized existing `submissions` rows so:
  - `storage_backend = local`
  - `storage_root = DATA_STORAGE_PATH`

### Practical Conclusion
Existing database rows now match the intended storage contract.
After a bot restart, new incoming submissions should follow the same normalized format.

## 2026-03-22 - System Architecture Documentation

### Goal
Write the official technical architecture for the unified Azerbaijani speech system so future work follows one clear product direction.

### Completed Result
- created:
  - `docs/architecture.md`
- documented the connected product logic between:
  - `Machine Learning / Speech Learning`
  - `Text to Speech`
- documented the main layers:
  - Telegram bot layer
  - data collection layer
  - ML engine layer
  - PostgreSQL metadata layer
- documented the Azerbaijani language-learning scope:
  - phonetics
  - morphology
  - syntax
  - lexicon
  - intonation
  - speaker characteristics

### Practical Conclusion
The project now has a written architectural contract.
This reduces future structure drift and gives a stable base for the next implementation steps.

## 2026-03-22 - First TTS API Contract Integration

### Goal
Connect the unified Telegram bot to the ML engine with a real first text-to-speech API contract.

### Completed Result
- added `ML_ENGINE_URL` support in the shared `.env`
- connected `apps/telegram-bot/app.py` TTS mode to `POST /tts`
- added simple TTS voice profile selection in the bot:
  - `Female Voice`
  - `Male Voice`
- configured the bot to receive base64 audio from the ML engine and send it back to Telegram as audio

### Validation
- `app.py` Python syntax compilation passed
- `http://127.0.0.1:5001/docs` returned `200`
- `POST /tts` returned:
  - HTTP `200`
  - `engine = edge-tts`
  - non-empty `audio_base64`

### Practical Conclusion
The project now has its first real end-to-end TTS path:
- Telegram bot
- ML engine `/tts`
- generated Azerbaijani audio response

This is still an initial inference contract, but it is a real working bridge for the future learned Azerbaijani voice system.

## 2026-03-22 - Speaker Profile Layer Foundation

### Goal
Add the first speaker-profile layer so TTS can move from raw male/female selection toward profile-based Azerbaijani voice synthesis.

### Completed Result
- updated Telegram bot TTS mode to send a `profile_key`
- updated ML engine `/tts` contract to accept and return `profile_key`
- added profile resolution in synthesis logic
- created and applied database migration for:
  - `speaker_profiles`
- seeded default profiles:
  - `default_female`
  - `default_male`

### Validation
- Python syntax compilation passed for:
  - `apps/telegram-bot/app.py`
  - `apps/ml-engine/api/server.py`
  - `apps/ml-engine/tts/synthesize.py`
- PostgreSQL now contains default speaker profiles

### Practical Conclusion
The system now has the first formal speaker-profile layer.
This creates a clean path toward future learned voice profiles built from collected Azerbaijani user data.

## 2026-03-22 - Local Dataset Reset

### Goal
Remove old collected local voice data so the rebuilt system can continue from a clean dataset state.

### Completed Result
- deleted all existing audio files under:
  - `data/telegram-collector-dataset/raw`
  - `data/telegram-collector-dataset/processed`
- reset local metadata files:
  - `data/telegram-collector-dataset/metadata/users.json`
  - `data/telegram-collector-dataset/metadata/records.csv`
- preserved dataset structure and prompt file so the system remains runnable

### Validation
- `raw/` is now empty
- `processed/` is now empty
- `users.json` contains only an empty object
- `records.csv` contains only the header row

### Practical Conclusion
The local collector dataset has been cleaned and reset.
The next decision is whether to also clear old PostgreSQL rows so local storage and database state start from the same clean baseline.

## 2026-03-22 - PostgreSQL Collection Reset

### Goal
Clear old collected runtime rows from PostgreSQL so the rebuilt system starts from a clean synchronized state.

### Completed Result
- truncated:
  - `submissions`
  - `users`
- reset identities for the cleared tables
- preserved default speaker profile records in:
  - `speaker_profiles`

### Validation
- `users = 0`
- `submissions = 0`
- `speaker_profiles` still contains:
  - `default_female`
  - `default_male`

### Practical Conclusion
Both local storage and PostgreSQL collection data now start from zero.
The rebuilt system is ready for clean new data collection.

## 2026-03-22 - Legacy Corpus Removal

### Goal
Remove the old extra corpus folder that no longer belongs to the rebuilt single-system architecture.

### Completed Result
- deleted:
  - `data/main-dataset`

### Validation
- `data/` now contains only:
  - `telegram-collector-dataset`

### Practical Conclusion
The repository data layer is now focused on the rebuilt Telegram-driven collection system only.

## 2026-03-22 - Telegram Bot Modular Refactor

### Goal
Replace the old mixed bot structure with a cleaner modular architecture that is easier to understand and maintain.

### Completed Result
- added config service:
  - `apps/telegram-bot/services/config.py`
- added database service:
  - `apps/telegram-bot/services/db.py`
- added storage service:
  - `apps/telegram-bot/services/storage.py`
- added learning module:
  - `apps/telegram-bot/modules/learning.py`
- added TTS module:
  - `apps/telegram-bot/modules/tts.py`
- simplified:
  - `apps/telegram-bot/app.py`

### Validation
- Python syntax compilation passed for:
  - `app.py`
  - `modules/learning.py`
  - `modules/tts.py`
  - `services/config.py`
  - `services/db.py`
  - `services/storage.py`
- modular import smoke test passed:
  - `bot_modular_import_ok`

### Practical Conclusion
The Telegram bot now follows a more professional module/service structure.
This should be easier to reason about for someone coming from a Node.js background.

## 2026-03-22 - Legacy Collector Removal

### Goal
Remove the old standalone collector code after its logic was migrated into the new module/service structure.

### Completed Result
- deleted:
  - `apps/telegram-bot/collector`
- cleaned remaining code references so the bot no longer depends on that folder
- updated storage service to use system `ffmpeg` / `ffprobe` from `PATH` when available

### Validation
- Python syntax compilation passed after cleanup
- import smoke test passed:
  - `post_collector_cleanup_import_ok`

### Practical Conclusion
The old collector application layer is gone.
The Telegram bot now runs only on the new internal module/service architecture.

## 2026-03-22 - Final Legacy Cleanup Pass

### Goal
Remove the last clearly obsolete files and empty technical leftovers so the repository stops looking mixed or spaghetti-like.

### Completed Result
- deleted old root legacy files:
  - `package.json`
  - `nixpacks.toml`
- deleted old Telegram bot Node leftovers:
  - `apps/telegram-bot/package.json`
  - `apps/telegram-bot/package-lock.json`
  - `apps/telegram-bot/test-connectivity.js`
  - `apps/telegram-bot/.env`
- removed remaining cache and empty helper leftovers where applicable:
  - `__pycache__`
  - empty `.venv/Include` directories

### Validation
- repository root is now reduced to:
  - `apps`
  - `data`
  - `docs`
  - `.env`
  - `.gitignore`
- `apps/telegram-bot` now contains only:
  - `.venv`
  - `modules`
  - `services`
  - `app.py`
  - `requirements.txt`

### Practical Conclusion
The project structure is now much cleaner and more focused.
The obvious legacy Node/deployment clutter has been removed from the rebuilt Python-based system.

## 2026-03-22 - Main README Creation

### Goal
Create one simple entry document so the rebuilt project is easier to understand and run.

### Completed Result
- created:
  - `README.md`
- documented:
  - project goal
  - current structure
  - main system parts
  - environment variables
  - run commands
  - Telegram flows
  - PostgreSQL role
  - current status and next direction

### Practical Conclusion
The repository now has a clear top-level entry point.
This should make the project easier to navigate, especially for someone coming from a Node.js background.

## 2026-03-22 - Clean Structure End-To-End Smoke Test

### Goal
Verify the rebuilt clean structure still runs after the final cleanup and modular refactor.

### Completed Result
- verified `ml-engine` HTTP docs endpoint:
  - `GET /docs -> 200`
- verified TTS contract:
  - `POST /tts -> 200`
  - engine returned `edge-tts`
  - audio payload was non-empty
- verified Telegram bot import after final cleanup:
  - `final_smoke_import_ok`

### Practical Conclusion
The cleaned project structure is still operational.
The next check is live Telegram interaction from the user side.

## 2026-03-22 - Standardized Start And Stop Scripts

### Goal
Remove manual startup confusion and reduce duplicate-process problems by standardizing how the project is run.

### Completed Result
- created:
  - `scripts/start-ml-engine.ps1`
  - `scripts/start-telegram-bot.ps1`
  - `scripts/start-dev.ps1`
  - `scripts/stop-dev.ps1`
- updated `README.md` with the new recommended run flow
- improved process matching in the scripts so existing runs are detected more reliably

### Validation
- `stop-dev.ps1` successfully stopped active ML engine and bot processes
- `start-dev.ps1` successfully launched:
  - one ML engine process
  - one Telegram bot process

### Practical Conclusion
The project now has a cleaner and more predictable local run workflow.
From now on, the main development commands should be:
- `.\scripts\start-dev.ps1`
- `.\scripts\stop-dev.ps1`

## 2026-03-22 - PostgreSQL Cheat Sheet Documentation

### Goal
Create a simple PostgreSQL usage guide so everyday database inspection does not require remembering SQL from scratch.

### Completed Result
- created:
  - `docs/sql-cheatsheet.md`
- documented practical queries for:
  - users
  - prompts
  - submissions
  - speaker profiles
  - counts
  - joins
  - reset flow
  - schema inspection

### Practical Conclusion
The project now has a beginner-friendly SQL reference for `pgAdmin` usage.

## 2026-03-22 - Git Ignore Hardening

### Goal
Prevent local runtime clutter from being reintroduced into the repository.

### Completed Result
- updated `.gitignore` to cover:
  - virtual environments
  - Python cache
  - Node leftovers
  - runtime audio files
  - temp folders
  - local dataset runtime content
  - IDE files

### Validation
`git check-ignore` confirmed that the new rules ignore:
- dataset raw audio
- dataset processed audio
- local dataset metadata runtime files
- `.venv` files

### Practical Conclusion
The repository is now better protected from local runtime noise and accidental dataset artifact commits.

## 2026-03-22 - Git Cleanup Guide Preparation

### Goal
Prepare a safe git cleanup guide so the repository can be brought to a clean commit state without using risky commands.

### Completed Result
- created:
  - `docs/git-cleanup.md`
- documented:
  - why `.gitignore` alone is not enough for tracked files
  - safe review steps
  - recommended cleanup command order
  - safe commit flow
  - commands to avoid

### Practical Conclusion
The project now has a safer path toward a clean git history checkpoint after the major restructure.
## Processing And Training Job Tables
- Added `processing_jobs` PostgreSQL table for queued preprocessing and audio-pipeline work.
- Added `training_jobs` PostgreSQL table for model-training lifecycle tracking.
- Added SQL migration file: `docs/processing-training-jobs-migration.sql`.
- Updated architecture documentation to reflect the current modular Telegram bot paths.

## Submission Queue Hook
- Connected `submissions` inserts to automatic `processing_jobs` creation in `apps/telegram-bot/services/db.py`.
- Fixed the initial `db.py` syntax issue and switched queue payload writing to `Json({})` for PostgreSQL `JSONB`.

## First Processing Worker
- Added `apps/ml-engine/services/config.py` for shared `.env`-based PostgreSQL configuration.
- Added `apps/ml-engine/services/processing_service.py` with the first processing worker flow for `pending -> started -> completed/failed`.
- Added `POST /jobs/process-next` to `apps/ml-engine/api/server.py`.
- Added `psycopg[binary]` to `apps/ml-engine/requirements.txt`.

## Collection Rules And Quality Control
- Locked learning registration to a stable gender profile and made that rule explicit in bot messaging.
- Added bot-side voice-length checks for too-short and too-long samples before storage.
- Strengthened ML-engine validation with duration, sample-rate, mono-channel, silence-level, and clipping checks.
- Added quality metadata such as RMS and peak amplitude to successful processing payloads.

## VS Code Cleanup
- Added `.vscode/settings.json` to hide `__pycache__` folders in the VS Code explorer.

## Automatic Processing Trigger
- Added `apps/telegram-bot/services/ml_engine.py` to trigger ML-engine processing from the bot.
- Connected successful submission inserts to `POST /jobs/process-next` so new samples are processed automatically.

## Processing Trigger Diagnosis
- Confirmed the automatic processing trigger code was correct.
- Identified the real issue as `ml-engine` not running during the bot submission flow.
- Manually triggered `POST /jobs/process-next` and verified the pending job completed successfully.

## Processing Feedback Loop
- Updated ML-engine processing trigger to target a specific `submission_id` for reliable per-user feedback.
- Added bot-side feedback messages for completed and failed processing outcomes.
- Changed learning flow so the next sentence is sent only after successful processing; failed samples stay on the same prompt for retry.

## Stronger Non-Speech Filtering
- Added voiced-ratio, zero-crossing-rate, and spectral-flatness checks to reject noisy and non-speech submissions more aggressively.
- Added bot feedback text for non-speech and noise-like audio failures.

## Speech Filter Balancing
- Reworked non-speech detection so normal speech is not rejected by a single aggressive metric.
- Moved acoustic analysis toward voiced-frame-based checks and added a combined `speech_confidence` score.
- Changed the noise rejection rule to require multiple bad acoustic signals instead of a single threshold breach.

## Human Speech Band Check
- Added spectral centroid and speech-band energy analysis to better separate human speech from animal and random noise sounds.
- Extended accepted payload metadata with band-ratio and centroid features for future calibration.

## WebRTC Speech Detector
- Added `webrtcvad-wheels` to the ML engine and integrated WebRTC VAD into submission validation.
- Added `webrtc_speech_ratio` as a model-based human-speech signal alongside the heuristic audio checks.
- Added user-facing feedback for audio rejected as non-human speech.

## Review Queue And Training Gate
- Changed processing output to classify submissions as `approved`, `needs_review`, or `rejected`.
- Updated bot feedback so only `approved` samples advance to the next prompt automatically.
- Added `apps/ml-engine/services/training_service.py` and `POST /training/create-job` so training jobs are created only from `approved` samples.
- Extended the SQL cheat sheet with review and training queue queries.

## Stricter Auto-Approve
- Tightened the `auto approve` thresholds so only very strong speech-like samples become `approved`.
- Changed the default path for valid-but-not-confident samples to `needs_review` instead of immediate approval.

## Manual Review Guide
- Added `docs/review-workflow.md` with the full `needs_review -> listen -> approve/reject` workflow.
- Linked the review guide from `README.md`.

## Telegram Admin Review
- Added admin-only Telegram review mode for `needs_review` samples.
- The bot can now send the review audio directly in Telegram and accept `Approve Current` / `Reject Current`.
- Added `ADMIN_TELEGRAM_IDS` configuration support in the bot.

## Hidden Admin Auth
- Removed the visible admin panel entry from the main menu.
- Added hidden `/admin`, `/admin_logout`, and `/admin_reset` commands.
- Added per-admin hashed PIN authentication with session timeout support.
- Added lockout protection after repeated failed PIN attempts.
- Added `admin_users` schema migration and reset-key-based PIN reset flow.

## Role-Based Admin Panel
- Added role-based admin panel buttons after hidden admin login.
- Added `admin` and `super_admin` behavior with Telegram-side user management and admin management actions.
- Added user block/unblock support and DB schema for blocked users.
- Added bootstrap support for `SUPER_ADMIN_TELEGRAM_IDS`.

## Admin UX Fixes
- Allowed `super_admin` login by treating `SUPER_ADMIN_TELEGRAM_IDS` as part of the admin whitelist.
- Added `Back Admin Panel` button inside review mode.
- Changed admin PIN change flow to require confirmation; if confirmation fails, the old PIN stays active.

## Role Panel Labels
- Renamed the admin panel buttons so `admin` and `super_admin` blocks are visually clearer in Telegram.

## Role Assignment Fix
- Fixed role assignment so a normal user can be promoted even if they were not already present in `admin_users`.
- Updated role-change success messages for `admin`, `super_admin`, and demotion flows.

## Run Folder Simplification
- Removed the PowerShell start/stop scripts from `scripts/`.
- Added `run/RUN.md` with direct Python commands for running `ml-engine` and `telegram-bot`.
- Updated `README.md` to point to the new `run/` documentation instead of scripts.

## Admin Stack Stabilization
- Added effective-role checks so demoted or inactive admins are automatically removed from the admin panel and can no longer use `/admin`.
- Added stable `Machine Learning / Speech Learning` and `Text to Speech` buttons inside admin management and review keyboards.
- Rebuilt `admin_access.py` into a clean ASCII-safe version to stabilize hidden admin login and PIN flows.
- 2026-03-23: Admin auth ve role management sertlesdirildi. `admin_reset` artiq yalniz aktiv `admin/super_admin` ucun isleyir; demoted user admin panele ve reset axinine qayida bilmir. `Admin User Block` daxilinde `Make This User Admin` elave olundu, admin ve super admin userleri block/unblock ve user->admin ede bilir.
- 2026-03-23: `Admin User Block` filtri duzeldildi. Adi admin artiq admin ve super admin hesablarini gormur; onlar yalniz `super_admin` ucun gorunur. Admin panel ve review duymeleri daha seliqeli Azerbaycan dili adlari ile yenilendi.
- 2026-03-23: `SUPER_ADMIN_TELEGRAM_IDS` qoruma mexanizmi elave olundu. Env-de super admin kimi qeyd olunan hesab artiq `user` roluna tam endirile bilmir; giris zamani avtomatik `super_admin` kimi berpa olunur ve panel mesaji buna uygun gosterilir.
- 2026-03-23: Admin siyahilarinda qorunan super admin isaresi elave olundu. `Admin Idareetmesi` ve `User Idareetmesi` ekranlarinda env ile qorunan hesablar `Qorunan Super Admin: Beli` kimi gosterilir.
- 2026-03-23: Qorunan super admin gosterimi sadeleşdirildi. Role artiq bir setirde `super_admin (protected)` kimi gosterilir.
- 2026-03-23: Admin panelde role etiketleri oxunaqli formaya salindi. Rollar artiq `user`, `admin`, `super admin`, qorunan hesablar ise `super admin (qorunur)` kimi gosterilir.
- 2026-03-23: `dataset summary + training readiness` sistemi elave olundu. `ml-engine` artiq `GET /training/readiness` endpointi ile `approved`, `needs_review`, `rejected` saylarini ve kisi/qadin uzre readiness neticesini qaytarir. Training job yaratmaq readiness hedlrine baglandi ve `.env` uzerinden minimum limitlerle idare olunur.
- 2026-03-23: `Dataset Summary` admin paneline elave olundu. Bot artiq `ml-engine`-den readiness statistikasini cekib admin panel daxilinde `approved`, `needs_review`, `rejected`, kisi/qadin saylari ve training hazirligi melumatini gosterir.
- 2026-03-23: `Dataset Summary` ile training baslangici birlesdirildi. `super_admin` ucun `Training Job Yarat` duymesi elave olundu; bot readiness uyghun deyildirse sebebi, uyghundursa yaradilan training job melumatini gosterir.
- 2026-03-23: `Training Status` duymesi elave olundu. `ml-engine` artiq `GET /training/status` endpointi ile son training job-lari qaytarir, `super_admin` ise bot daxilinde son job statuslarini gore bilir.
- 2026-03-23: `approved dataset manifest` sistemi elave olundu. `ml-engine` artiq `POST /training/export-manifest` endpointi ile approved sample-lardan JSON manifest yaradir, fayli `artifacts/training-manifests/` qovlugunda saxlayir. Training job yaradilan zaman manifest yolu da config daxilinde qeyde alinır.
- 2026-03-23: `training input preparation` sistemi elave olundu. `ml-engine` artiq `POST /training/prepare-inputs` endpointi ile manifestden `artifacts/training-prepared/<dataset_version>/` qovlugunu, `metadata.csv`, `manifest.json` ve `summary.json` fayllarini yaradir. Training job yaradilan zaman prepared input yolları da config-e dusur.
- 2026-03-23: `custom training pipeline skeleton` quruldu. Yeni `pipeline/` modullari (`dataset_loader`, `feature_builder`, `speaker_profile_builder`, `orchestrator`) elave olundu. `POST /training/pipeline/run` endpointi prepared dataset uzerinde sample feature-lari, speaker profilleri ve run summary artifactlarini `artifacts/training-runs/<dataset_version>/` qovluguna yazir.
- 2026-03-23: `voice profile memory` qati elave olundu. Pipeline run zamani her speaker ucun `learned_<speaker_id>` profile yaddaşi qurulur, `voice_profile_memory.json` artifacti yazilir ve `speaker_profiles` cədvəlinə `learned` profillər upsert olunur. TTS profile resolver bu learned profilləri taniyib cinsə uyğun səs seçiminə körpü yaradır.
- 2026-03-23: Learned speaker profilleri TTS menyusuna baglandi. `ml-engine` artiq `GET /profiles/learned` endpointi ile `learned_<speaker_id>` profillerini qaytarir, bot ise TTS menyusunda dinamik olaraq bu profilleri secim kimi gosterir.
- 2026-03-23: `custom synthesis training skeleton` quruldu. `ml-engine` artiq `POST /synthesis/training/prepare` endpointi ile pipeline run artifactlarindan `artifacts/synthesis-training/<dataset_version>/` qovlugunu, `training_manifest.json`, `speaker_map.json`, `train_config.json` ve `checkpoints/` qovlugunu yaradir.
- 2026-03-23: `custom synthesis trainer stub` elave olundu. `ml-engine` artiq `POST /synthesis/trainer/run` endpointi ile synthesis bundle uzerinde `trainer_state.json`, `checkpoints/checkpoint_state.json` ve `trainer_registry.json` yaradir. Bu, real Azerbaycan TTS trainer loop-u ucun ilk custom entrypointdir.
- 2026-03-23: Trainer stub guclendirildi. Artıq synthesis trainer run zamani `batch_size`, `target_epochs`, `batches_per_epoch`, `total_planned_steps` ve `epoch_progress` hesablanir; bunlar `trainer_state`, `checkpoint_state` ve `trainer_registry` fayllarinda saxlanir.
- 2026-03-23: Synthesis trainer stub-a fake progress loop elave olundu. Run zamani artiq simulasiya olunan `epoch/batch/global_step` irəliləyişi `progress_history` kimi yazilir, checkpoint state ve trainer registry `completed` statusu ile yenilenir.
- 2026-03-23: `resume / continue` qati elave olundu. Synthesis trainer stub artiq movcud `trainer_state.json` ve `checkpoint_state.json` fayllarini oxuyur, `previous_global_step`-den davam mentiqi ile yalniz catismayan addimlari simulasiya edir ve `resumed_from_checkpoint` neticesini qaytarir.
- 2026-03-23: Trainer stub-a metrics placeholder elave olundu. Simulyasiya olunan her batch ve epoch ucun artiq `loss`, `speaker_consistency_score`, `pronunciation_score` ve `prosody_alignment_score` hesablanib `progress_history`, `epoch_metrics`, `latest_metrics`, checkpoint state ve registry fayllarina yazilir.
- 2026-03-23: `trainer status inspection` qati elave olundu. `ml-engine` artiq `GET /synthesis/trainer/status` endpointi ile son trainer state, progress ve latest metrics qaytarir. `super_admin` paneline `Synthesis Trainer Status` duymesi elave olundu.
- 2026-03-23: Synthesis trainer stub daha real data ile guclendirildi. `prepare_synthesis_training_bundle` artiq `metadata.csv`-den speaker summary ve `batch_plan.json` yaradir; trainer progress, epoch/batch accounting ve metric placeholder-lari bu speaker-aware batch plana esasen hesablanir. `README.md` ve `architecture.md` bu batch-plan qatina uygun yenilendi.
- 2026-03-23: Synthesis trainer metric-lari feature-driven hale getirildi. `batch_plan.json` artiq `sample_features.json`-dan `avg_duration_seconds`, `avg_rms_amplitude`, `avg_token_count`, `avg_phoneme_count`, `avg_suffix_count` kimi batch feature-lari da saxlayir. Trainer `loss`, `speaker_consistency_score`, `pronunciation_score` ve `prosody_alignment_score` hesabini batch dolulugu, speaker balansı, duration, amplitude, token/phoneme sixligi ve morphology siqnallarina gore aparir.
- 2026-03-23: Trainer neticeleri learned voice memory-ye geri yazildi. Synthesis trainer artiq `progress_history` uzre speaker-seviyeli `avg_speaker_consistency_score`, `avg_pronunciation_score`, `avg_prosody_alignment_score`, `avg_loss` ve `stability_score` hesablayir, bunlari `voice_profile_memory.json` daxilinde `trainer_metrics`, `learning_status`, `last_trained_at`, `training_dir` kimi saxlayir. Learned profile siyahisi de bu `stability_score`-a gore siraqlanir.
- 2026-03-23: Learned voice profilleri TTS menyusunda stability isaresi ile gosterilmeye baslandi. API `trainer_metrics` ve `learning_status` melumatini bota qaytarir, bot ise learned duymelerde `guclu / orta / ilkin / hazirlasir` label-leri ve secim mesaji daxilinde stability qeydini gosterir.
- 2026-03-23: Learned profile ucun custom inference bridge guclendirildi. `tts/synthesize.py` artiq learned profile secilende onun `approved` reference `processed_path` faylini DB-den tapmaga calisir ve varsa XTTS-i birbasa o speaker sample ile isledir. Bu zaman engine adi `custom-profile-xtts` kimi qayidir; reference tapilmasa ve ya XTTS alinmasa fallback yenə qalir.
- 2026-03-23: XTTS runtime debug-u aparildi. Learned profile reference sesleri ve voice profile artifact-lari yenidən yaradildi; `transformers`/`BeamSearchScorer`, PyTorch `weights_only`, `torchcodec` ve shared FFmpeg tarafinde bir nece blocker aradan qaldirildi. Hazirki qalan blocker XTTS runtime daxilinde `BeamSearchScorer` importunun TTS stack-i ile sabitlesdirilmesidir; buna gore learned profile inference hele fallback kimi `edge-tts`-e dusur.
- 2026-03-23: XTTS ucun temiz runtime stack quruldu. `apps/ml-engine/requirements-xtts-runtime.txt` ve yeni `.venv_xtts` muhiti yaradildi; `torch==2.5.1`, `torchaudio==2.5.1`, `transformers==4.41.2`, `TTS==0.22.0` kombinasiysi ile clean runtime qaldirildi. Shared FFmpeg quruldu, lokal `TTS_HOME` qovlugu layihe daxilinde stabil edildi, cached XTTS model fayllari oraya kocuruldu. Bu runtime ile learned speaker profile ucun synthesis testi `custom-profile-xtts` engine neticesi verdi. `README.md` ve `run/RUN.md` artıq `ml-engine`-i `.venv_xtts` ile run etmeye yonlendirilir.
- 2026-03-23: General folder temizliyi edildi. Butun `__pycache__` qovluqlari silindi, generated `artifacts/` qovlugu tam silindi, kohne `apps/ml-engine/.venv` runtime muhiti de kilidleyen proses dayandirildiqdan sonra tam silindi. Hazirda `ml-engine` ucun esas aktiv runtime yalniz `.venv_xtts` qalir.
- 2026-03-23: Durum deyerlendirmesi edildi ve yeni yol xeritesi yazildi. `docs/status-roadmap.md` faylinda struktur, dataset, learned profile, XTTS runtime ve cari TTS blocker-lari sistemlesdirildi. Yaxin plan 5 faza bolundu: runtime recovery, learned profile recovery, learned XTTS validation, female dataset expansion, product hardening.
- 2026-03-23: Mehsul istiqameti yenilendi. Arxitektura ve roadmap artiq individual learned user voice-lere son mehsul kimi baxmir; onlar orta train siqnali kimi saxlanilir. Esas hədəf yekun `male voice engine` ve `female voice engine` yaratmaqdir. `docs/status-roadmap.md` ve `docs/architecture.md` bu gender-aggregated final voice modeline uygun yenilendi.
- 2026-03-23: `Runtime Recovery` fazasinda live TTS diaqnostikasi aparildi. `.venv_xtts` daxilinde `tts/synthesize.py` ve botun `modules/tts.py` fayllari compile testden kecdi. Birbasa runtime testinde `default_male` profili artiq `XTTS` ile ugurla audio qaytarir; `default_female` ise qadin ucun hele `approved` reference dataset olmadigina gore gozlenildiyi kimi `error` qaytarir.
- 2026-03-23: User-facing TTS menyusu son mehsul istiqametine uygun sadeleÅŸdirildi. `apps/telegram-bot/modules/tts.py` daxilinden individual `learned_<speaker_id>` secimleri cixarildi; bot artiq yalniz `Male Voice` ve `Female Voice` secimlerini gosterir.
- 2026-03-23: `apps/ml-engine/tts/synthesize.py` sadeleÅŸdirildi. Cloudinary fetch ve `edge-tts` fallback aktiv TTS axinindan cixarildi; sistem artiq yalniz gender uzre aggregated reference audio tapib `XTTS` ile islemeye calisir. Reference tapilmasa ve ya XTTS alinmasa fallback etmek evezine `error` qaytarilir.
- 2026-03-23: Runtime istiqametine artiq lazim olmayan placeholder ses fayllari `apps/ml-engine/tts/voices/male.wav` ve `apps/ml-engine/tts/voices/female.wav` silindi. Runtime testlerinden sonra yenidÉ™n yaranan `__pycache__` qovluqlari da tekrar temizlendi.
- 2026-03-23: Qadin dataset hazirligi ucun user-facing TTS UX yenilendi. `apps/telegram-bot/modules/tts.py` artiq `Female Voice` secilende qadin `approved` datasetin hele formalaÅŸmadigini aydin sekilde bildirir ve audio yaranmasa sebebi konkret olaraq izah edir. `docs/status-roadmap.md` ve `README.md` de son mehsul istiqametine uygun yenilendi: user-facing TTS yalniz agregat `Male Voice` ve `Female Voice` xetleri kimi saxlanilir, female xett ise qadın dataset toplandıqdan sonra aktivlesecek.
- 2026-03-23: Qadin dataset xetti texniki olaraq qiymetlendirildi. `apps/telegram-bot/modules/learning.py`, `apps/telegram-bot/services/db.py`, `apps/ml-engine/services/processing_service.py` ve `apps/ml-engine/services/profile_memory_service.py` uzre yoxlama gosterdi ki, `Qadin -> female` qeydiyyati, DB-yazimi, processing/review/approval axini ve aggregated female reference lookup artiq hazirdir. Ayrica [female-dataset-readiness.md](c:/Users/ASUS/Desktop/text-to-speech/docs/female-dataset-readiness.md) yazildi; cari blocker yalniz approved female datasetin olmamasidir.
- 2026-03-23: `Male Voice` aggregated reference xetti guclendirildi. `apps/ml-engine/services/profile_memory_service.py` daxilinde artiq gender uzre birden cox `approved` reference audio secen `get_aggregated_gender_reference_audios(...)` elave olundu; speaker muxtelifliyine ustunluk verilir. `apps/ml-engine/tts/synthesize.py` de bu reference set-i birbasa `XTTS`-e verir. Birbasa testde sistem 2 ayri `approved male` sample secib `default_male` ucun ugurla `xtts` audio qaytardi.
- 2026-03-23: `Aggregated reference manifest` qati elave olundu. `apps/ml-engine/services/profile_memory_service.py` artiq gender uzre secilen `approved` reference sample-lari `artifacts/aggregated-reference-manifests/<gender>.json` faylina yazir ve sonrakı inference bu sabit manifestden oxuya bilir. `apps/ml-engine/api/server.py` daxilinde `POST /references/{gender}` endpointi elave olundu. Testde `male.json` manifesti 2 speaker-den reference secdi ve `default_male` sintezi bu manifest esasinda yeniden `xtts` audio qaytardi.
- 2026-03-23: `male final engine preparation` ucun aggregated training manifest qati elave olundu. `apps/ml-engine/services/training_service.py` artiq `export_aggregated_gender_training_manifest(...)` ile eyni gender uzre `approved` sample-lardan final engine manifesti yaradir; `apps/ml-engine/api/server.py` daxilinde `POST /training/export-aggregated-manifest/{gender}` endpointi elave olundu. Testde `male_final_20260323_192622.json` fayli yaradildi, 12 approved male sample ve 2 speaker-i `male_final_voice` hedefi kimi cixarib saxladı.
- 2026-03-23: `prepared male final inputs` qati elave olundu. `apps/ml-engine/services/training_service.py` daxilinde `prepare_aggregated_gender_training_inputs(...)` helper-i ve `apps/ml-engine/api/server.py` daxilinde `POST /training/prepare-aggregated-inputs/{gender}` endpointi elave olundu. Testde `male_final_20260323_192954` qovlugu yaradildi. Eyni yoxlamada vacib data problemi tapildi: 12 approved male sample-dan yalniz 4-den `metadata.csv` hazirlandi, 8 sample ise DB-de `approved` qalsa da `processed_path` fayli diskde olmadigi ucun skip edildi.
- 2026-03-23: Dataset consistency root-cause analizi tamamlandi. Problemli 8 sample ucun `processing_jobs.status = completed`, `submissions.status = approved` ve `raw` fayllari movcud idi; yalniz `processed` fayllar sonradan yoxa cixmisdi. Bu, processing fail yox, sonradan yaranmis file-loss / cleanup tipli logic gap oldugunu gosterdi.
- 2026-03-23: `dataset consistency audit + recovery` qati elave olundu. Yeni `apps/ml-engine/services/dataset_consistency_service.py` service-i yaradildi, `GET /dataset/missing-processed` ve `POST /dataset/repair-missing-processed` endpointleri elave olundu. Repair testi `male` ucun 8 itmis `processed` fayli `raw -> wav` yolu ile ugurla berpa etdi; `needs_reprocessing` ve `invalid_missing_processed` hallari da audit ucun desteklenir.
- 2026-03-23: Recovery-den sonra `male final inputs` yenidÉ™n hazirlandi. `male_final_20260323_193713` qovlugu yaradildi ve artiq `prepared_sample_count = 12`, `skipped_sample_count = 0` neticesi verdi. Belelikle cari `approved male` training hovuzu tam bərpa olundu.
- 2026-03-23: `male final training bundle` qati elave olundu. `apps/ml-engine/services/synthesis_training_service.py` daxilinde `prepare_aggregated_synthesis_training_bundle(...)` helper-i ve `apps/ml-engine/api/server.py` daxilinde `POST /synthesis/training/prepare-aggregated/{gender}` endpointi elave olundu. Testde `male_final_20260323_194052` bundle-i yaradildi; `training_manifest.json`, `train_config.json`, `speaker_map.json`, `batch_plan.json` ve `checkpoints/` qovlugu tam sekilde formalaÅŸdi. Bundle `male_final_voice` hedefi, 12 sample, 2 speaker, batch size 4 ve 33 planned step ile trainer ucun hazir veziyyetde quruldu.
- 2026-03-26: `male final trainer run` merhelesi icra olundu. `apps/ml-engine/services/synthesis_trainer_service.py` final aggregated gender bundle-ler ucun `voice_profile_memory` mecburiyyetinden ayrildi; belE bundle-lerde metrics artiq `aggregated_engine_metrics.json` faylina yazilir. `male_final_20260323_194052` bundle-i uzre trainer run tamamlandi ve `trainer_state.json`, `checkpoint_state.json`, `trainer_registry.json`, `aggregated_engine_metrics.json` yaradildi. Status `completed`, `progress_percent = 100`, `global_step = 33`, `speaker_count = 2`, `sample_count = 12` oldu.
- 2026-03-26: `male final inference bridge` quruldu. Yeni `apps/ml-engine/services/final_engine_service.py` final gender engine state qatini elave edir; sistem artiq `artifacts/synthesis-training/male_final_20260323_194052` kimi tamamlanmis aggregated gender bundle-leri tapib `training_manifest.json`, `trainer_state.json` ve `aggregated_engine_metrics.json` uzerinden `final_male_engine` hazirligini qiymetlendirir. `apps/ml-engine/tts/synthesize.py` daxilinde `default_male` indi evvelce bu final state-e baxir ve hazirdirsa `final-male-xtts` engine adi ile sintez edir; yalniz final engine hazir deyilsə umumİ aggregated reference qatına dusur. `apps/ml-engine/api/server.py` daxilinde de `GET /engine/final/{gender}` inspection endpointi elave olundu. Smoke testde `default_male` artiq `final-male-xtts` neticesi ile audio qaytardi.

- 2026-03-26: male final engine artefakti formallasdirildi. FINAL_ENGINES_DIR elave olundu, final_engine_service artiq artifacts/final-engines/male/engine_manifest.json yaradir. POST /engine/finalize/{gender} endpointi elave olundu. Testde male ucun manifest yaradildi ve status ready, speaker_count 2, sample_count 12, reference_count 5 olaraq yoxlanildi.
- 2026-03-26: male final engine evaluation qati elave olundu. final_engine_service artiq engine_score, readiness_level, riskler ve recommendations hesablayir; netice artifacts/final-engines/male/evaluation.json faylina yazilir. API-ye GET /engine/evaluate/{gender} endpointi elave olundu. Male evaluation testinde status ready, readiness_level usable, engine_score 0.6023 olaraq yoxlanildi.
- 2026-03-26: Muellim ucun sade izah fayli hazirlandi. docs/teacher-explanation-az.md daxilinde layihedeki dusturlar, engine score, sample score, speaker balance, loss, pronunciation, prosody ve readiness mentiqi akademik olmayan dildə izah olundu.
- 2026-03-26: Server migration hazirligi ucun iki yeni sened elave olundu. docs/server-first-access-checklist.md universitet serverine ilk girisde gorulecek isleri ve yoxlamalari sade sekilde toplayir. docs/server-readiness-assessment.md ise layihenin inspection-ready, staging-ready ve full production-ready olmayan hisselerini qisa qiymetlendirir.
- 2026-03-26: Universitet serveri ucun konkret qurasdirma plani yazildi. docs/server-install-plan.md daxilinde OS realligi, package install istiqameti, qovluq qurulusu, Python strategiyasi, PostgreSQL rolu, deployment fazalari ve ilkin runtime prioritetleri sistemlesdirildi.
- 2026-03-26: Universitet serveri ucun ilk package install plani yazildi. docs/server-package-install-plan.md daxilinde minimum apt paketleri, PostgreSQL secimleri, Python strategiyasi, ml-engine ve telegram-bot ucun paket istiqameti, hemcinin hazirda prioritet olmayan cloudinary ve edge-tts hisseleri ayirildi.
- 2026-03-26: Universitet serverinde ilk apt qurasdirma merhelesi icra olundu. git, ffmpeg, python3-venv, python3-pip ve build-essential ugurla qurasdirildi. Server runtime hazirligi ucun ilkin sistem paketleri tamamlandi.
- 2026-03-26: Universitet serverinde PostgreSQL 16, postgresql-client ve postgresql-contrib qurasdirildi. Serverde lokal DB strategiyasi ucun ilkin baza formallasdi ve cluster 16/main yaradildi.
- 2026-03-26: Universitet serverinde runtime yoxlamalari tamamlandi. git, ffmpeg, pip3, python3 venv funksional oldugu tesdiqlendi. PostgreSQL service aktivdir ve psql 16.13 ugurla cavab qaytarir. Server repo setup merhelesine kecmek ucun ilkin baza baximindan hazirdir.
- 2026-03-26: Serverde repo setup merhelesine kecildi. Növbəti addim olaraq layihenin /home/saytimiz/az-speech-system qovlugunda yerlestirilmesi qerari secildi.
- 2026-03-26: Universitet serverinde /home/saytimiz/az-speech-system qovlugu yaradildi ve repo setup ucun esas deployment path kimi secildi.
- 2026-03-26: Git status temizlendi. .venv_xtts, apps/ml-engine/data/tts-home ve artifacts ignore edildi; qalanlar real kod ve docs deyisiklikleridir.
- 2026-03-26: Git push hazirligi ucun butun aktual deyisiklikler stage edildi ve commit oncesi status/stat yoxlamasina kecildi.
- 2026-03-26: Git commit oncesi branch ve remote yoxlandi. Cari branch main, remote origin olaraq tesdiqlendi; restructure-log yeniden stage edildi.
- 2026-03-26: Universitet serverinde repo /home/saytimiz/az-speech-system qovluguna GitHub uzerinden ugurla clone edildi. Qovluq qurulusu apps, data, docs, README.md ve run olaraq tesdiqlendi.
- 2026-03-26: Universitet serverinde Python 3.12 ile ml-engine ucun staging virtual environment yaradildi: /home/saytimiz/az-speech-system/apps/ml-engine/.venv_xtts. Bu, lokal 3.11 runtime-dan ayrica, serverde kontrollu test muhiti kimi secildi.
- 2026-03-26: Universitet serverinde ml-engine staging venv aktivlesdirildi ve Python 3.12.3 uzre pip, setuptools, wheel ugurla yenilendi. Runtime dependency qurasdirma merhelesine kecmek ucun baza Python muhiti hazirlandi.
- 2026-03-26: Universitet serverinde ml-engine ucun baza Python dependency-leri ugurla qurasdirildi: fastapi, uvicorn, pydantic, python-multipart, requests, numpy, soundfile, pydub ve psycopg[binary]. XTTS stack qurasdirilmasindan evvel baza API/audio qati hazirlandi.
- 2026-03-26: Universitet serverinde ml-engine staging runtime ucun orta riskli audio paketleri de ugurla qurasdirildi: webrtcvad-wheels ve torchcodec. Server XTTS stack-inin esas hisselerine kecmek ucun hazir veziyyete geldi.
- 2026-03-26: Universitet serverinde XTTS stack-inin esas paketleri ugurla qurasdirildi. torch 2.5.1, torchaudio 2.5.1 ve transformers 4.41.2 Python 3.12 staging venv daxilinde quruldu. Serverde CPU-only XTTS runtime qurulusu davam edir.
- 2026-03-26: Server blocker: TTS 0.22.0 Python 3.12 ile qurulmadi, XTTS runtime dayandirildi.
- 2026-03-26: Python 3.11 strategiyasi ucun arasdirma merhelesine kecildi. Serverde TTS 0.22.0 blockerinden sonra 3.11 quraşdırma variantlari ayirilacaq.
- 2026-03-26: Serverde XTTS ucun Python 3.11 variantlari sistemlesdirildi. docs/server-python-311-options.md daxilinde deadsnakes PPA, user-space qurulma ve Python 3.12 ile davam etmeme variantlari yazildi; universitet serveri ucun esas tovsiye user-space Python 3.11 secildi.
- 2026-03-27: Universitet serverinde deadsnakes PPA uzerinden Python 3.11 ugurla qurasdirildi. python3.11, python3.11-venv ve python3.11-dev paketleri quruldu; XTTS stack-i ucun lokal islek runtime ile uyğun interpreter serverde elave olundu.
- 2026-03-27: Universitet serverinde Python 3.11 esasli .venv_xtts daxilinde tam XTTS runtime stack ugurla qurasdirildi. requirements-xtts-runtime.txt uzre TTS 0.22.0, torch 2.5.1, torchaudio 2.5.1, transformers 4.41.2 ve diger asiliqlar tamamlandi. Server import ve runtime smoke test merhelesine kecmek ucun hazir veziyyete geldi.
2026-03-27: Universitet serverinde `.venv_xtts` daxilinde `from TTS.api import TTS` smoke testi ugurla kecdi; XTTS import stack serverde islek oldugu tesdiqlendi.
2026-03-27: Universitet serverinde `api/server.py`, `tts/synthesize.py` ve `services/final_engine_service.py` ucun `py_compile` yoxlamasi ugurla kecdi; ml-engine server qaldirma merhelesine hazirdir.
2026-03-27: Universitet serverinde `ml-engine` `python -m uvicorn api.server:app --host 127.0.0.1 --port 5001` ile ugurla qalxdi; startup tamamlandi ve servis 127.0.0.1:5001 uzerinde islemeye basladi.
2026-03-27: Universitet serverinde `http://127.0.0.1:5001/docs` endpointi Python `urllib` ile yoxlanildi ve `200` status qaytardi; ml-engine API cavab verdiyi tesdiqlendi.
2026-03-27: Universitet serverinde `/home/saytimiz/az-speech-system/.env` fayli yaradildi; server ucun Linux `DATA_STORAGE_PATH` ile esas app konfiqurasiya skeleti hazirlandi.
2026-03-27: Universitet serverinde PostgreSQL `postgres` user ucun parol teyin edildi, `az_speech_ml` database yaradildi ve `127.0.0.1:5432` uzerinden parol ile baglanti tesdiqlendi; DB hal-hazirda bos sxem ile baslayir.
2026-03-27: Universitet serverinde `az_speech_ml` database daxilinde esas `users`, `prompts` ve `submissions` cedvelleri yaradildi; layihenin baza metadata sxemi formallasdirilmaga baslandi.
2026-03-27: Universitet serverinde migration SQL fayllari tetbiq olundu; `admin_users`, `processing_jobs`, `training_jobs`, `speaker_profiles` cedvelleri ve prompt seed melumatlari ugurla yaradildi. `\\dt` yoxlamasinda 7 esas cedvel gorundu ve DB sxeminin serverde tam hazir oldugu tesdiqlendi.
2026-03-27: Universitet serverinde DB qurulusundan sonra `ml-engine` restart edildi ve `GET /training/readiness` endpointi ugurla cavab verdi. Netice datasetin hele bos oldugunu gosterdi (`approved_total=0`), amma `ml-engine + PostgreSQL` xettinin serverde islek oldugu tesdiqlendi.
2026-03-27: Universitet serverinde `apps/telegram-bot` ucun Python 3.11 esasli `.venv` yaradildi ve `requirements.txt` dependency-leri ugurla qurasdirildi; bot runtime merhelesine kecide hazir veziyyet aldi.
2026-03-27: Universitet serverinde `apps/telegram-bot` fayllari ucun `py_compile` yoxlamasi ugurla kecdi; `app.py`, `services/config.py`, `services/db.py`, `modules/tts.py` ve `modules/learning.py` sintaksis baximindan saglam tesdiqlendi.
2026-03-27: Universitet serverinde `telegram-bot` `python app.py` ile ugurla qalxdi. `getMe` ve `deleteWebhook` soragulari 200 OK qaytardi, bot `@azlingobot` kimi start oldu ve `Application started` statusuna kecdi.
2026-03-27: Universitet serverinde `ml-engine.service` ve `telegram-bot.service` systemd servisleri yaradildi, `daemon-reload` ve `enable` emeliyyatlari icra olundu. Her iki servis `active (running)` statusu ile systemd uzerinden ugurla start edildi; layihe artiq terminaldan asili olmayan avto-start rejimine kecdi.
2026-03-28: Session memory qeydi: `Linguistic bot` layihəsində son stabil vəziyyət universitet server deploy mərhələsinin tamamlanmasıdır. `ml-engine`, `telegram-bot`, `PostgreSQL`, kök `.env` və `systemd` servisləri serverdə işləkdir. Telegram-dan gələn yeni səslər artıq server storage və DB-yə düşür. Cari növbəti texniki prioritet `duplicate submission protection` qatıdır. Bu qeyd gələcək session-larda `Linguistic bot` ilə digər layihələrin kontekstinin qarışmaması üçün saxlanıldı.

2026-03-31: Female Voice diaqnostikasi edildi. apps/telegram-bot/modules/tts.py daxilinde female secimi hele 'not ready' mesaji qaytarir. apps/ml-engine/tts/synthesize.py daxilinde default_female final female engine hazir olsa final-female-xtts, eks halda aggregated female references ile sintez etmeye calisir. female-dataset-readiness.md tesdiq edir ki, gender secimi, DB persistence, processing/review flow ve aggregated female lookup kod olaraq movcuddur. Hazirki esas catismayan hisseler real approved female dataset ve bundan cixan female final engine hazirligidir.

2026-04-01: Female Voice user-facing blok yumusaldildi. apps/telegram-bot/modules/tts.py daxilinde female secimi artiq oncecoden "hazir deyil" cavabi qaytarmir; male kimi normal secilir ve sintez ucun metn qebul edir. Audio yaranmasa bot female ucun ayrica sert placeholder mesaji yerine ML engine-den gelen real error metnini gosterir. Bu, ilk approved female dataset yarandigi anda user-facing qatin el ile acilmasina ehtiyac olmadan runtime davranisina kecmesini asanlasdirir.

2026-04-01: Server deploy addimlari SSH uzerinden sabitlendi. GitHub HTTPS token problemi aradan qaldirildi, serverde `ssh-keygen -t ed25519`, GitHub SSH key elavesi, `git remote set-url origin git@github.com:Abdulrahim-42/az-linguistic-engine.git` ve `ssh -T git@github.com` ile autentifikasiya quruldu. Daha sonra `git pull origin main` ve `sudo systemctl restart telegram-bot` ile Female Voice user-facing deyisikliyi servere deploy olundu ve `telegram-bot.service` yeniden `active (running)` statusunda tesdiqlendi.

2026-04-01: Is prinsipi qeydi. Bu tarixden sonra her emeliyyat restructure-log.md faylina qeyd olunmalidir ve terminala yazilan komandalarin meqsedleri qisa sekilde istifadeciye izah edilmelidir.

2026-04-01: Path konsolidasiyasi yoxlanildi. Repo kok yolu artiq C:/Users/ASUS/Desktop/text-to-speech kimi tesdiqlendi. Desktop daxilinde k4/text-to-speech qovlugu tapilmadi ve repo daxilinde ona istinad eden hec bir qaliq yol referensi askar edilmedi. Canonical is yolu yalniz Desktop/text-to-speech olaraq saxlanilir.


2026-04-11: Machine Learning səs review heuristikalari yumusaldi. apps/ml-engine/services/processing_service.py daxilinde voiced/noise/speech threshold-lari yenilendi: MIN_VOICED_RATIO, MIN_SPEECH_CONFIDENCE, MIN_SPEECH_BAND_SCORE ve MIN_WEBRTC_SPEECH_RATIO asag salindi; ZCR ve spectral flatness limitleri bir qeder yumusaldi. Eyni zamanda noise_flags ucun manual review heddi 2-den 3-e qaldirildi ve basic validation-dan kecen amma yalniz orta keyfiyyetli séslerin default statusu needs_review yerine approved edildi. Meqsed admin panelde gereksiz needs_review yigilmalarini azaltmaqdir.

2026-04-11: Server deploy ve canli testden sonra Machine Learning modundaki ses review axini daha saglam isledi. Istifadeci testine gore səsler artiq gereksiz olaraq cox vaxt `needs_review`-a dusmur ve sistem praktik olaraq daha rahat isleyir. Bu heuristika yumusalmasi admin paneldeki review yukunu azaltmaq baximindan ugurlu netice verdi.


2026-04-11: Training job status diaqnostikasi edildi. `apps/ml-engine/services/training_service.py` daxilindeki `create_training_job(...)` funksiyasi `training_jobs` cedveline yeni sira elave edib statusu `pending` kimi saxlayir, amma bu job-u avtomatik `running` ve `completed` merhelesine keciren background worker yoxdur. `apps/ml-engine/api/server.py` daxilinde `POST /training/create-job` yalniz queue qeydi yaradir; real training icrasi ise ayrica `POST /training/pipeline/run`, `POST /synthesis/training/prepare`, `POST /synthesis/training/prepare-aggregated/{gender}` ve `POST /synthesis/trainer/run` endpointleri ile el ile basladilir. `apps/ml-engine/services/synthesis_trainer_service.py` daxilindeki `run_synthesis_trainer_stub(...)` de helelik stub/simulated trainer qatidir. Buna gore botda gorunen `pending` training job-lar hal-hazirda normal davranisdir; sistemde avtomatik queue consumer catismir.

2026-04-11: Pending training job problemi ucun avtomatik icra qati elave olundu. `apps/ml-engine/services/training_service.py` daxilinde `create_training_job(...)` artiq job yaradandan sonra onu `running` statusuna kecirir, `run_custom_training_pipeline(...)`, `prepare_synthesis_training_bundle(...)` ve `run_synthesis_trainer_stub(...)` axinini eyni request icinde isledir, sonda ise DB-de `completed` ve ya `failed` statusu yazir. `apps/ml-engine/api/server.py` daxilinde `TrainingJobResult` modeli yeni training path sahleri ile genislendirildi. `apps/telegram-bot/services/ml_engine.py` daxilinde admin panelin training feedback metni de `completed/failed` hallari ucun yenilendi.

2026-04-11: `Synthesis Trainer Status` duymesi son training run-a baglandi. `apps/telegram-bot/modules/admin_panel.py` daxilinde `Training Job Yarat` neticesinden `dataset_version` ve `training_dir` session daxilinde saxlanilir. `apps/telegram-bot/services/ml_engine.py` daxilindeki `fetch_synthesis_trainer_status(...)` helper-i bu deyerleri query param kimi `ML engine` endpointine gonderir. Belelikle status duymesi artiq bos sorğu yox, konkret son trainer run-u uzre melumat almağa calisir.
2026-04-11: Synthesis Trainer Status ucun restart-dayaniqli fallback elave olundu. Session bosdursa bot son completed training job-un dataset_version deyerini training status siyahisindan tapib status endpointine gonderir.
2026-04-11: Kohne tarixi `pending` training job-larin temizlenmesi ucun cleanup addimi hazirlandi. Tovsiye olunan yanaşma bu qeydlari silmek deyil, `failed` statusu ve aciqlayici `error_message` ile baglamaqdir ki, tarixce qorunsun ve yeni avtomatik training job-larla qarisiqlik yaranmasin.
2026-04-11: Female training xettinin cari veziyyeti yeniden diaqnostika edildi. `apps/ml-engine/services/training_service.py`, `apps/ml-engine/services/synthesis_training_service.py`, `apps/ml-engine/services/final_engine_service.py`, `apps/ml-engine/tts/synthesize.py` ve `docs/female-dataset-readiness.md` uzre yoxlama gosterdi ki, female ucun aggregated manifest, prepared inputs, synthesis bundle, trainer status ve final engine state qati kod olaraq movcuddur. Cari esas blocker hele de approved female dataset ve ondan yaranacaq ilk female training artifact-laridir.
2026-04-11: Server yoxlamasinda female dataset blockerinin artiq acildigi tesdiqlendi. PostgreSQL sorgusu `approved_female = 12`, `female_needs_review = 0`, `female_rejected = 2` neticesi qaytardi. Bu, female xettinde əsas problemin data yox, female aggregated training artifact-larinin hele yaradilmamasi oldugunu gosterir. Növbəti addim kimi ilk female aggregated training run-un basladilmasi secildi.
2026-04-11: Female aggregated training run serverde ugurla icra olundu. `POST /training/export-aggregated-manifest/female` ile `female_final_20260411_153235` manifesti, `POST /synthesis/training/prepare-aggregated/female` ile `female_final_20260411_153320` synthesis bundle-i yaradildi. `POST /synthesis/trainer/run?training_dir=...female_final_20260411_153320` trainer run-u `completed` qaytardi. `GET /engine/final/female` neticesinde `status = ready`, `sample_count = 12`, `speaker_count = 1` tesdiqlendi. Növbəti addim kimi live `Female Voice` runtime testi secildi.
2026-04-11: Iki dilli bot strukturu ucun ilk i18n merhelesi basladildi. /start artiq dil secimi ile acilir; main menu, learning ve tts mesajlari az/en strukturuna kecirildi.
2026-04-11: Iki dilli interfeysin Azerbaycan dili metnleri leksik olaraq duzeldildi. `apps/telegram-bot/services/i18n.py` UTF-8 Azerbaycan metnleri ile yeniden quruldu; `apps/telegram-bot/modules/learning.py` daxilinde `Kisi/Qadin` tipli ASCII gender duymeleri i18n qatina kecirildi; `apps/telegram-bot/app.py` daxilindeki admin session metnleri de tercume acarlarina baglandi.
2026-04-11: Azerbaycan dili interfeys temizliyi genislendirildi. `apps/telegram-bot/modules/admin_panel.py`, `apps/telegram-bot/modules/admin_review.py`, `apps/telegram-bot/modules/admin_access.py` ve `apps/telegram-bot/services/ml_engine.py` daxilindeki transliterasiya tipli `kisi/qadin/xeta/secin` metnleri dogru leksik yazilislarla yenilendi. Bot modullari uzre sintaksis yoxlamasi temiz kecdi.
2026-04-12: GitHub tarixcesinde kecmis `.env` commit-lari tapildigi ucun history clean-up merhelesi basladildi. `git filter-repo` movcud olmadigina gore fallback kimi `git filter-branch` ile `.env` butun commit tarixcesinden temizlenir; bu prosesden sonra commit hash-leri deyisecek ve force-push teleb olunacaq.
2026-04-12: Windows Git muhiti `git filter-branch` emrinde texniki olaraq cökduyu ucun fallback strategiyasi secildi. Lokal backup branch yaradildi ve repo cari temiz snapshot-dan `orphan` branch kimi yeniden quruldu. Neticede `main` indi yeni root commit `4fa1c23` uzerinde dayanir; kohnə tarix lokal `backup/pre-history-cleanup-2026-04-12` branch-inde saxlanilir, GitHub-u temizlemek ucun ise force-push lazimdir.
