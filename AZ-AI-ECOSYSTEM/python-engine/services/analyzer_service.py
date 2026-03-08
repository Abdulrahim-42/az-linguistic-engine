from nlp.tokenizer import tokenize
from nlp.syllable import split_syllables
from nlp.phoneme import text_to_phonemes
from nlp.morphology import analyze_word
from nlp.lemma import get_lemma

def analyze_text(text: str):
    tokens = tokenize(text)
    result = []

    for token in tokens:
        root, suffixes = analyze_word(token)
        # If no suffixes found, maybe the word itself is lemma
        # If suffixes found, root is candidate lemma
        lemma_candidate = root if root else token
        
        # Simple lookup
        lemma = get_lemma(lemma_candidate)
        
        result.append({
            "word": token,
            "root": root,
            "lemma": lemma,
            "suffixes": suffixes,
            "syllables": split_syllables(token),
            "phonemes": text_to_phonemes(token)
        })

    return result
