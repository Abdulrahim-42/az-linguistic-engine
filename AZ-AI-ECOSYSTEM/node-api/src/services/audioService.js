const { synthesize } = require("./pythonBridge");
const gtts = require("google-tts-api");
const fs = require("fs");
const path = require("path");

async function generateVoice(text, options = {}) {
  // Default to "neural" to use our Python backend with edge-tts
  const engine = options.engine || "neural";
  const voice = options.voice || "female"; // female = Banu, male = Babek

  if (engine === "neural") {
    try {
        const res = await synthesize(text, { ...options, voice });
        
        if (res.audio_base64) {
          const mime = res.mime || "audio/mpeg";
          const ext = mime.includes("wav") ? ".wav" : mime.includes("ogg") ? ".ogg" : ".mp3";
          
          const dir = path.join(process.cwd(), "tmp");
          if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
          
          const filename = `tts-${Date.now()}${ext}`;
          const filePath = path.join(dir, filename);
          
          fs.writeFileSync(filePath, Buffer.from(res.audio_base64, "base64"));
          return filePath; // Return local file path
        }
    } catch (e) {
        console.error("Neural TTS failed, falling back to GTTS:", e);
        // Fallback to GTTS if Python backend fails
    }
  }

  // Fallback or explicit GTTS
  const slow = options.speed && options.speed < 1 ? true : false;
  // Using 'tr' because 'az' might not be supported well in standard gTTS, but let's check.
  // Actually gTTS supports 'az' (Azerbaijani). Let's use 'az'.
  try {
    const url = gtts.getAudioUrl(text, { lang: "az", slow, host: 'https://translate.google.com' });
    return url;
  } catch (e) {
      console.error("GTTS failed:", e);
      return null;
  }
}

module.exports = { generateVoice };
