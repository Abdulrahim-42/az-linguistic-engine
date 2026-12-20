"""Azerbaijani grapheme-to-phoneme (G2P) with orthoepy ("orfoepiya") rules.

The inventory and the vowel/consonant classes live in :mod:`nlp.alphabet`.
This module turns an Azerbaijani *written* word into an IPA phoneme sequence,
applying the best-documented orthoepy rules:

* ``k``  -> ``[c]`` (palatal) in front-vowel context, ``[k]`` (velar) in
  back-vowel context / loanwords.
* ``q``  -> ``[ɡ]``; word-final ``q`` in a polysyllable spirantises to ``[x]``
  (``otaq`` -> ``otax``).
* ``g``  -> ``[ɟ]`` (front) / ``[ɡ]`` (back); ``ğ`` -> ``[ɣ]``.
* ``n``  before ``q/k/g`` -> ``[ŋ]`` (velar nasal).
* word-final devoicing of voiced stops/fricatives (``kitab`` -> ``kitap``).

Confidence note: the core mappings (the phoneme table, ``k``/``q``/``g``/``ğ``
and the velar nasal) are standard.  The exact membership of the word-final
devoicing set is marked *unverified* and kept in one place
(:data:`FINAL_DEVOICING`) so it can be reviewed against a cited source.
"""

from nlp.alphabet import (
    BACK_VOWELS,
    CONSONANTS,
    FRONT_VOWELS,
    VOICED_CONSONANTS,
    VOICELESS_CONSONANTS,
    VOWELS,
    az_lower,
    az_upper,
)

# Re-exported for callers that imported these names from ``nlp.phoneme``.
__all__ = [
    "az_lower",
    "az_upper",
    "text_to_phonemes",
    "phonemes_to_string",
    "orthoepy_pronunciation",
    "phoneme_map",
    "VOWELS",
    "CONSONANTS",
    "BACK_VOWELS",
    "FRONT_VOWELS",
    "VOICED_CONSONANTS",
    "VOICELESS_CONSONANTS",
]

# Grapheme -> IPA (default realisation, before context rules).
phoneme_map = {
    "a": "ɑ", "b": "b", "c": "dʒ", "ç": "tʃ", "d": "d", "e": "e",
    "ə": "æ", "f": "f", "g": "ɟ", "ğ": "ɣ", "h": "h", "x": "x",
    "ı": "ɯ", "i": "i", "j": "ʒ", "k": "c", "q": "ɡ", "l": "l",
    "m": "m", "n": "n", "o": "o", "ö": "œ", "p": "p", "r": "r",
    "s": "s", "ş": "ʃ", "t": "t", "u": "u", "ü": "y", "v": "v",
    "y": "j", "z": "z",
}

# Word-final devoicing (cingiltili -> kar).
FINAL_DEVOICING = {
    "b": "p",
    "c": "ç",
    "d": "t",
    "g": "k",
    "ğ": "x",
}

# Adjacent different-vowel pairs that typically take a [j] glide in orthoepy
# (e.g. ailə -> [ɑjilæ], təbiət -> [tæbijæt], radio -> [rɑdijo]).
_VOWEL_GLIDE_PAIRS = {
    ("a", "i"), ("ə", "i"), ("i", "ə"), ("i", "a"),
    ("i", "o"), ("i", "u"), ("e", "a"), ("ü", "ə"),
    ("ü", "a"), ("u", "a"),
}

# Monosyllabic / loanword exceptions where final 'k' stays velar/palatal stop
# instead of spirantising to [ç] ([x']).
_FINAL_K_STOP_EXCEPTIONS = {
    "bank", "tank", "park", "mark", "şərq", "türk", "kürk", "bərk", "tək", "kök", "yük",
}

# Monosyllabic loanwords ending in 'q' pronounced [k] (e.g. xalq -> [xalk], şərq -> [şərk]).
_FINAL_Q_K_EXCEPTIONS = {"xalq", "şərq", "fərq", "qərq", "həlq", "zövq", "şövq"}


def _nearest_vowel_is_back(chars: list[str], index: int) -> bool:
    """Decide hard (back) vs soft (front) quality from adjacent/word vowels."""
    for offset in (1, -1, 2, -2):
        pos = index + offset
        if 0 <= pos < len(chars):
            ch = chars[pos]
            if ch in BACK_VOWELS:
                return True
            if ch in FRONT_VOWELS:
                return False
    return any(ch in BACK_VOWELS for ch in chars)


