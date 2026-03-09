from fastapi import FastAPI
from pydantic import BaseModel
import base64, os, tempfile
import edge_tts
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
async def tts(req: TTSReq):
    # Select voice (default to female/Banu)
    voice = "az-AZ-BabekNeural" if req.voice == "male" else "az-AZ-BanuNeural"
    
    # Configure rate and pitch
    # edge-tts expects rate/pitch as string like "+0%" or "-10Hz"
    rate_val = int((req.speed - 1.0) * 100)
    rate_str = f"{rate_val:+d}%"
    
    pitch_val = int((req.pitch - 1.0) * 100)
    pitch_str = f"{pitch_val:+d}Hz"

    communicate = edge_tts.Communicate(req.text, voice, rate=rate_str, pitch=pitch_str)
    
    # Save to temporary file then read back
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as fp:
        tmp_path = fp.name
    
    try:
        await communicate.save(tmp_path)
        with open(tmp_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return {"audio_base64": b64, "mime": "audio/mpeg"}
    except Exception as e:
        print(f"TTS Error: {e}")
        return {"audio_base64": "", "mime": "audio/mpeg"}
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@app.post("/analyze")
def analyze(req: AnalyzeReq):
    text = req.text
    return analyze_text(text)
