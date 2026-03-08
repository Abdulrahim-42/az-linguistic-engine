require("dotenv").config();
const { analyze } = require("./src/services/pythonBridge");
const { generateVoice } = require("./src/services/audioService");

async function test() {
    console.log("Testing connectivity...");
    console.log("NLP_API_URL:", process.env.NLP_API_URL);
    console.log("TTS_API_URL:", process.env.TTS_API_URL);

    const text = "Salam";

    try {
        console.log("Calling analyze...");
        const analysis = await analyze(text);
        console.log("Analysis Result:", analysis);
    } catch (e) {
        console.error("Analysis Failed:", e.message);
    }

    try {
        console.log("Calling generateVoice (gtts)...");
        const url = await generateVoice(text, { engine: "gtts" });
        console.log("Voice URL (gtts):", url);
    } catch (e) {
        console.error("Voice Failed (gtts):", e.message);
    }

    try {
        console.log("Calling generateVoice (neural)...");
        const urlNeural = await generateVoice(text, { engine: "neural" });
        console.log("Voice URL (neural):", urlNeural);
    } catch (e) {
        console.error("Voice Failed (neural):", e.message);
    }
}

test();
