# Run Guide

## Requirements
- Python `3.11`
- PostgreSQL running
- `.env` configured in the project root

## 1. Start ML Engine
Open a terminal and run:

```powershell
cd C:\Users\ASUS\Desktop\text-to-speech\apps\ml-engine
.\.venv_xtts\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 5001
```

## 2. Start Telegram Bot
Open a second terminal and run:

```powershell
cd C:\Users\ASUS\Desktop\text-to-speech\apps\telegram-bot
.\.venv\Scripts\python.exe app.py
```

## 3. Stop
Close both terminals or press `Ctrl + C` in each one.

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
