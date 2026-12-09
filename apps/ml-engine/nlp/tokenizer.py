import re

from nlp.phoneme import az_lower


def tokenize(text: str):
    cleaned = az_lower(text)
    tokens = re.findall(r"\b\w+\b", cleaned)
    return tokens
