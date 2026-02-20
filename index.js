/**
 * Azərbaycan dili üçün təkmilləşdirilmiş hecalama alqoritmi.
 * Qaydalar: V-CV, VC-CV, VCC-CV və s. əsasında qurulub.
 */
function splitIntoSyllables(word) {
  const vowels = ["a", "ə", "e", "i", "ı", "o", "ö", "u", "ü"];
  const isVowel = (char) => vowels.includes(char.toLowerCase());
  
  let vowelIndices = []; // boş array ilə başladırıq
  let syllables = [];    // boş array ilə başladırıq

  // 1. Saitlərin mövqelərini müəyyən edirik
  for (let i = 0; i < word.length; i++) {
    if (isVowel(word[i])) {
      vowelIndices.push(i);
    }
  }

  // Əgər sözdə sait yoxdursa və ya tək hecalıdırsa, sözün özünü qaytarırıq
  if (vowelIndices.length <= 1) return [word];

  let start = 0;

  for (let j = 0; j < vowelIndices.length; j++) {
    let currentVowelIdx = vowelIndices[j];
    let nextVowelIdx = vowelIndices[j + 1];
    let splitPoint;

    // Sonuncu saitdirsə, qalan bütün hərfləri son hecaya əlavə edirik
    if (nextVowelIdx === undefined) {
      syllables.push(word.substring(start));
      break;
    }

    // İki sait arasındakı samitlərin sayını hesablayırıq
    let consonantsBetween = nextVowelIdx - currentVowelIdx - 1;

    switch (consonantsBetween) {
      case 0: 
        splitPoint = currentVowelIdx + 1;
        break;
      case 1: 
        splitPoint = currentVowelIdx + 1;
        break;
      case 2: 
        splitPoint = currentVowelIdx + 2;
        break;
      case 3: 
        splitPoint = currentVowelIdx + 2;
        break;
      default: 
        splitPoint = currentVowelIdx + Math.floor(consonantsBetween / 2) + 1;
    }

    syllables.push(word.substring(start, splitPoint));
    start = splitPoint;
  }

  return syllables;
}

// TESTLƏR:
console.log("kitab →", splitIntoSyllables("kitab"));           // ["ki", "tab"]
console.log("müəllim →", splitIntoSyllables("müəllim"));       // ["mü", "əl", "lim"]
console.log("universitet →", splitIntoSyllables("universitet")); // ["u", "ni", "ver", "si", "tet"]
console.log("sentyabr →", splitIntoSyllables("sentyabr"));     // ["sen", "tyabr"]
console.log("ekspress →", splitIntoSyllables("ekspress"));     // ["eks", "press"]
console.log("gedişat →", splitIntoSyllables("gedişat"));         // ["ge", "di", "şat"]
