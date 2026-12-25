"""Full Azerbaijani linguistic analysis service (phonetics, morphology, lexicology, syntax)."""

from nlp.alphabet import harmony_class, obeys_vowel_harmony
from nlp.lexicon import find_phraseologisms, lookup_lexicology
from nlp.morphology import disambiguate_sentence, morphological_analyze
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


def _apply_disambiguation(items: list[dict], text: str) -> list[dict]:
    disambiguate_sentence(items, text)
    for item in items:
        ov = item.pop("stress_override", None)
        syls = item.get("syllables") or []
        if ov == "final" and syls:
            item["stress_index"] = len(syls)
            item["stressed_syllable"] = syls[-1]
        elif isinstance(ov, int) and 1 <= ov <= len(syls):
            item["stress_index"] = ov
            item["stressed_syllable"] = syls[ov - 1]
    return items


def analyze_text(text: str) -> list[dict]:
    """Per-word linguistic analysis with sentence-context disambiguation."""
    items = [analyze_word_full(token) for token in tokenize(text)]
    return _apply_disambiguation(items, text)


def analyze_text_full(text: str) -> dict:
    """Full document-level analysis: words + syntax/intonation + phraseologisms + POS counts."""
    words = analyze_text(text)
    pos_counts: dict[str, int] = {}
    for w in words:
        pos_counts[w["pos"]] = pos_counts.get(w["pos"], 0) + 1
    return {
        "text": text,
        "word_count": len(words),
        "words": words,
        "syntax": analyze_syntax(text),
        "phraseologisms": find_phraseologisms(text),
        "pos_distribution": pos_counts or summarize_pos_distribution(text),
    }
