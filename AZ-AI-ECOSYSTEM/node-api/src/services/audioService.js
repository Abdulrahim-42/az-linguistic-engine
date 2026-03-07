const gtts = require("google-tts-api");
const fs = require("fs");
const path = require("path");
const { synthesize } = require("./pythonBridge");
async function generateVoice(text, options = {}) {
  const engine = options.engine || "gtts";
  const voice = options.voice || "female";
  if (engine === "neural") {
    const res = await synthesize(text, options);
    if (res.audio_url) return res.audio_url;
    if (res.audio_base64) {
      const mime = res.mime || "audio/ogg";
      const ext = mime.includes("wav") ? ".wav" : mime.includes("mp3") ? ".mp3" : ".ogg";
      const dir = path.join(process.cwd(), "tmp");
      if (!fs.existsSync(dir)) fs.mkdirSync(dir);
      const file = path.join(dir, `tts-${Date.now()}${ext}`);
      fs.writeFileSync(file, Buffer.from(res.audio_base64, "base64"));
      return file;
    }
    if (res.audio_binary) {
      const ct = res.content_type || "audio/ogg";
      const ext = ct.includes("wav") ? ".wav" : ct.includes("mp3") ? ".mp3" : ".ogg";
      const dir = path.join(process.cwd(), "tmp");
      if (!fs.existsSync(dir)) fs.mkdirSync(dir);
      const file = path.join(dir, `tts-${Date.now()}${ext}`);
      fs.writeFileSync(file, res.audio_binary);
      return file;
    }
  }
  if (engine === "custom") {
    const base = path.join(process.cwd(), "assets", "custom", voice);
    const candidate = path.join(base, "sample.ogg");
    if (fs.existsSync(candidate)) return candidate;
  }
  const slow = options.speed && options.speed < 1 ? true : false;
  const url = gtts.getAudioUrl(text, { lang: "tr", slow });
  return url;
}
module.exports = { generateVoice }
