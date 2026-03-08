const http = require("http");
const https = require("https");
const { URL } = require("url");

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
        
        if (res.statusCode >= 400) {
            reject(new Error(`Request failed with status ${res.statusCode}: ${buf.toString()}`));
            return;
        }

        if (ct.includes("application/json")) {
          try {
            const json = JSON.parse(buf.toString("utf8"));
            resolve(json);
          } catch (e) {
            reject(new Error("Failed to parse JSON response: " + e.message));
          }
        } else {
          resolve({ audio_binary: buf, content_type: ct });
        }
      });
    });
    
    req.on("error", (err) => {
        reject(new Error(`Network error to ${url}: ${err.message}`));
    });
    
    req.write(data);
    req.end();
  });
}

async function synthesize(text, options = {}) {
  // Default to port 5001 to match Python server configuration
  const url = process.env.TTS_API_URL || "http://localhost:5001/tts";
  const body = { text, voice: options.voice || "female", speed: options.speed || 1.0, pitch: options.pitch || 1.0 };
  const res = await request(url, body);
  return res;
}

async function analyze(text) {
  // Default to port 5001 to match Python server configuration
  const url = process.env.NLP_API_URL || "http://localhost:5001/analyze";
  const body = { text };
  const res = await request(url, body);
  return res;
}

module.exports = { synthesize, analyze }
