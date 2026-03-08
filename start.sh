#!/bin/bash

# Start Python Engine in background
cd AZ-AI-ECOSYSTEM/python-engine
pip install -r requirements.txt
export PYTHONPATH="."
python -m uvicorn api.server:app --host 0.0.0.0 --port 5001 &

# Start Node API in foreground
cd ../node-api
npm install
node src/index.js
