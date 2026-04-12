# Azerbaijani Speech System Architecture

## Product Goal
Build one unified Telegram bot for Azerbaijani speech technology with two connected modes:

1. `Machine Learning / Speech Learning`
2. `Text to Speech`

The second mode must depend on what the first mode has learned.

## Core Product Logic

### 1. Machine Learning / Speech Learning
This mode collects supervised speech data from Telegram users.

Flow:
- bot sends Azerbaijani prompt text
- user reads that text and sends a Telegram voice message
- system stores:
  - user identity metadata
  - prompt text
  - raw audio
  - processed audio
  - submission metadata
- ML engine later uses these text-audio pairs for training

This mode is responsible for helping the system learn:
- pronunciation patterns
- intonation
- Azerbaijani lexicon
- morphology
- syntax
- phonetics
- speaker differences such as male and female voice characteristics

### 2. Text to Speech
This mode is the inference layer.

Flow:
- user sends text to the bot
- bot sends that text to the ML engine
- ML engine uses trained Azerbaijani speech knowledge
- engine returns synthesized audio
- bot sends the generated voice back to the user

Important rule:
- TTS must not be treated as an isolated utility
- TTS is an output layer built on the learned Azerbaijani speech system
- final product output should converge to:
  - one aggregated Azerbaijani male voice
  - one aggregated Azerbaijani female voice
- per-user learned profiles are intermediate training signals, not the final product target

## System Layers

### Layer 1: Bot Layer
Location:
- `apps/telegram-bot`

Responsibilities:
- Telegram interaction
- mode selection
- prompt delivery
- voice collection
- text submission for TTS
- returning generated audio to the user

### Layer 2: Data Collection Layer
Location:
- `data/telegram-collector-dataset`

Responsibilities:
- storing raw audio
- storing processed audio
- storing prompt data
- storing sample metadata

Current storage model:
- audio files in storage path
- metadata in PostgreSQL

### Layer 3: ML Engine Layer
Location:
- `apps/ml-engine`

Responsibilities:
- preprocessing
- dataset preparation
- linguistic analysis pipeline
- model training
- gender-aggregated TTS inference
- future STT and related speech tasks

### Layer 4: Database Layer
Current database:
- PostgreSQL

Responsibilities:
- users
- prompts
- submissions
- processing status
- future training jobs
- future model registry

Database rule:
- database stores metadata, not the audio binary itself

## Azerbaijani Language Learning Scope
The system should be designed to learn and support:
- phonetics
- phonology-related pronunciation behavior
- morphology
- syntax
- lexical usage
- intonation
- punctuation-aware reading behavior
- sentence rhythm
- male and female speaker characteristics
- aggregated male/female target voice behavior

## Current Data Contract

### Audio Storage
- `raw/`: original Telegram voice audio
- `processed/`: normalized WAV audio for ML pipeline

### Metadata Storage
- local metadata files for fallback and inspection
- PostgreSQL for structured application metadata

### Storage Strategy
Current:
- local storage path controlled by `.env`

Future:
- university server storage

Migration principle:
- change storage configuration, not core application logic

## Future Training Pipeline

### Stage 1: Collection
- collect text-audio pairs
- collect speaker metadata
- validate audio quality

### Stage 2: Preprocessing
- normalize audio
- resample audio
- clean metadata
- align prompt text with samples

### Stage 3: Linguistic Processing
- analyze phonetic behavior
- analyze morphological patterns
- analyze syntactic reading behavior
- prepare training-ready structured data

### Stage 4: Model Training
- export approved dataset manifest
- export aggregated gender training manifest for final male/female voice targets
- prepare training inputs from approved manifest
- prepare aggregated final-gender inputs for final male/female engine targets
- run custom pipeline on prepared inputs
- prepare aggregated synthesis training bundle for final male/female engine targets
- prepare custom synthesis training bundle
- initialize custom synthesis trainer state
- track epoch and batch accounting
- resume from checkpoint state
- write loss and quality metric placeholders
- derive speaker-aware batch plans from prepared approved samples
- write trainer-derived speaker stability metrics back into learned voice memory
- train aggregated Azerbaijani speech models
- merge approved same-gender speaker data into final male/female voice directions
- support future TTS and STT pipelines

### Stage 5: Inference
- receive user text
- select final synthesis profile
- resolve final male/female engine state
- optionally use learned profiles only for internal validation/debugging
- generate Azerbaijani speech output

## Architectural Principles
- one bot, not separate disconnected bots
- learning mode and TTS mode must stay connected
- Azerbaijani language rules are a first-class system goal
- storage must be replaceable
- database must stay metadata-focused
- future university server migration must require minimal code change

## Current Main Paths
- `apps/telegram-bot/app.py`
- `apps/telegram-bot/modules/learning.py`
- `apps/telegram-bot/modules/tts.py`
- `apps/ml-engine`
- `data/telegram-collector-dataset`
- `docs/dataset-schema.md`
- `docs/storage-setup.md`

## Next Recommended Engineering Steps
1. Define ML-engine API contracts for:
   - preprocessing
   - training job creation
   - custom pipeline run
   - TTS inference
2. Connect Telegram bot TTS mode to ML-engine endpoint.
3. Add processing and training tables in PostgreSQL.
4. Add quality-control and validation rules for collected audio.
5. Prepare storage migration plan for the future university server.
