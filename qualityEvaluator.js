function evaluateSpeechQuality(text){

    let score = 50;

    if(text.length > 3) score += 10;

    if(text.includes("ə")) score += 5;

    if(text.includes("ö") || text.includes("ü")) score += 5;

    if(text.length > 10) score += 10;

    return Math.min(score,100);
}

module.exports = evaluateSpeechQuality;