from fastapi import FastAPI
from pydantic import BaseModel
import base64, os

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
    path = os.path.join(os.getcwd(), "datasets", "speech_corpus", req.voice, "sample.ogg")
    if os.path.exists(path):
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return {"audio_base64": b64, "mime": "audio/ogg"}
    return {"audio_base64": "", "mime": "audio/ogg"}

@app.post("/analyze")
def analyze(req: AnalyzeReq):
    text = req.text
    tokens = [t for t in text.split() if t]
    return {"tokens": tokens, "root": "", "suffix": "", "phonemes": []}