def _orthoepy_tokens(word: str, long_vowel_positions=None) -> list[tuple[str, str]]:
    """Return ``[(ipa_symbol, az_orthoepy_symbol), ...]`` for ``word``."""
    from nlp.lexicon import long_vowel_positions as lex_long_positions

    cleaned = az_lower(word)
    chars = list(cleaned)
    length = len(chars)
    vowel_count = sum(1 for c in chars if c in VOWELS)
    long_positions = set(long_vowel_positions if long_vowel_positions is not None else lex_long_positions(cleaned))

    tokens: list[tuple[str, str]] = []
    i = 0
    while i < length:
        char = chars[i]
        prev_char = chars[i - 1] if i > 0 else None
        next_char = chars[i + 1] if i < length - 1 else None

        if char in VOWELS:
            # Identical adjacent vowels ("qoşa eynicinsli sait") -> one long vowel.
            if next_char == char:
                tokens.append((phoneme_map[char] + "ː", char + ":"))
                i += 2
                continue
            is_long = i in long_positions
            tokens.append((phoneme_map[char] + ("ː" if is_long else ""), char + (":" if is_long else "")))
            if next_char and next_char in VOWELS and (char, next_char) in _VOWEL_GLIDE_PAIRS:
                tokens.append(("j", "y"))
            i += 1
            continue

        # Consonant assimilations & geminate ("qoşa samit") rules
        if char == "n" and next_char == "b":
            tokens.append(("m", "m"))
            i += 1
            continue
        if char == "n" and next_char == "l":
            tokens.append(("n", "n"))
            tokens.append(("n", "n"))
            i += 2
            continue
        if char == "r" and next_char == "l":
            tokens.append(("r", "r"))
            tokens.append(("r", "r"))
            i += 2
            continue
        if char == "t" and next_char == "d":
            tokens.append(("d", "d"))
            tokens.append(("d", "d"))
            i += 2
            continue
        if char == "q" and next_char == "q":
            tokens.append(("k", "k"))
            tokens.append(("k", "k"))
            i += 2
            continue
        if char == "p" and next_char == "p":
            tokens.append(("p", "p"))
            tokens.append(("b", "b"))
            i += 2
            continue
        if char == "t" and next_char == "t" and i < length - 2:
            tokens.append(("t", "t"))
            tokens.append(("d", "d"))
            i += 2
            continue
        if char == "k" and next_char == "k":
            if _nearest_vowel_is_back(chars, i):
                tokens.append(("k", "k"))
                tokens.append(("ɡ", "q"))
            else:
                tokens.append(("c", "k"))
                tokens.append(("ɟ", "g"))
            i += 2
            continue

        if char == "k":
            if i == length - 1 and vowel_count >= 2 and cleaned not in _FINAL_K_STOP_EXCEPTIONS:
                # Word-final 'k' in polysyllables -> palatal fricative [ç] / [x']
                tokens.append(("ç", "x'"))
            elif _nearest_vowel_is_back(chars, i):
                tokens.append(("k", "k"))
            else:
                tokens.append(("c", "k"))
        elif char == "q":
            # Word-final 'q' in polysyllables spirantises to [x] (otaq -> otax).
            if i == length - 1 and cleaned in _FINAL_Q_K_EXCEPTIONS:
                tokens.append(("k", "k"))
            elif i == length - 1 and vowel_count >= 2:
                tokens.append(("x", "x"))
            elif next_char and next_char in VOICELESS_CONSONANTS:
                tokens.append(("k", "k"))
            else:
                tokens.append(("ɡ", "q"))
        elif char == "g":
            if i == length - 1 and char in FINAL_DEVOICING:
                devoiced = FINAL_DEVOICING[char]
                tokens.append((phoneme_map[devoiced], devoiced))
            else:
                tokens.append(("ɡ" if _nearest_vowel_is_back(chars, i) else "ɟ", "g"))
        elif char == "ğ":
            # Word-final 'ğ' is realised as [x]; elsewhere [ɣ].
            if i == length - 1:
                tokens.append(("x", "x"))
            else:
                tokens.append(("ɣ", "ğ"))
        elif char == "n" and next_char in {"q", "k", "g"}:
            tokens.append(("ŋ", "n"))
        elif i == length - 1 and char in FINAL_DEVOICING:
            devoiced = FINAL_DEVOICING[char]
            tokens.append((phoneme_map[devoiced], devoiced))
        elif char in phoneme_map:
            tokens.append((phoneme_map[char], char))
        i += 1

    return tokens


def text_to_phonemes(word: str, long_vowel_positions=None) -> list[str]:
    """Convert an Azerbaijani word to a list of IPA phonemes.

    ``long_vowel_positions`` (optional) is a set of *character indices* whose
    vowel is realised long ("uzun sait"), used for the lexical exceptions that
    orthography does not mark (see :mod:`nlp.lexicon`).
    """
    return [ipa for ipa, _ in _orthoepy_tokens(word, long_vowel_positions)]


def orthoepy_pronunciation(word: str, long_vowel_positions=None) -> str:
    """Return readable Azerbaijani orthoepic transcription, e.g. ``[kitap]``."""
    from nlp.lexicon import ORTHOEPY_OVERRIDES

    cleaned = az_lower(word)
    if cleaned in ORTHOEPY_OVERRIDES:
        return f"[{ORTHOEPY_OVERRIDES[cleaned]}]"
    az_chars = [az for _, az in _orthoepy_tokens(cleaned, long_vowel_positions)]
    return f"[{''.join(az_chars)}]"


def phonemes_to_string(word: str, long_vowel_positions=None) -> str:
    """Convenience wrapper returning the IPA sequence as a single string."""
    return "".join(text_to_phonemes(word, long_vowel_positions))
