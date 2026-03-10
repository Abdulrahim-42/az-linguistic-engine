const { synthesize } = require("./pythonBridge");
const gtts = require("google-tts-api"); // We might need 'google-tts-api' to get URL, but let's implement manual download
const fs = require("fs");
const path = require("path");
const https = require("https");

// Helper to download file
function downloadFile(url, dest) {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(dest);
    https.get(url, (response) => {
      if (response.statusCode !== 200) {
        return reject(new Error(`Failed to download: ${response.statusCode}`));
      }
      response.pipe(file);
      file.on('finish', () => {
        file.close(resolve);
      });
    }).on('error', (err) => {
      fs.unlink(dest, () => {});
      reject(err);
    });
  });
}

async function generateVoice(text, options = {}) {
  // Default to "neural" to use our Python backend with edge-tts
  const engine = options.engine || "neural";
  const voice = options.voice || "female"; // female = Banu, male = Babek

  if (engine === "neural") {
    try {
        const res = await synthesize(text, { ...options, voice });
        
        if (res.audio_base64) {
          // If we got base64, save it
          const mime = res.mime || "audio/mpeg";
          const ext = mime.includes("wav") ? ".wav" : mime.includes("ogg") ? ".ogg" : ".mp3";
          
          const dir = path.join(process.cwd(), "tmp");
          if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
          
          const filename = `tts-${Date.now()}${ext}`;
          const filePath = path.join(dir, filename);
          
          fs.writeFileSync(filePath, Buffer.from(res.audio_base64, "base64"));
          return { filePath, engineType: res.engine || "neural" }; // Return object with metadata
        }
    } catch (e) {
        console.error("Neural TTS failed, falling back to GTTS:", e.message);
        // Fallback to GTTS if Python backend fails
    }
  }

  // Fallback or explicit GTTS
  const slow = options.speed && options.speed < 1 ? true : false;
  try {
    // Get URL first
    const url = gtts.getAudioUrl(text, { lang: "az", slow, host: 'https://translate.google.com' });
    
    // Download it to a temp file
    const dir = path.join(process.cwd(), "tmp");
    if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
    
    const filename = `gtts-${Date.now()}.mp3`;
    const filePath = path.join(dir, filename);
    
    await downloadFile(url, filePath);
    return { filePath, engineType: "gtts" }; // Return object
  } catch (e) {
      console.error("GTTS failed:", e.message);
      return null;
  }
}

module.exports = { generateVoice };
