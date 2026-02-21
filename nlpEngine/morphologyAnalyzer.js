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
        changed = false;

        for(let suffix of suffixes){
            if(root.endsWith(suffix)){
                detected.push(suffix);
                root = root.slice(0,-suffix.length);
                changed = true;
            }
        }
    }

    return {
        root,
        suffixes: detected
    };
}

module.exports = analyzeMorphology;