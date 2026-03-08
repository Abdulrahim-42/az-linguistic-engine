
# Usage Guide: Azerbaijani Linguistic Engine

This project provides a comprehensive NLP pipeline for Azerbaijani language, including tokenization, syllable splitting, phoneme generation, morphological analysis, and text-to-speech (TTS) integration.

## Architecture (Monorepo)

- **node-api/**: Node.js/Express API gateway and Telegram bot.
- **python-engine/**: FastAPI server providing core NLP and TTS functionalities.
- **datasets/**: Directory for speech corpus and other data resources.
- **docker/**: Dockerfiles for containerized deployment.

## Getting Started

### Prerequisites

- Node.js (v14+)
- Python (3.9+)
- Docker (optional, for containerized run)

### Running Locally

1. **Start Python Engine**
   ```bash
   cd AZ-AI-ECOSYSTEM/python-engine
   pip install -r requirements.txt
   python -m uvicorn api.server:app --host 0.0.0.0 --port 5000 --reload
   ```

2. **Start Node API & Bot**
   ```bash
   cd AZ-AI-ECOSYSTEM/node-api
   npm install
   # Set environment variables in .env or shell
   # export BOT_TOKEN=your_token
   # export TTS_API_URL=http://localhost:5000/tts
   # export NLP_API_URL=http://localhost:5000/analyze
   # export NODE_PORT=3000
   npm start
   ```

   **Qeyd:** `npm start` əmri həm API serverini, həm də Telegram botunu (`src/bot/bot.js`) avtomatik işə salır. Bot ayrıca proses kimi deyil, Node tətbiqinin içində modul kimi yüklənir.

### Running with Docker

```bash
cd AZ-AI-ECOSYSTEM
docker-compose up --build
```

## API Endpoints (Python Engine)

- **POST /analyze**
  - Input: `{"text": "Azərbaycan dili"}`
  - Output: Detailed linguistic analysis (tokens, syllables, phonemes, root, suffixes).

- **POST /tts**
  - Input: `{"text": "Salam", "voice": "female"}`
  - Output: Audio file (base64 encoded) or path.

## Morphology & Lemmas

- **Suffixes**: Over 300 Azerbaijani suffixes are defined in `python-engine/data/suffixes.json`.
- **Lemmatization**: Basic dictionary-based lemmatization in `python-engine/nlp/lemma.py`. Extend `LEMMAS` dictionary for more coverage.

## Project Structure

- `AZ-AI-ECOSYSTEM/python-engine/nlp/`: Core linguistic modules.
- `AZ-AI-ECOSYSTEM/node-api/src/bot/`: Telegram bot logic.

## Contribution

1. Add new suffixes to `suffixes.json`.
2. Improve G2P rules in `phoneme.py`.
3. Expand lemma dictionary in `lemma.py`.
