from fastapi import FastAPI
from pydantic import BaseModel
import base64, os
# from services.analyzer_service import analyze_text # Hələlik deaktiv edə bilərik və ya saxlayarıq
# tts modulunu çağırırıq
# Qeyd: synthesize.py faylı tts qovluğundadır.
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    from tts.synthesize import synthesize_voice
    TTS_AVAILABLE = True
except ImportError as e:
    print(f"TTS import xətası: {e}")
    TTS_AVAILABLE = False
    
from services.analyzer_service import analyze_text

class TTSReq(BaseModel):
    text: str
    voice: str = "female" # female.wav və ya male.wav
    speed: float = 1.0
    pitch: float = 1.0

class AnalyzeReq(BaseModel):
    text: str

app = FastAPI()

@app.post("/tts")
def tts(req: TTSReq):
    text = req.text
    voice = req.voice # "female" or "male"
    
    # Base directory
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # Check for user recorded voice first (Voice Cloning)
    wavs_dir = os.path.join(base_dir, "..", "datasets", "speech_corpus", "wavs")
    user_voice_files = []
    
    if os.path.exists(wavs_dir):
        # Collect all az_*.wav files for better quality cloning
        user_voice_files = [os.path.join(wavs_dir, f) for f in os.listdir(wavs_dir) if f.startswith("az_") and f.endswith(".wav")]
        user_voice_files.sort() # Ensure consistent order
    
    if user_voice_files:
        speaker_wav = user_voice_files # Pass list of files
        print(f"Using {len(user_voice_files)} user voice samples for cloning.")
    else:
        # Fallback to default voices
        speaker_wav = os.path.join(base_dir, "tts", "voices", f"{voice}.wav")
        # Əgər səs faylı yoxdursa
        if not os.path.exists(speaker_wav):
             print(f"Xəbərdarlıq: {speaker_wav} tapılmadı!")
             return {"audio_base64": "", "mime": "audio/wav", "error": "Speaker file not found"}

    if TTS_AVAILABLE:
        try:
            audio_file, engine_type = synthesize_voice(text, speaker_wav)
            
            if audio_file and os.path.exists(audio_file):
                with open(audio_file, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("utf-8")
                
                # Faylı silmək olar, amma hələlik saxlayaq debug üçün
                os.remove(audio_file)
                
                return {"audio_base64": b64, "mime": "audio/wav", "engine": engine_type}
        except Exception as e:
            print(f"Synthesis error: {e}")
            
    return {"audio_base64": "", "mime": "audio/wav", "error": "TTS failed", "engine": "none"}

@app.post("/analyze")
def analyze(req: AnalyzeReq):
    text = req.text
    return analyze_text(text)

