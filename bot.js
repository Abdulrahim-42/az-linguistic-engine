const TelegramBot = require('node-telegram-bot-api');

// Sənin token-i buraya yapışdır
const token = '8535158853:AAGTsB8dTUxdtC4Lz0QkT7xhSXejhKB5OZM';

const bot = new TelegramBot(token, { polling: true });

// Sənin Azərbaycan dili hecalama funksiyan
function splitIntoSyllables(word) {
    const vowels = ["a","ə","e","i","ı","o","ö","u","ü"];
    const isVowel = (char) => vowels.includes(char.toLowerCase());

    let vowelIndices = [];
    let syllables = [];

    for (let i = 0; i < word.length; i++) {
        if (isVowel(word[i])) vowelIndices.push(i);
    }
    if (vowelIndices.length <= 1) return [word];

    let start = 0;
    for (let j = 0; j < vowelIndices.length; j++) {
        let currentVowelIdx = vowelIndices[j];
        let nextVowelIdx = vowelIndices[j+1];
        let splitPoint;
        if (nextVowelIdx === undefined) {
            syllables.push(word.substring(start));
            break;
        }
        let consonantsBetween = nextVowelIdx - currentVowelIdx - 1;
        switch(consonantsBetween){
            case 0: case 1: splitPoint = currentVowelIdx+1; break;
            case 2: case 3: splitPoint = currentVowelIdx+2; break;
            default: splitPoint = currentVowelIdx + Math.floor(consonantsBetween/2)+1;
        }
        syllables.push(word.substring(start, splitPoint));
        start = splitPoint;
    }
    return syllables;
}

// Bot-a mesaj gəldikdə cavab verəcək
bot.on('message', (msg) => {
    const chatId = msg.chat.id;
    const text = msg.text;

    const syllables = splitIntoSyllables(text);
    
    // Vurğu üçün sadə funksiya (son heca böyük hərf)
    const last = syllables.length - 1;
    syllables[last] = syllables[last].toUpperCase();

    bot.sendMessage(chatId, `Hecalar + vurğu: ${syllables.join('-')}`);
});