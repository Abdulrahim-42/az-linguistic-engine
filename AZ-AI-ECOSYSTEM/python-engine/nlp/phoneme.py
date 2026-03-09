import re

# IPA (International Phonetic Alphabet) Mapping for Azerbaijani
# This is a simplified mapping and will be expanded with rules.
phoneme_map = {
    "a": "ɑ", "b": "b", "c": "dʒ", "ç": "tʃ", "d": "d", "e": "e",
    "ə": "æ", "f": "f", "g": "ɟ", "ğ": "ɣ", "h": "h", "x": "x",
    "ı": "ɯ", "i": "i", "j": "ʒ", "k": "c", "q": "ɡ", "l": "l",
    "m": "m", "n": "n", "o": "o", "ö": "œ", "p": "p", "r": "r",
    "s": "s", "ş": "ʃ", "t": "t", "u": "u", "ü": "y", "v": "v",
    "y": "j", "z": "z"
}

VOWELS = "aıouöüieə"
VOICELESS_CONSONANTS = "kpstfçhşx"
VOICED_CONSONANTS = "bgzdvcğjlmrnqy"

def text_to_phonemes(word: str) -> list[str]:
    """
    Converts Azerbaijani text to IPA phonemes applying orthoepy rules.
    """
    word = word.lower()
    phonemes = []
    
    # Pre-processing for specific rules
    # Rule 1: 'k' at the end of multi-syllable words often becomes 'x' or 'y' (həyət-həyəd)
    # But let's start with basic IPA mapping first.
    
    chars = list(word)
    length = len(chars)
    
    for i, char in enumerate(chars):
        next_char = chars[i+1] if i < length - 1 else None
        prev_char = chars[i-1] if i > 0 else None
        
        # Rule: 'k' -> 'x' if followed by nothing (end of word) in some dialects, 
        # but in standard language 'k' is 'c' (soft) or 'k' (hard).
        # Hard vowels: a, ı, o, u -> k is [k]
        # Soft vowels: e, ə, i, ö, ü -> k is [c]
        
        if char == 'k':
            # Check context for hard/soft vowels
            is_back = False
            for v in VOWELS:
                if v in "aıou" and v in word:
                    is_back = True
                    break
            if is_back:
                phonemes.append("k") # Hard k
            else:
                phonemes.append("c") # Soft k (c)
        
        elif char == 'q':
            # 'q' at end of word -> 'x' (otaq -> otax)
            if i == length - 1:
                phonemes.append("x")
            # 'q' followed by voiceless consonant -> 'k' (nüqsan -> nüksan) - simplified rule
            elif next_char and next_char in VOICELESS_CONSONANTS:
                 phonemes.append("k")
            else:
                phonemes.append(phoneme_map.get(char, char))

        elif char == 'g':
             # 'g' at end of word -> 'k' (bioloq -> biolok - wait, that's usually q)
             # Standard 'g' is [ɟ] (soft g) usually with soft vowels, [g] with hard vowels
             # Let's simplify to map default
             phonemes.append(phoneme_map.get(char, char))
             
        elif char == 'a':
            # Long 'a' in some contexts? For now simple mapping.
            phonemes.append(phoneme_map.get(char, char))
            
        else:
            phonemes.append(phoneme_map.get(char, char))
            
    return phonemes

