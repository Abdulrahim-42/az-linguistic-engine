require("dotenv").config();
const TelegramBot = require("node-telegram-bot-api");
const { generateVoice } = require("../services/audioService");
const { analyze } = require("../services/pythonBridge");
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
            if (text.length === 0) return;

            if (text.startsWith("/start")) return;

            console.log(`Received message from ${chatId}: ${text}`);

            const lower = text.toLocaleLowerCase("az");

            // --- COMMAND HANDLING ---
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
            
            if (lower.startsWith("/speed")) {
                const parts = lower.split(/\s+/);
                const s = parseFloat(parts[1]);
                if (isNaN(s) || s <= 0 || s > 2) {
                    bot.sendMessage(chatId, "Sürət 0.5–2 arası olmalıdır. Misal: /speed 1.0");
                    return;
                }
                const prev = preferences.get(chatId) || {};
                preferences.set(chatId, { ...prev, speed: s });
                bot.sendMessage(chatId, `Sürət yeniləndi: ${s}`);
                return;
            }

            if (text.startsWith("/")) return;

            // Inform user we are working (for long texts)
            if (text.split(" ").length > 3) {
                 await bot.sendMessage(chatId, "Uzun mətn emal edilir... (30-60 saniyə çəkə bilər) ⏳");
            }

            // 1. Analyze Text (Python)
            // We use 'await' here so bot sends text analysis FIRST
            try {
                await bot.sendChatAction(chatId, "typing"); // Show typing status
                console.log(`Analyzing text: "${text}"`);
                
                const analysisResults = await analyze(text);
                // console.log("Analysis results received:", JSON.stringify(analysisResults).substring(0, 100) + "...");
                
                if (Array.isArray(analysisResults) && analysisResults.length > 0) {
                    let response = "";
                    analysisResults.forEach(w => {
                        // Escape Markdown characters to avoid 400 Bad Request
                        const safeWord = (w.word || "").replace(/[_*[\]()~`>#+\-=|{}.!]/g, '\\$&');
                        const safeRoot = (w.root || "-").replace(/[_*[\]()~`>#+\-=|{}.!]/g, '\\$&');
                        const safeSuffixes = (w.suffixes && w.suffixes.length ? w.suffixes.join("+") : "-").replace(/[_*[\]()~`>#+\-=|{}.!]/g, '\\$&');
                        const safeSyllables = (w.syllables ? w.syllables.join("-") : "-").replace(/[_*[\]()~`>#+\-=|{}.!]/g, '\\$&');
                        
                        response += `📖 *Söz*: ${safeWord}\n`;
                        response += `ROOT: \`${safeRoot}\`\n`;
                        response += `SUFFIXES: \`${safeSuffixes}\`\n`;
                        response += `SYLLABLES: \`${safeSyllables}\`\n`;
                        response += `PHONEMES: /${w.phonemes ? w.phonemes.join("") : ""}/\n`;
                        response += `STRESS (Vurğu): ${w.stress_index}-ci heca\n\n`;
                    });
                    
                    // Send text analysis and WAIT for it to be sent
                    try {
                        await bot.sendMessage(chatId, response, { parse_mode: "MarkdownV2" });
                    } catch (mdError) {
                         console.error("Markdown Send Error:", mdError.message);
                         // Fallback to plain text if Markdown fails
                         await bot.sendMessage(chatId, response.replace(/[*`\\]/g, ''));
                    }

                } else {
                   console.log("Analysis returned empty array or invalid format");
                   await bot.sendMessage(chatId, "Analiz nəticəsi boş oldu.");
                }
            } catch (analyzeErr) {
                console.error("Analysis Error:", analyzeErr);
                await bot.sendMessage(chatId, "Mətn analizi zamanı xəta baş verdi: " + analyzeErr.message);
            }

            // 2. Generate Voice (after text is sent)
            const pref = preferences.get(chatId) || {};
            bot.sendChatAction(chatId, "upload_voice");
            
            console.log(`Generating voice for: ${text}`);
            const result = await generateVoice(text, { 
                engine: pref.engine, 
                voice: pref.voice, 
                speed: pref.speed, 
                pitch: pref.pitch 
            });
            
            // Handle new object return format { filePath, engineType } or legacy filePath
            let voiceUrl = null;
            let engineType = "unknown";
            
            if (result && typeof result === 'object' && result.filePath) {
                voiceUrl = result.filePath;
                engineType = result.engineType;
            } else if (typeof result === 'string') {
                voiceUrl = result;
            }

            console.log(`Voice generated: ${voiceUrl ? "Yes" : "No"} (${engineType})`);
            
            if (voiceUrl) {
                // Prepare caption based on engine type
                let caption = "";
                if (engineType === "xtts") {
                    caption = "🎙️ Sizin Səsiniz (Voice Cloning)";
                } else if (engineType === "edge-tts") {
                    caption = "🤖 Standart Səs (Microsoft Neural)";
                } else if (engineType === "gtts") {
                    caption = "📢 Google Səsi";
                }

                // WAV files are not supported by sendVoice (requires OGG/OPUS), so we use sendAudio
                try {
                    await bot.sendAudio(chatId, voiceUrl, { caption: caption });
                    
                    // Cleanup tmp files? (Optional, maybe later)
                } catch (sendErr) {
                    console.error("SendAudio Error:", sendErr.message);
                    await bot.sendMessage(chatId, "Səs faylını göndərərkən xəta baş verdi.");
                }
            } else {
                await bot.sendMessage(chatId, "Səs yaradıla bilmədi (Server xətası).");
            }

        } catch (err) {
            console.error("Bot Error:", err);
            bot.sendMessage(chatId, "Ümumi xəta: " + err.message);
        }
    });

    bot.on("polling_error", (error) => {
        if (error.code === "ETELEGRAM" && error.message.includes("409 Conflict")) {
             console.error("Polling Conflict: Another instance is running!");
        } else {
             console.error("Polling Error:", error.code, error.message);
        }
    });
}
