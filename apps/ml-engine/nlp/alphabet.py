"""Azerbaijani alphabet and phoneme classes — single source of truth.

Grounded in standard Azerbaijani ("Azərbaycan dili") reference grammar:

* The Latin alphabet has **32 letters** — **9 vowels** ("sait") and
  **23 consonants** ("samit").
* Vowels carry two relevant features for the vowel-harmony law
  ("ahəng qanunu"): **back/front** ("qalın"/"incə") and **rounded/unrounded**
  ("dodaqlanan"/"dodaqlanmayan").  They also split into **wide/narrow**
  ("geniş"/"dar").
* Consonants are **voiced** ("cingiltili") or **voiceless** ("kar"); a subset
  are **sonorants** ("səsli/sonor").

Every other module in ``nlp/`` imports its classes from here so the vowel and
consonant inventories are defined exactly once.

Confidence note (per the project grammar taxonomy ``rule_record_schema``):
the *inventories* below (alphabet, vowel/consonant sets and their features) are
stable, standard facts.  Behavioural rules built on them (suffix allomorphy,
stress, orthoepy) live in the sibling modules and are flagged there.
"""

import unicodedata

# --------------------------------------------------------------------------
# Alphabet
# --------------------------------------------------------------------------
# Azerbaijani Latin alphabet in dictionary order (a b c ç d e ə f g ğ h x ı i
# j k q l m n o ö p r s ş t u ü v y z).
AZ_ALPHABET = "abcçdeəfgğhxıijkqlmnoöprsştuüvyz"

# 9 vowels ("sait səslər").
VOWELS = "aeəıioöuü"

# 23 consonants ("samit səslər"), dictionary order.
CONSONANTS = "bcçdfgğhxjkqlmnprsştvyz"

# --------------------------------------------------------------------------
# Vowel features ("saitlərin xüsusiyyətləri")
# --------------------------------------------------------------------------
# qalın saitlər — back vowels
BACK_VOWELS = "aıou"
# incə saitlər — front vowels
FRONT_VOWELS = "eəiöü"
# dodaqlanan saitlər — rounded (labial) vowels
ROUNDED_VOWELS = "oöuü"
# dodaqlanmayan saitlər — unrounded vowels
UNROUNDED_VOWELS = "aeəıi"
# geniş saitlər — wide (open) vowels
WIDE_VOWELS = "aeəoö"
# dar saitlər — narrow (close) vowels
NARROW_VOWELS = "ıiuü"

# --------------------------------------------------------------------------
# Consonant features ("samitlərin xüsusiyyətləri")
# --------------------------------------------------------------------------
# cingiltili samitlər — voiced consonants (includes q = voiced [ɡ])
VOICED_CONSONANTS = "bcdgğjlmnqrvyz"
# kar samitlər — voiceless consonants
VOICELESS_CONSONANTS = "pfktsşxçh"
# səsli/sonor samitlər — sonorants (never devoiced at word end)
SONORANTS = "lmnry"

# kar <-> cingiltili pairs used for orthoepy and suffix assimilation.
VOICELESS_TO_VOICED = {
    "p": "b",
    "f": "v",
    "t": "d",
    "s": "z",
    "k": "g",
    "ç": "c",
    "ş": "j",
    "x": "ğ",
}
VOICED_TO_VOICELESS = {v: k for k, v in VOICELESS_TO_VOICED.items()}

# Azerbaijani-authentic casing.  Python's str.lower()/str.upper() get I/İ/ı/i
# wrong because the dotted/dotless pairs differ from the Turkish-insensitive
# ASCII assumption.
_UPPER_MAP = str.maketrans({"ı": "I", "i": "İ"})
_LOWER_MAP = str.maketrans({"I": "ı", "İ": "i"})


def normalize(text: str) -> str:
    """Unicode-normalise (NFC) Azerbaijani text without changing letters."""
    return unicodedata.normalize("NFC", text or "")


def az_lower(text: str) -> str:
    """Locale-safe Azerbaijani lowercasing: ``I -> ı``, ``İ -> i``."""
    return normalize(text).translate(_LOWER_MAP).lower()


