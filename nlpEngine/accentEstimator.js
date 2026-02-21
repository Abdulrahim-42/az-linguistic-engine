function estimateAccentPosition(word){

    if(!word) return 0;

    return Math.floor(word.length/2);
}

module.exports = estimateAccentPosition;