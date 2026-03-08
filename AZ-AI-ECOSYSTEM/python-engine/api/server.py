from fastapi import FastAPI
from pydantic import BaseModel
import base64, os
from services.analyzer_service import analyze_text

class TTSReq(BaseModel):
    text: str
    voice: str = "female"
    speed: float = 1.0
    pitch: float = 1.0

class AnalyzeReq(BaseModel):
    text: str

app = FastAPI()

@app.post("/tts")
def tts(req: TTSReq):
    # This path assumes running from AZ-AI-ECOSYSTEM/python-engine/
    # If running from root, adjust accordingly.
    # The user instruction suggests python-engine structure.
    # We will assume execution from python-engine directory or handle paths relatively.
    path = os.path.join("..", "datasets", "speech_corpus", req.voice, "sample.ogg")
    if not os.path.exists(path):
        # Fallback for Docker or different cwd
        path = os.path.join("datasets", "speech_corpus", req.voice, "sample.ogg")
    
    if os.path.exists(path):
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return {"audio_base64": b64, "mime": "audio/ogg"}
    return {"audio_base64": "", "mime": "audio/ogg"}

@app.post("/analyze")
def analyze(req: AnalyzeReq):
    text = req.text
    return analyze_text(text)