def az_upper(text: str) -> str:
    """Locale-safe Azerbaijani uppercasing: ``ı -> I``, ``i -> İ``."""
    return normalize(text).translate(_UPPER_MAP).upper()


# --------------------------------------------------------------------------
# Character / inventory predicates
# --------------------------------------------------------------------------
def is_vowel(ch: str) -> bool:
    return ch in VOWELS


def is_consonant(ch: str) -> bool:
    return ch in CONSONANTS


def is_az_letter(ch: str) -> bool:
    return ch in VOWELS or ch in CONSONANTS


def is_voiced(ch: str) -> bool:
    return ch in VOICED_CONSONANTS


def is_voiceless(ch: str) -> bool:
    return ch in VOICELESS_CONSONANTS


def is_sonorant(ch: str) -> bool:
    return ch in SONORANTS


def is_back(vowel: str) -> bool:
    return vowel in BACK_VOWELS


def is_front(vowel: str) -> bool:
    return vowel in FRONT_VOWELS


def is_rounded(vowel: str) -> bool:
    return vowel in ROUNDED_VOWELS


# --------------------------------------------------------------------------
# Word-level feature helpers (drive vowel harmony / ahəng qanunu)
# --------------------------------------------------------------------------
def vowel_positions(word: str) -> list[int]:
    return [i for i, ch in enumerate(az_lower(word)) if ch in VOWELS]


def last_vowel(word: str) -> str | None:
    """Return the final vowel of ``word`` (the one that governs harmony)."""
    for ch in reversed(az_lower(word)):
        if ch in VOWELS:
            return ch
    return None


def first_vowel(word: str) -> str | None:
    for ch in az_lower(word):
        if ch in VOWELS:
            return ch
    return None


def last_phoneme(word: str) -> str | None:
    lowered = az_lower(word)
    return lowered[-1] if lowered else None


def is_back_word(word: str) -> bool:
    """True when the word's governing vowel is back (qalın)."""
    v = last_vowel(word)
    return bool(v) and v in BACK_VOWELS


def is_rounded_word(word: str) -> bool:
    """True when the word's governing vowel is rounded (dodaqlanan)."""
    v = last_vowel(word)
    return bool(v) and v in ROUNDED_VOWELS


def harmony_class(word: str) -> str:
    """One of ``back_unrounded`` / ``back_rounded`` / ``front_unrounded`` /
    ``front_rounded`` for the word's governing vowel (defaults to
    ``back_unrounded`` when the word has no vowel)."""
    v = last_vowel(word)
    if v is None:
        return "back_unrounded"
    back = v in BACK_VOWELS
    rounded = v in ROUNDED_VOWELS
    return f"{'back' if back else 'front'}_{'rounded' if rounded else 'unrounded'}"


def obeys_vowel_harmony(word: str) -> bool:
    """True when all vowels in ``word`` share backness (ahəng qanunu)."""
    vowels = [ch for ch in az_lower(word) if ch in VOWELS]
    if len(vowels) <= 1:
        return True
    has_back = any(v in BACK_VOWELS for v in vowels)
    has_front = any(v in FRONT_VOWELS for v in vowels)
    return not (has_back and has_front)


def vowel_features(vowel: str) -> dict[str, str]:
    """Return textbook vowel classifications (qalın/incə, dodaqlanan/dodaqlanmayan, açıq/qapalı)."""
    v = az_lower(vowel)
    if v not in VOWELS:
        return {}
    return {
        "backness": "qalın" if v in BACK_VOWELS else "incə",
        "rounding": "dodaqlanan" if v in ROUNDED_VOWELS else "dodaqlanmayan",
        "aperture": "açıq" if v in WIDE_VOWELS else "qapalı",
    }


def consonant_features(consonant: str) -> dict[str, str | bool]:
    """Return textbook consonant classifications (cingiltili/kar, sonor)."""
    c = az_lower(consonant)
    if c not in CONSONANTS:
        return {}
    return {
        "voicing": "cingiltili" if c in VOICED_CONSONANTS else "kar",
        "sonorant": c in SONORANTS,
    }
