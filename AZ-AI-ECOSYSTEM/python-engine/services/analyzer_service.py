from nlp.tokenizer import tokenize
from nlp.syllable import split_syllables
from nlp.phoneme import text_to_phonemes
from nlp.morphology import analyze_word
from nlp.lemma import get_lemma, is_lemma

def analyze_text(text: str):
    tokens = tokenize(text)
    result = []

    for token in tokens:
        # 1. Check if the word is already a known lemma (e.g. "salam", "alma")
        # If it is, we shouldn't strip suffixes aggressively unless we are sure
        if is_lemma(token):
            root = token
            suffixes = []
        else:
            # 2. Try to strip suffixes
            root, suffixes = analyze_word(token)
        
        # 3. Get canonical lemma (e.g. ged -> get)
        lemma = get_lemma(root)
        
        result.append({
            "word": token,
            "root": root,
            "lemma": lemma,
            "suffixes": suffixes,
            "syllables": split_syllables(token),
            "phonemes": text_to_phonemes(token)
        })

    return result
