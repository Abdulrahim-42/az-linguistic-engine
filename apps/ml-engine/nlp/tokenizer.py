"""Azerbaijani-safe word, punctuation, and sentence tokenization."""

import re

from nlp.alphabet import az_lower, normalize

_WORD_RE = re.compile(r"[a-zəğıöüçş]+(?:-[a-zəğıöüçş]+)*", re.IGNORECASE)
_TOKEN_WITH_PUNCT_RE = re.compile(
    r"[a-zəğıöüçş]+(?:-[a-zəğıöüçş]+)*|[0-9]+(?:[.,][0-9]+)?|[.,;:!?…—–\"'()\-]",
    re.IGNORECASE,
)

# Abbreviations that end with a period and must NOT split a sentence.
_ABBREV_DOT_RE = re.compile(
    r"\b(?:və\s+s|və\s+b|məs|təxm|dəq|san|man|qəp|prof|dr|akad|şəh|ray|küç|səh|cild)\.$",
    re.IGNORECASE,
)


def tokenize(text: str) -> list[str]:
    """Return normalized lowercase Azerbaijani word tokens (preserving hyphens)."""
    cleaned = az_lower(text)
    return _WORD_RE.findall(cleaned)


def tokenize_with_punctuation(text: str) -> list[str]:
    """Return word, number, and punctuation tokens preserving sentence order."""
    cleaned = normalize(text)
    return _TOKEN_WITH_PUNCT_RE.findall(cleaned)


def split_sentences(text: str) -> list[str]:
    """Split Azerbaijani text into sentences, respecting common abbreviations."""
    cleaned = normalize(text).strip()
    if not cleaned:
        return []

    sentences: list[str] = []
    buf: list[str] = []
    parts = re.split(r"([.!?…]+)", cleaned)
    for i in range(0, len(parts), 2):
        chunk = parts[i].strip()
        punct = parts[i + 1] if i + 1 < len(parts) else ""
        if not chunk and not punct:
            continue
        piece = (chunk + punct).strip()
        buf.append(piece)
        joined = " ".join(buf).strip()
        if punct == "." and _ABBREV_DOT_RE.search(joined):
            continue
        if punct:
            sentences.append(joined)
            buf = []
    if buf:
        sentences.append(" ".join(buf).strip())
    return [s for s in sentences if s]
