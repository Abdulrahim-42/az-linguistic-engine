# Telegram Collector Dataset Schema

## Purpose
This dataset stores Azerbaijani speech samples collected from Telegram users for future STT/TTS and linguistic model training.

## Structure
```text
data/telegram-collector-dataset/
  raw/
  processed/
  metadata/
    users.json
    records.csv
  prompts/
    sentences.txt
```

## Directory Rules
- `raw/`: original Telegram voice files before conversion
- `processed/`: normalized WAV files prepared for model pipelines
- `metadata/users.json`: user registration/profile state
- `metadata/records.csv`: sample-level submission registry
- `prompts/sentences.txt`: prompts shown to users

## records.csv fields
- `id`: unique record id
- `speaker_id`: stable speaker identifier
- `gender`: declared speaker gender
- `text`: prompt text read by the user
- `raw_path`: original Telegram audio path
- `processed_path`: normalized WAV path
- `audio_url`: external storage URL if uploaded
- `date`: collection timestamp

## Database Timing
Database integration should happen after:
1. prompt flow is stable
2. collector metadata fields are stable
3. training pipeline consumes this structure without frequent path changes
