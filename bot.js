require("dotenv").config();

const TelegramBot = require('node-telegram-bot-api');
const { generateVoice } = require("./tts/provider");
const { normalize } = require("./nlpEngine/textNormalizer");
const { g2p } = require("./nlpEngine/g2p");

/* ===============================
   TOKEN (.env)
================================ */

const token = process.env.BOT_TOKEN;

if (!token) {
    console.error("BOT_TOKEN tapılmadı! .env faylını yoxla.");
    process.exit(1);
}

let bot;
const updatesMode = (process.env.BOT_UPDATES_MODE || "polling").toLowerCase();
if (updatesMode === "webhook") {
    const port = parseInt(process.env.WEBHOOK_PORT || "8443", 10);
    const url = process.env.WEBHOOK_URL;
    if (!url) {
        console.error("WEBHOOK_URL tapılmadı.");
        process.exit(1);
    }
    bot = new TelegramBot(token, { webHook: { port } });
    bot.setWebHook(`${url}/bot${token}`);
} else {
    bot = new TelegramBot(token, { polling: true });
}

console.log("Bot işləyir...");

const preferences = new Map();

/* ===============================
   Syllable Engine
================================ */

function splitIntoSyllables(word){

    if(!word) return [""];

    word = word.toLocaleLowerCase('az');

    const vowels = ["a","ə","e","i","ı","o","ö","u","ü"];
    const isVowel = (c)=>vowels.includes(c);

    let vowelIndices=[];
    let syllables=[];

    for(let i=0;i<word.length;i++){
        if(isVowel(word[i])) vowelIndices.push(i);
    }

    if(vowelIndices.length<=1) return [word];

    let start=0;

    for(let j=0;j<vowelIndices.length;j++){

        let cur=vowelIndices[j];
        let next=vowelIndices[j+1];

        if(next===undefined){
            syllables.push(word.substring(start));
            break;
        }

        let consonants=next-cur-1;
        let splitPoint;

        if(consonants<=1) splitPoint=cur+1;
        else if(consonants<=3) splitPoint=cur+2;
        else splitPoint=cur+Math.floor(consonants/2)+1;

        syllables.push(word.substring(start,splitPoint));
        start=splitPoint;
    }

    return syllables;
}

/* ===============================
   Morphology Analyzer
================================ */

function analyzeMorphology(word){

    word = word.toLocaleLowerCase('az');

    const suffixes=[
        "larımız","lərimiz",
        "larınız","ləriniz",
        "lar","lər",
        "ımız","imiz","umuz","ümüz",
        "ınız","iniz","unuz","ünüz",
        "ım","im","um","üm",
        "ın","in","un","ün",
        "da","də",
        "dan","dən",
        "la","lə"
    ];

    let root=word;
    let detected=[];
    let changed=true;

    while(changed){
        changed=false;

        for(let suffix of suffixes){
            if(root.endsWith(suffix)){
                detected.push(suffix);
                root=root.slice(0,-suffix.length);
                changed=true;
            }
        }
    }

    return {root,suffixes:detected};
}

/* ===============================
   BOT HANDLER
================================ */

bot.on("message", async(msg)=>{

    try{

        if(!msg.text) return;

        const chatId = msg.chat.id;
        const text = msg.text.trim();

        if(text.length===0){
            bot.sendMessage(chatId,"Zəhmət olmasa mətn yazın.");
            return;
        }

        const lower = text.toLocaleLowerCase('az');
        if(lower.startsWith("/voice")){
            const parts = lower.split(/\s+/);
            const v = parts[1];
            let voice;
            if(v==="male"||v==="kişi"||v==="kisi") voice="male";
            else if(v==="female"||v==="qadın"||v==="qadin") voice="female";
            else{
                bot.sendMessage(chatId,"Səs növü: kişi/qadın. Misal: /voice kişi");
                return;
            }
            const prev = preferences.get(chatId) || {};
            preferences.set(chatId,{...prev, voice});
            bot.sendMessage(chatId, voice==="male"?"Səs növü seçildi: kişi":"Səs növü seçildi: qadın");
            return;
        }

        if(lower.startsWith("/speed")){
            const parts = lower.split(/\s+/);
            const s = parseFloat(parts[1]);
            if(isNaN(s) || s<=0 || s>2){
                bot.sendMessage(chatId,"Sürət 0.5–2 arası olmalıdır. Misal: /speed 1.0");
                return;
            }
            const prev = preferences.get(chatId) || {};
            preferences.set(chatId,{...prev, speed:s});
            bot.sendMessage(chatId,"Sürət yeniləndi");
            return;
        }

        if(lower.startsWith("/pitch")){
            const parts = lower.split(/\s+/);
            const p = parseFloat(parts[1]);
            if(isNaN(p) || p<0.5 || p>2){
                bot.sendMessage(chatId,"Ton 0.5–2 arası olmalıdır. Misal: /pitch 1.0");
                return;
            }
            const prev = preferences.get(chatId) || {};
            preferences.set(chatId,{...prev, pitch:p});
            bot.sendMessage(chatId,"Ton yeniləndi");
            return;
        }

        if(lower.startsWith("/engine")){
            const parts = lower.split(/\s+/);
            const e = parts[1];
            let engine;
            if(e==="gtts"||e==="default") engine="gtts";
            else if(e==="custom") engine="custom";
            else if(e==="neural") engine="neural";
            else{
                bot.sendMessage(chatId,"Engine: gtts/custom/neural. Misal: /engine neural");
                return;
            }
            const prev = preferences.get(chatId) || {};
            preferences.set(chatId,{...prev, engine});
            bot.sendMessage(chatId,`Engine seçildi: ${engine}`);
            return;
        }

        const norm = normalize(text);
        const syllables = splitIntoSyllables(text);

        if(syllables.length>0){
            syllables[syllables.length-1] =
                syllables[syllables.length-1].toUpperCase();
        }

        const morph = analyzeMorphology(text);
        const phonemes = g2p(norm);

        const pref = preferences.get(chatId) || {};
        const voiceUrl = await generateVoice(norm, { engine: pref.engine, voice: pref.voice, speed: pref.speed, pitch: pref.pitch });

        await bot.sendMessage(chatId,
`
📚 Hecalar: ${syllables.join("-")}
🔎 Kök: ${morph.root}
✂️ Şəkilçilər: ${morph.suffixes.join("-")||"yoxdur"}
🔤 Fonemlər: ${phonemes.join(" ")}
`
        );

        await bot.sendVoice(chatId, voiceUrl);

    }catch(err){
        console.log("BOT ERROR:", err);
    }

});

bot.on("polling_error",(err)=>{
    const m = (err && err.message) ? err.message : String(err);
    console.error("polling_error:", m);
    if(m.includes("409")){
        console.error("Yalnız bir instansiya işləməlidir. Digər instansiyanı dayandırın və ya BOT_UPDATES_MODE=webhook istifadə edin.");
    }
});
