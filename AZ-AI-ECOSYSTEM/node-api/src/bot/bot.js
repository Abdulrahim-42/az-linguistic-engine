require("dotenv").config();
const TelegramBot = require("node-telegram-bot-api");
const { generateVoice } = require("../services/audioService");
const { analyze } = require("../services/pythonBridge"); // Import analyze function
const preferences = new Map();

const token = process.env.BOT_TOKEN;
if (!token) {
    console.error("BOT_TOKEN is missing in environment variables!");
}

let bot;
try {
    const mode = (process.env.BOT_UPDATES_MODE || "polling").toLowerCase();
    if (mode === "webhook") {
        const port = parseInt(process.env.WEBHOOK_PORT || "8443", 10);
        const url = process.env.WEBHOOK_URL;
        if (!url) {
            console.error("WEBHOOK_URL is missing!");
        } else {
            bot = new TelegramBot(token, { webHook: { port } });
            bot.setWebHook(`${url}/bot${token}`);
            console.log(`Bot started in WEBHOOK mode on port ${port}`);
        }
    } else {
        bot = new TelegramBot(token, { polling: true });
        console.log("Bot started in POLLING mode");
    }
} catch (e) {
    console.error("Failed to initialize bot:", e);
}

if (bot) {
    bot.onText(/\/start/, (msg) => {
        bot.sendMessage(msg.chat.id, "Salam! Mən Azərbaycan Dili Botuyam. Mənə söz yazın, analiz edim və ya səsləndirim.\n\nKomandalar:\n/voice [kişi|qadın]\n/engine [neural|gtts]\n/speed [0.5-2.0]");
    });

    bot.on("message", async (msg) => {
        const chatId = msg.chat.id;
        try {
            if (!msg.text) return;
            const text = msg.text.trim();
            if (text.length === 0 || text.startsWith("/")) {
                return; 
            }

            console.log(`Received message from ${chatId}: ${text}`);

            // Configuration commands
            const lower = text.toLocaleLowerCase("az");
            if (lower.startsWith("/voice")) {
                const parts = lower.split(/\s+/);
                const v = parts[1];
                let voice;
                if (v === "male" || v === "kişi" || v === "kisi") voice = "male";
                else if (v === "female" || v === "qadın" || v === "qadin") voice = "female";
                else {
                    bot.sendMessage(chatId, "Səs növü: kişi/qadın. Misal: /voice kişi");
                    return;
                }
                const prev = preferences.get(chatId) || {};
                preferences.set(chatId, { ...prev, voice });
                bot.sendMessage(chatId, `Səs növü seçildi: ${voice}`);
                return;
            }

            if (lower.startsWith("/engine")) {
                const parts = lower.split(/\s+/);
                const e = parts[1];
                let engine;
                if (e === "gtts" || e === "default") engine = "gtts";
                else if (e === "custom") engine = "custom";
                else if (e === "neural") engine = "neural";
                else {
                    bot.sendMessage(chatId, "Engine: gtts/custom/neural. Misal: /engine neural");
                    return;
                }
                const prev = preferences.get(chatId) || {};
                preferences.set(chatId, { ...prev, engine });
                bot.sendMessage(chatId, `Engine seçildi: ${engine}`);
                return;
            }

            // 1. Analyze Text (Python)
            bot.sendChatAction(chatId, "typing");
            try {
                const analysisResults = await analyze(text);
                if (Array.isArray(analysisResults)) {
                    let response = "";
                    analysisResults.forEach(w => {
                        response += `📖 **Söz**: ${w.word}\n`;
                        response += `ROOT: ${w.root || "-"}\n`;
                        response += `SUFFIXES: ${w.suffixes ? w.suffixes.join("+") : "-"}\n`;
                        response += `SYLLABLES: ${w.syllables ? w.syllables.join("-") : "-"}\n`;
                        response += `PHONEMES: /${w.phonemes ? w.phonemes.join("") : ""}/\n\n`;
                    });
                    await bot.sendMessage(chatId, response, { parse_mode: "Markdown" });
                }
            } catch (analyzeErr) {
                console.error("Analysis Error:", analyzeErr);
                // Don't stop, proceed to TTS
            }

            // 2. Generate Voice
            const pref = preferences.get(chatId) || {};
            bot.sendChatAction(chatId, "upload_voice");
            
            const voiceUrl = await generateVoice(text, { 
                engine: pref.engine, 
                voice: pref.voice, 
                speed: pref.speed, 
                pitch: pref.pitch 
            });
            await bot.sendVoice(chatId, voiceUrl);

        } catch (err) {
            console.error("Bot Error:", err);
            bot.sendMessage(chatId, "Xəta baş verdi: " + err.message);
        }
    });

    bot.on("polling_error", (error) => {
        console.error("Polling Error:", error.code, error.message);
    });
}
