"""Azerbaijani syllabification ("heca"), hyphenation and stress ("vurğu").

Syllabification rule (school grammar): every syllable contains exactly one
vowel; between two vowels the consonants are distributed so that the following
syllable begins with a **single** consonant —

* 0 or 1 consonant between vowels -> all to the next syllable (``a-na``);
* 2 or more consonants -> all but the last stay with the previous syllable
  (``gəl-di``, ``sərt-lik``, ``məktəb``).

Stress rule: Azerbaijani stress is normally on the **last** syllable, except
(a) a curated list of lexical exceptions and (b) words ending in one of the
"stress-rejecting" suffixes ("vurğu qəbul etməyən şəkilçilər"), where stress
stays on the preceding syllable.  Exceptions live in :mod:`nlp.lexicon`.
"""

from nlp.alphabet import VOWELS, az_lower
from nlp.lexicon import (
    STRESS_EXCEPTIONS,
    STRESS_HOMOGRAPHS,
    UNSTRESSED_SUFFIXES,
)

__all__ = [
    "VOWELS",
    "split_syllables",
    "syllable_count",
    "find_stress",
    "stress_syllable",
    "stress_info",
    "hyphenation_points",
    "hyphenate",
]


def split_syllables(word: str) -> list[str]:
    """Split an Azerbaijani word into syllables ("heca")."""
    if not word:
        return []
    word = az_lower(word)
    vowel_indices = [i for i, ch in enumerate(word) if ch in VOWELS]
    if not vowel_indices:
        return [word]  # no vowel (abbreviation / acronym)

    result: list[str] = []
    start = 0
    for k, v_idx in enumerate(vowel_indices):
        if k == len(vowel_indices) - 1:
            end = len(word)
        else:
            next_v_idx = vowel_indices[k + 1]
            consonants_between = next_v_idx - v_idx - 1
            if consonants_between <= 1:
                # V-V or V-CV -> the (single) consonant joins the next syllable.
                end = v_idx + 1
            else:
                # Keep all but the last consonant; the next syllable starts
                # with a single consonant.
                end = next_v_idx - 1
        result.append(word[start:end])
        start = end
    return result


def syllable_count(word: str) -> int:
    return len(split_syllables(word))


def find_stress(word: str) -> int:
    """Return the 1-based index of the stressed syllable of ``word``."""
    syllables = split_syllables(word)
    if not syllables:
        return 0

    lowered = az_lower(word)
    if lowered in STRESS_EXCEPTIONS:
        return min(STRESS_EXCEPTIONS[lowered], len(syllables))

    stress = len(syllables)  # default: final syllable

    # Stress-rejecting suffixes push stress one (or more) syllables leftward.
    remaining = lowered
    guard = 0
    while guard < len(UNSTRESSED_SUFFIXES) + 1:
        guard += 1
        matched = None
        for suffix in sorted(UNSTRESSED_SUFFIXES, key=len, reverse=True):
            if remaining.endswith(suffix) and len(remaining) > len(suffix):
                matched = suffix
                break
        if not matched:
            break
        stress -= len(split_syllables(matched))
        remaining = remaining[: -len(matched)]
        if stress <= 1:
            break

    return max(1, min(stress, len(syllables)))


def stress_syllable(word: str) -> str | None:
    """Return the syllable that carries the stress (or ``None``)."""
    syllables = split_syllables(word)
    idx = find_stress(word)
    return syllables[idx - 1] if syllables and idx else None


def stress_info(word: str) -> dict:
    """Return full syllable, stress, hyphenation, and homograph metadata."""
    lowered = az_lower(word)
    syllables = split_syllables(lowered)
    idx = find_stress(lowered)
    return {
        "syllables": syllables,
        "syllable_count": len(syllables),
        "stress_index": idx,
        "stressed_syllable": syllables[idx - 1] if syllables and idx else None,
        "hyphenated": hyphenate(lowered),
        "stress_homographs": STRESS_HOMOGRAPHS.get(lowered),
    }


def hyphenation_points(word: str) -> list[int]:
    """Character indices where a line break may be inserted ("-").

    A break is allowed only at a syllable boundary and only when it leaves at
    least two letters on each side and does not detach a single-letter syllable.
    """
    syllables = split_syllables(word)
    if len(syllables) < 2:
        return []

    points: list[int] = []
    pos = 0
    for i in range(len(syllables) - 1):
        left = syllables[i]
        right = syllables[i + 1]
        pos += len(left)
        # both adjacent syllables must be >= 2 letters, and the whole right
        # remainder must be >= 2 letters.
        right_remaining = len(word) - pos
        if len(left) >= 2 and len(right) >= 2 and right_remaining >= 2:
            points.append(pos)
    return points


def hyphenate(word: str) -> str:
    """Return the word with line-break hyphens inserted at valid points."""
    points = hyphenation_points(word)
    if not points:
        return word
    out = []
    prev = 0
    for p in points:
        out.append(word[prev:p])
        prev = p
    out.append(word[prev:])
    return "-".join(out)
