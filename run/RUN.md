# Run Guide (Linux / Ubuntu)

## Requirements
- Python `3.12` (system `python3`)
- `ffmpeg`
- PostgreSQL running
- `.env` configured in the project root

## 0. One-time system setup

```bash
sudo apt-get update
sudo apt-get install -y python3.12-venv python3.12-dev ffmpeg postgresql postgresgresql-contrib
```

## 1. Create the virtual environments

```bash
cd apps/ml-engine
python3 -m venv .venv312
.venv312/bin/pip install -U pip
.venv312/bin/pip install -r requirements-lite.txt

cd ../telegram-bot
python3 -m venv .venv312
.venv312/bin/pip install -U pip
.venv312/bin/pip install -r requirements.txt
```

> `requirements-lite.txt` is the Python 3.12 runtime (no Coqui XTTS).
> The full XTTS stack stays in `requirements-xtts-runtime.txt` and needs Python 3.11.

## 2. Database (once)

```bash
sudo -u postgres psql -c "CREATE ROLE az_speech LOGIN PASSWORD 'CHANGE_ME';"
sudo -u postgres psql -c "CREATE DATABASE az_speech_ml OWNER az_speech;"

export PGPASSWORD='CHANGE_ME'
psql -h 127.0.0.1 -U az_speech -d az_speech_ml -f docs/local-base-schema.sql
for f in db-storage-migration speaker-profiles-migration admin-auth-migration \
         admin-role-user-management-migration processing-training-jobs-migration \
         seed-prompts; do
  psql -h 127.0.0.1 -U az_speech -d az_speech_ml -f docs/$f.sql
done
```

## 3. Start ML Engine

Open a terminal and run:

```bash
cd apps/ml-engine
.venv312/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port 5001
```

Check: <http://127.0.0.1:5001/docs>

## 4. Start Telegram Bot

Open a second terminal and run:

```bash
cd apps/telegram-bot
.venv312/bin/python app.py
```

## 5. Stop

Press `Ctrl + C` in both terminals.

## Telegram Test Flow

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

TTS note: on the Python 3.12 runtime synthesis uses the Edge-TTS Azerbaijani
voices (`az-AZ-BabekNeural` / `az-AZ-BanuNeural`) automatically whenever the
XTTS engine or its reference audio is not available.
