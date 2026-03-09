from nlp.tokenizer import tokenize
from nlp.syllable import split_syllables, find_stress
from nlp.phoneme import text_to_phonemes
from nlp.morphology import analyze_word
from nlp.lemma import get_lemma, is_lemma

def analyze_text(text: str):
    tokens = tokenize(text)
    result = []

    for token in tokens:
        # 1. Check if the word is already a known lemma
        if is_lemma(token):
            root = token
            suffixes = []
        else:
            # 2. Try to strip suffixes
            root, suffixes = analyze_word(token)
        
        # 3. Get canonical lemma
        lemma = get_lemma(root)
        
        # 4. Phonetics and Stress
        syllables = split_syllables(token)
        stress_idx = find_stress(token)
        phonemes = text_to_phonemes(token)
        
        result.append({
            "word": token,
            "root": root,
            "lemma": lemma,
            "suffixes": suffixes,
            "syllables": syllables,
            "stress_index": stress_idx, # 1-based index
            "phonemes": phonemes
        })

    return result
