"""Full Azerbaijani linguistic analysis service (phonetics, morphology, lexicology, syntax)."""

from nlp.alphabet import harmony_class, obeys_vowel_harmony
from nlp.lexicon import find_phraseologisms, lookup_lexicology
from nlp.morphology import morphological_analyze
from nlp.phoneme import orthoepy_pronunciation, text_to_phonemes
from nlp.syllable import find_stress, hyphenate, split_syllables, stress_syllable
from nlp.syntax import analyze_syntax, summarize_pos_distribution
from nlp.tokenizer import tokenize


def analyze_word_full(token: str) -> dict:
    """Run phonetic, orthographic, morphological, and lexicological analysis on one word."""
    morph = morphological_analyze(token)
    syllables = split_syllables(token)
    stress_idx = find_stress(token)
    phonemes = text_to_phonemes(token)

    return {
        "word": morph["word"],
        "root": morph["root"],
        "lemma": morph["lemma"],
        "suffixes": morph["suffixes"],
        "pos": morph["pos"],
        "pos_subtype": morph["pos_subtype"],
        "structure": morph["structure"],
        "features": morph["features"],
        "syllables": syllables,
        "stress_index": stress_idx,
        "stressed_syllable": stress_syllable(token),
        "hyphenated": hyphenate(token),
        "obeys_vowel_harmony": obeys_vowel_harmony(token),
        "harmony_class": harmony_class(token),
        "orthoepy": orthoepy_pronunciation(token),
        "phonemes": phonemes,
        "lexicology": lookup_lexicology(morph["lemma"]),
    }


def analyze_text(text: str) -> list[dict]:
    """Per-word linguistic analysis (backward-compatible list output for ``POST /analyze``)."""
    return [analyze_word_full(token) for token in tokenize(text)]


def analyze_text_full(text: str) -> dict:
    """Full document-level analysis: words + syntax/intonation + phraseologisms + POS counts."""
    words = analyze_text(text)
    return {
        "text": text,
        "word_count": len(words),
        "words": words,
        "syntax": analyze_syntax(text),
        "phraseologisms": find_phraseologisms(text),
        "pos_distribution": summarize_pos_distribution(text),
    }
