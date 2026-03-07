const http = require("http");
const https = require("https");
const { URL } = require("url");
const fs = require("fs");
const path = require("path");

function request(url, payload) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const lib = u.protocol === "https:" ? https : http;
    const data = JSON.stringify(payload);
    const opts = {
      method: "POST",
      hostname: u.hostname,
      port: u.port || (u.protocol === "https:" ? 443 : 80),
      path: u.pathname + (u.search || ""),
      headers: {
        "Content-Type": "application/json",
        "Content-Length": Buffer.byteLength(data)
      }
    };
    const req = lib.request(opts, (res) => {
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => {
        const buf = Buffer.concat(chunks);
        const ct = res.headers["content-type"] || "";
        if (ct.includes("application/json")) {
          try {
            const json = JSON.parse(buf.toString("utf8"));
            resolve({ type: "json", json });
          } catch (e) {
            reject(e);
          }
        } else {
          resolve({ type: "binary", buf, ct });
        }
      });
    });
    req.on("error", reject);
    req.write(data);
    req.end();
  });
}

async function synthesize(text, options = {}) {
  const url = process.env.TTS_API_URL || "http://localhost:5000/tts";
  const body = {
    text,
    voice: options.voice || "female",
    speed: options.speed || 1.0,
    pitch: options.pitch || 1.0
  };
  const res = await request(url, body);
  if (res.type === "json") {
    const j = res.json;
    if (j.audio_url) return j.audio_url;
    if (j.audio_base64) {
      const mime = j.mime || "audio/ogg";
      const ext = mime.includes("wav") ? ".wav" : mime.includes("mp3") ? ".mp3" : ".ogg";
      const dir = path.join(process.cwd(), "tmp");
      if (!fs.existsSync(dir)) fs.mkdirSync(dir);
      const file = path.join(dir, `tts-${Date.now()}${ext}`);
      const bin = Buffer.from(j.audio_base64, "base64");
      fs.writeFileSync(file, bin);
      return file;
    }
    throw new Error("Invalid JSON response from neural TTS");
  } else {
    const ct = res.ct || "audio/ogg";
    const ext = ct.includes("wav") ? ".wav" : ct.includes("mp3") ? ".mp3" : ".ogg";
    const dir = path.join(process.cwd(), "tmp");
    if (!fs.existsSync(dir)) fs.mkdirSync(dir);
    const file = path.join(dir, `tts-${Date.now()}${ext}`);
    fs.writeFileSync(file, res.buf);
    return file;
  }
}

module.exports = { synthesize }
