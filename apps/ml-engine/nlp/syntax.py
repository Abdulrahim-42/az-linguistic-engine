"""Azerbaijani syntax ("Sintaksis") and intonation/prosody ("İntonasiya").

Covers textbook sentence classification by purpose & intonation ("nəqli",
"sual", "əmr", "nida"), simple vs compound ("sadə" vs "mürəkkəb" — "tabesiz" /
"tabeli") detection, vocatives ("xitab"), parentheticals ("ara sözlər"),
and prosodic pause/contour planning for TTS.
"""

from nlp.alphabet import az_lower
from nlp.lexicon import find_phraseologisms
from nlp.morphology import INTERJECTIONS, MODAL_WORDS, morphological_analyze
from nlp.tokenizer import split_sentences, tokenize

_QUESTION_WORDS = {"kim", "nə", "hara", "hansı", "necə", "neçə", "niyə", "haçan", "nəyə", "haraya", "harada", "haradan"}
_SUBORDINATING_CONJUNCTIONS = {"ki", "çünki", "əgər", "hərgah", "baxmayaraq", "ona görə ki", "buna görə ki", "belə ki", "hərçənd"}
_COORDINATING_CONJUNCTIONS = {"və", "amma", "ancaq", "lakin", "fəqət", "həm", "ya", "gah", "istər"}
_IMPERATIVE_ENDINGS = ("ın", "in", "un", "ün", "sın", "sin", "sun", "sün", "aq", "ək", "yaq", "yək")
_VOCATIVE_WORDS = {"dostum", "qardaşım", "oğlum", "qızım", "müəllim", "ana", "ata", "əzizim", "uşaqlar", "cənab", "xanım"}


def classify_sentence(sentence: str) -> dict:
    """Classify a sentence by purpose/intonation, structure, and clause markers."""
    s = (sentence or "").strip()
    lowered = az_lower(s)
    words = tokenize(s)

    # 1. Purpose & intonation ("məqsəd və intonasiyaya görə növ")
    has_q_particle = any(w.endswith(("mı", "mi", "mu", "mü")) and len(w) > 3 for w in words)
    has_q_word = any(w in _QUESTION_WORDS for w in words)
    has_interjection = any(w in INTERJECTIONS for w in words)

    if s.endswith("?") or has_q_particle or has_q_word:
        purpose = "sual"
        intonation = "rising_question"
    elif s.endswith("!") and has_interjection:
        purpose = "nida"
        intonation = "exclamatory"
    elif s.endswith("!") or (words and words[-1].endswith(_IMPERATIVE_ENDINGS)):
        purpose = "əmr"
        intonation = "imperative"
    else:
        purpose = "nəqli"
        intonation = "falling"

    # 2. Structure ("sadə" vs "mürəkkəb")
    has_sub = any(c in words for c in _SUBORDINATING_CONJUNCTIONS) or "ona görə ki" in lowered or "belə ki" in lowered
    has_coord = any(c in words for c in _COORDINATING_CONJUNCTIONS)
    clause_breaks = s.count(",") + s.count(";") + s.count(":") + s.count("—")

    if has_sub:
        structure = "tabeli mürəkkəb"
    elif has_coord and clause_breaks >= 1:
        structure = "tabesiz mürəkkəb"
    elif clause_breaks >= 1:
        structure = "mürəkkəb / həmcins üzvlü"
    else:
        structure = "sadə"

    # 3. Parentheticals ("ara sözlər") and vocatives ("xitab")
    parentheticals = [w for w in words if w in MODAL_WORDS]
    vocatives = [w for w in words if w in _VOCATIVE_WORDS]

    # 4. Phraseologisms
    idioms = find_phraseologisms(s)

    # 5. Logical stress hint (in Azerbaijani, focus normally sits immediately before the predicate)
    logical_focus = words[-2] if len(words) >= 2 else (words[0] if words else None)

    return {
        "sentence": s,
        "purpose_type": purpose,
        "intonation": intonation,
        "structure": structure,
        "parentheticals": parentheticals,
        "vocatives": vocatives,
        "phraseologisms": idioms,
        "logical_focus_word": logical_focus,
        "word_count": len(words),
    }


def analyze_syntax(text: str) -> dict:
    """Analyze all sentences in ``text``."""
    sentences = split_sentences(text)
    analyzed = [classify_sentence(s) for s in sentences]
    return {
        "sentence_count": len(analyzed),
        "sentences": analyzed,
    }


def summarize_pos_distribution(text: str) -> dict[str, int]:
    """Count parts of speech across ``text``."""
    counts: dict[str, int] = {}
    for w in tokenize(text):
        pos = morphological_analyze(w)["pos"]
        counts[pos] = counts.get(pos, 0) + 1
    return counts
