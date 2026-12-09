"""Azerbaijani Grapheme-to-Phoneme (G2P) converter using IPA."""

import unicodedata

phoneme_map = {
    "a": "ɑ", "b": "b", "c": "dʒ", "ç": "tʃ", "d": "d", "e": "e",
    "ə": "æ", "f": "f", "g": "ɟ", "ğ": "ɣ", "h": "h", "x": "x",
    "ı": "ɯ", "i": "i", "j": "ʒ", "k": "c", "q": "ɡ", "l": "l",
    "m": "m", "n": "n", "o": "o", "ö": "œ", "p": "p", "r": "r",
    "s": "s", "ş": "ʃ", "t": "t", "u": "u", "ü": "y", "v": "v",
    "y": "j", "z": "z",
}

BACK_VOWELS = set("aıou")
FRONT_VOWELS = set("eəiöü")
VOWELS = BACK_VOWELS | FRONT_VOWELS
VOICELESS_CONSONANTS = set("kpstfçhşx")
VOICED_CONSONANTS = set("bgzdvcğjlmrnqy")


def az_lower(text: str) -> str:
    """Locale-safe Azerbaijani lowercasing (I -> ı, İ -> i)."""
    normalized = unicodedata.normalize("NFC", text or "")
    return normalized.replace("I", "ı").replace("İ", "i").lower()


def _nearest_vowel_is_back(chars: list[str], index: int) -> bool:
    """Check adjacent/word vowels to determine hard (back) vs soft (front) quality."""
    for offset in (1, -1, 2, -2):
        pos = index + offset
        if 0 <= pos < len(chars):
            ch = chars[pos]
            if ch in BACK_VOWELS:
                return True
            if ch in FRONT_VOWELS:
                return False
    return any(ch in BACK_VOWELS for ch in chars)


def text_to_phonemes(word: str) -> list[str]:
    """Convert an Azerbaijani word into IPA phonemes with basic orthoepy rules."""
    cleaned = az_lower(word)
    chars = list(cleaned)
    length = len(chars)
    phonemes: list[str] = []

    for i, char in enumerate(chars):
        next_char = chars[i + 1] if i < length - 1 else None

        if char == "k":
            # Back-vowel context or loanword coda uses velar [k]; front-vowel uses palatal [c]
            phonemes.append("k" if _nearest_vowel_is_back(chars, i) else "c")
        elif char == "q":
            # Word-final 'q' in polysyllables devoices/spirantizes to [x] (otaq -> otax)
            if i == length - 1 and sum(1 for c in chars if c in VOWELS) >= 2:
                phonemes.append("x")
            elif next_char and next_char in VOICELESS_CONSONANTS:
                phonemes.append("k")
            else:
                phonemes.append("ɡ")
        elif char == "g":
            phonemes.append("ɡ" if _nearest_vowel_is_back(chars, i) else "ɟ")
        elif char == "n" and next_char in {"q", "k", "g"}:
            phonemes.append("ŋ")
        elif char in phoneme_map:
            phonemes.append(phoneme_map[char])

    return phonemes
