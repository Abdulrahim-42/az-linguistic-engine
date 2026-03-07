require("dotenv").config();
const TelegramBot = require("node-telegram-bot-api");
const { generateVoice } = require("../services/audioService");
const preferences = new Map();
const token = process.env.BOT_TOKEN;
if (!token) process.exit(1);
let bot;
const mode = (process.env.BOT_UPDATES_MODE || "polling").toLowerCase();
if (mode === "webhook") {
  const port = parseInt(process.env.WEBHOOK_PORT || "8443", 10);
  const url = process.env.WEBHOOK_URL;
  if (!url) process.exit(1);
  bot = new TelegramBot(token, { webHook: { port } });
  bot.setWebHook(`${url}/bot${token}`);
} else {
  bot = new TelegramBot(token, { polling: true });
}
bot.on("message", async (msg) => {
  try {
    if (!msg.text) return;
    const chatId = msg.chat.id;
    const text = msg.text.trim();
    if (text.length === 0) {
      return;
    }
    const lower = text.toLocaleLowerCase("az");
    if (lower.startsWith("/voice")) {
      const parts = lower.split(/\s+/);
      const v = parts[1];
      let voice;
      if (v === "male" || v === "kişi" || v === "kisi") voice = "male";
      else if (v === "female" || v === "qadın" || v === "qadin") voice = "female";
      else return;
      const prev = preferences.get(chatId) || {};
      preferences.set(chatId, { ...prev, voice });
      return;
    }
    if (lower.startsWith("/speed")) {
      const parts = lower.split(/\s+/);
      const s = parseFloat(parts[1]);
      if (isNaN(s) || s <= 0 || s > 2) return;
      const prev = preferences.get(chatId) || {};
      preferences.set(chatId, { ...prev, speed: s });
      return;
    }
    if (lower.startsWith("/pitch")) {
      const parts = lower.split(/\s+/);
      const p = parseFloat(parts[1]);
      if (isNaN(p) || p < 0.5 || p > 2) return;
      const prev = preferences.get(chatId) || {};
      preferences.set(chatId, { ...prev, pitch: p });
      return;
    }
    if (lower.startsWith("/engine")) {
      const parts = lower.split(/\s+/);
      const e = parts[1];
      let engine;
      if (e === "gtts" || e === "default") engine = "gtts";
      else if (e === "custom") engine = "custom";
      else if (e === "neural") engine = "neural";
      else return;
      const prev = preferences.get(chatId) || {};
      preferences.set(chatId, { ...prev, engine });
      return;
    }
    const pref = preferences.get(chatId) || {};
    const voiceUrl = await generateVoice(text, { engine: pref.engine, voice: pref.voice, speed: pref.speed, pitch: pref.pitch });
    await bot.sendVoice(chatId, voiceUrl);
  } catch (err) {}
});
bot.on("polling_error", () => {});
