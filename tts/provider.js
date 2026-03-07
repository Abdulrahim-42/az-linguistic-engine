const gtts = require("google-tts-api");
const fs = require("fs");
const path = require("path");
const { synthesize } = require("./neuralClient");

async function generateVoice(text, options = {}) {
  const engine = options.engine || "gtts";
  const voice = options.voice || "female";
  if (engine === "neural") {
    return await synthesize(text, options);
  }
  if (engine === "custom") {
    const base = path.join(process.cwd(), "assets", "custom", voice);
    const candidate = path.join(base, "sample.ogg");
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  const slow = options.speed && options.speed < 1 ? true : false;
  const url = gtts.getAudioUrl(text, {
    lang: "tr",
    slow
  });
  return url;
}

module.exports = { generateVoice };
