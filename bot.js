require("dotenv").config();

const TelegramBot = require("node-telegram-bot-api");
const gtts = require("google-tts-api");

const segmentPhonemes = require("./nlpEngine/phonemeSegmenter");

/* ===============================
   TOKEN
================================ */

const token = process.env.BOT_TOKEN;

if(!token){
    console.error("BOT_TOKEN tapılmadı!");
    process.exit(1);
}

const bot = new TelegramBot(token,{polling:true});

console.log("Bot işləyir...");

/* ===============================
   SYLLABLE ENGINE
================================ */

function splitIntoSyllables(word){

    if(!word) return [""];

    word = word.toLowerCase();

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
   MORPHOLOGY ANALYZER
================================ */

function analyzeMorphology(word){

    word = word.toLowerCase();

    const suffixes = [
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

    let root = word;
    let detected = [];
    let changed = true;

    while(changed){

        changed=false;

        for(let suffix of suffixes){

            if(root.endsWith(suffix)){

                detected.push(suffix);
                root = root.slice(0,-suffix.length);

                changed=true;
            }

        }

    }

    return {root,suffixes:detected};
}

/* ===============================
   GOOGLE TTS
================================ */

async function generateVoice(text){

    const url = gtts.getAudioUrl(text,{
        lang:"tr",
        slow:false
    });

    return url;
}

/* ===============================
   BOT HANDLER
================================ */

bot.on("message",async(msg)=>{

    try{

        if(!msg.text) return;

        const chatId = msg.chat.id;
        const text = msg.text.trim();

        if(text.length===0){

            bot.sendMessage(chatId,"Zəhmət olmasa mətn yazın.");
            return;

        }

        /* =====================
           PHONEMES
        ===================== */

        const phonemes = segmentPhonemes(text);

        /* =====================
           SYLLABLES
        ===================== */

        const syllables = splitIntoSyllables(text);

        if(syllables.length>0){
            syllables[syllables.length-1] =
                syllables[syllables.length-1].toUpperCase();
        }

        /* =====================
           MORPHOLOGY
        ===================== */

        const morph = analyzeMorphology(text);

        /* =====================
           TTS
        ===================== */

        const voiceUrl = await generateVoice(text);

        /* =====================
           RESPONSE
        ===================== */

        await bot.sendMessage(chatId,

`
🔤 Fonemlər: ${phonemes.join(" ")}

📚 Hecalar: ${syllables.join("-")}

🌱 Kök: ${morph.root}

✂️ Şəkilçilər: ${morph.suffixes.join("-") || "yoxdur"}
`
        );

        await bot.sendVoice(chatId,voiceUrl);

    }catch(err){

        console.log("BOT ERROR:",err);

    }

});