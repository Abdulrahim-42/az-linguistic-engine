"""S0 Azerbaijani Linguistic Frontend — pure-code text normalizer and G2P bridge.

Converts raw Azerbaijani text (numbers, currency, percentages, dates, times,
abbreviations, punctuation) into spoken Azerbaijani words before TTS or STT
evaluation, with zero external API dependencies.
"""

import re
import unicodedata

from nlp.phoneme import az_lower, text_to_phonemes

_ONES = {
    0: "sıfır",
    1: "bir",
    2: "iki",
    3: "üç",
    4: "dörd",
    5: "beş",
    6: "altı",
    7: "yeddi",
    8: "səkkiz",
    9: "doqquz",
}

_TENS = {
    10: "on",
    20: "iyirmi",
    30: "otuz",
    40: "qırx",
    50: "əlli",
    60: "altmış",
    70: "yetmiş",
    80: "səksən",
    90: "doxsan",
}

_SCALES = [
    (10**9, "milyard"),
    (10**6, "milyon"),
    (10**3, "min"),
]

_MONTHS = {
    1: "yanvar",
    2: "fevral",
    3: "mart",
    4: "aprel",
    5: "may",
    6: "iyun",
    7: "iyul",
    8: "avqust",
    9: "sentyabr",
    10: "oktyabr",
    11: "noyabr",
    12: "dekabr",
}

_ABBREVIATIONS = {
    "və s.": "və sair",
    "və b.": "və başqaları",
    "məs.": "məsələn",
    "təxm.": "təxminən",
    "dəq.": "dəqiqə",
    "san.": "saniyə",
    "man.": "manat",
    "qəp.": "qəpik",
    "prof.": "professor",
    "dr.": "doktor",
    "akad.": "akademik",
    "şəh.": "şəhər",
    "ray.": "rayon",
    "küç.": "küçə",
    "səh.": "səhifə",
    "mln": "milyon",
    "mlrd": "milyard",
    "kq": "kiloqram",
    "km": "kilometr",
    "sm": "santimetr",
    "mm": "millimetr",
}

_ROMAN_MAP = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
    "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15,
    "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20, "XXI": 21,
}

_ORDINAL_SUFFIX_BY_LAST_VOWEL = {
    "a": "ıncı",
    "ı": "ıncı",
    "e": "inci",
    "ə": "inci",
    "i": "inci",
    "o": "uncu",
    "u": "uncu",
    "ö": "üncü",
    "ü": "üncü",
}


def az_upper(text: str) -> str:
    """Locale-safe Azerbaijani uppercasing (ı -> I, i -> İ)."""
    normalized = unicodedata.normalize("NFC", text or "")
    return normalized.replace("ı", "I").replace("i", "İ").upper()


def number_to_az_words(value: int) -> str:
    """Convert an integer (up to 999,999,999,999) into Azerbaijani words."""
    if value < 0:
        return f"mənfi {number_to_az_words(-value)}"
    if value < 10:
        return _ONES[value]

    parts: list[str] = []
    remainder = value

    for scale_val, scale_name in _SCALES:
        if remainder >= scale_val:
            q, remainder = divmod(remainder, scale_val)
            # "min" (1000) is said as "min", not "bir min", whereas "bir milyon" uses "bir"
            if scale_val == 1000 and q == 1:
                parts.append(scale_name)
            else:
                parts.append(f"{number_to_az_words(q)} {scale_name}")

    if remainder >= 100:
        hundreds, remainder = divmod(remainder, 100)
        parts.append("yüz" if hundreds == 1 else f"{_ONES[hundreds]} yüz")

    if remainder >= 10:
        tens = (remainder // 10) * 10
        remainder = remainder % 10
        parts.append(_TENS[tens])

    if remainder > 0:
        parts.append(_ONES[remainder])

    return " ".join(parts)


def ordinal_to_az_words(value: int) -> str:
    """Convert an integer into an Azerbaijani ordinal using 4-way vowel harmony."""
    cardinal = number_to_az_words(value)
    last_vowel = "i"
    for ch in reversed(cardinal):
        if ch in _ORDINAL_SUFFIX_BY_LAST_VOWEL:
            last_vowel = ch
            break
    suffix = _ORDINAL_SUFFIX_BY_LAST_VOWEL[last_vowel]
    # Drop final vowel if the cardinal already ends in a vowel (iki -> ikinci, altı -> altıncı)
    if cardinal[-1] in _ORDINAL_SUFFIX_BY_LAST_VOWEL:
        suffix = suffix[1:]
    return f"{cardinal}{suffix}"


def decimal_to_az_words(integer_str: str, frac_str: str) -> str:
    """Convert decimal string '12.5' / '12,05' -> 'on iki tam onda beş'."""
    int_words = number_to_az_words(int(integer_str))
    frac_len = len(frac_str)
    frac_val = int(frac_str)
    if frac_val == 0:
        return int_words
    denom = {1: "onda", 2: "yüzdə", 3: "mində"}.get(frac_len)
    if denom:
        return f"{int_words} tam {denom} {number_to_az_words(frac_val)}"
    digits = " ".join(_ONES[int(d)] for d in frac_str)
    return f"{int_words} vergül {digits}"


def _replace_dates(text: str) -> str:
    def _sub(match: re.Match) -> str:
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        month_word = _MONTHS.get(month)
        if not (1 <= day <= 31 and month_word):
            return match.group(0)
        return f"{number_to_az_words(day)} {month_word} {ordinal_to_az_words(year)} il"

    return re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", _sub, text)


def _replace_times(text: str) -> str:
    def _sub(match: re.Match) -> str:
        hour, minute = int(match.group(1)), int(match.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return match.group(0)
        if minute == 0:
            return f"saat {number_to_az_words(hour)}"
        return f"{number_to_az_words(hour)} {number_to_az_words(minute)}"

    return re.sub(r"\b(\d{1,2}):(\d{2})\b", _sub, text)


def _replace_currency_and_percent(text: str) -> str:
    def _sub_percent(match: re.Match) -> str:
        raw_num = match.group(1).replace(",", ".")
        if "." in raw_num:
            i_part, f_part = raw_num.split(".", 1)
            return f"{decimal_to_az_words(i_part, f_part)} faiz"
        return f"{number_to_az_words(int(raw_num))} faiz"

    text = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", _sub_percent, text)
    text = re.sub(r"%\s*(\d+(?:[.,]\d+)?)", _sub_percent, text)

    def _sub_currency(num_str: str, unit_word: str) -> str:
        clean = num_str.replace(",", ".")
        if "." in clean:
            i_part, f_part = clean.split(".", 1)
            if unit_word == "manat" and len(f_part) <= 2:
                qepik = int(f_part.ljust(2, "0"))
                if qepik == 0:
                    return f"{number_to_az_words(int(i_part))} manat"
                return f"{number_to_az_words(int(i_part))} manat {number_to_az_words(qepik)} qəpik"
            return f"{decimal_to_az_words(i_part, f_part)} {unit_word}"
        return f"{number_to_az_words(int(clean))} {unit_word}"

    text = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(?:AZN|azn|₼|man\.?)\b",
        lambda m: _sub_currency(m.group(1), "manat"),
        text,
    )
    text = re.sub(
        r"\$\s*(\d+(?:[.,]\d+)?)",
        lambda m: _sub_currency(m.group(1), "dollar"),
        text,
    )
    text = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(?:USD|usd|\$)",
        lambda m: _sub_currency(m.group(1), "dollar"),
        text,
    )
    text = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(?:EUR|eur|€)",
        lambda m: _sub_currency(m.group(1), "avro"),
        text,
    )
    return text


def _replace_ordinals_and_numbers(text: str) -> str:
    text = re.sub(
        r"\b(\d{1,4})\s*-(?:c[ıiuü]|nc[ıiuü])\b",
        lambda m: ordinal_to_az_words(int(m.group(1))),
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"(?<!\w)(-?\d+)[.,](\d+)\b",
        lambda m: (
            f"mənfi {decimal_to_az_words(m.group(1)[1:], m.group(2))}"
            if m.group(1).startswith("-")
            else decimal_to_az_words(m.group(1), m.group(2))
        ),
        text,
    )
    text = re.sub(
        r"(?<!\w)-?\d{1,12}\b",
        lambda m: number_to_az_words(int(m.group(0))),
        text,
    )
    return text


def normalize_az_text(text: str) -> str:
    """Normalize Azerbaijani text into clean spoken form suitable for TTS/STT."""
    if not text:
        return ""
    out = unicodedata.normalize("NFC", text).strip()
    out = out.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    out = out.replace("—", " - ").replace("–", " - ")
    # Join ASR-spaced hyphenated compounds (e.g. "bir -birinin" -> "bir-birinin")
    out = re.sub(r"\b([A-Za-zƏəĞğIıİiÖöÜüÇçŞş]+)\s+-([A-Za-zƏəĞğIıİiÖöÜüÇçŞş]+)\b", r"\1-\2", out)

    # Expand multi-word and unit abbreviations safely (case-preserving lowercase check)
    for abbr, spoken in _ABBREVIATIONS.items():
        pattern = re.compile(rf"(?<!\w){re.escape(abbr)}(?!\w)", flags=re.IGNORECASE)
        out = pattern.sub(spoken, out)

    out = _replace_dates(out)
    out = _replace_times(out)
    out = _replace_currency_and_percent(out)
    # Roman numerals followed by ordinal-context nouns (e.g. XXI əsr -> iyirmi birinci əsr)
    out = re.sub(
        r"\b(XXI|XX|XIX|XVIII|XVII|XVI|XV|XIV|XIII|XII|XI|X|IX|VIII|VII|VI|V|IV|III|II|I)\s+(əsr|fəsil|cild|sinif|hissə|dövr|bölmə)\b",
        lambda m: f"{ordinal_to_az_words(_ROMAN_MAP[m.group(1)])} {m.group(2)}",
        out,
    )
    out = _replace_ordinals_and_numbers(out)
    out = re.sub(r"\s+", " ", out).strip()
    return out


_TTS_PAUSE_MS = {
    ",": 150,
    ";": 220,
    ":": 220,
    ".": 400,
    "!": 400,
    "?": 400,
    "…": 500,
}

_TTS_BREAK_RE = re.compile(r"([,;:.!?…]+)")


def split_tts_segments(text: str) -> list[tuple[str, int]]:
    """Split text into ``(clause, trailing_pause_ms)`` pairs at punctuation.

    The VITS/MMS tokenizer deletes every character outside its 42-token vocab
    (punctuation included), so punctuation can never carry prosody inside the
    model. We instead synthesise each clause on its own and insert real silence
    while joining the audio, so commas/periods/exclamations become audible
    pauses and each clause gets its own intonation contour.
    """
    text = (text or "").strip()
    if not text:
        return []

    parts = _TTS_BREAK_RE.split(text)
    segments: list[tuple[str, int]] = []
    for idx in range(0, len(parts), 2):
        clause = parts[idx].strip()
        marks = parts[idx + 1] if idx + 1 < len(parts) else ""
        if clause:
            pause_ms = max((_TTS_PAUSE_MS.get(mark, 0) for mark in marks), default=0)
            segments.append((clause, pause_ms))
    return segments


def normalize_for_stt_eval(text: str) -> str:
    """Canonical lowercase punctuation-free Azerbaijani text for WER/CER scoring."""
    spoken = az_lower(normalize_az_text(text))
    cleaned = re.sub(r"[^\w\səğıöüçş]", " ", spoken)
    return re.sub(r"\s+", " ", cleaned).strip()


def prepare_for_tts(text: str) -> dict:
    """Return normalized text, word list, stress/orthoepy, prosody segments, and IPA."""
    from nlp.phoneme import orthoepy_pronunciation
    from nlp.syllable import find_stress, split_syllables
    from nlp.syntax import analyze_syntax

    normalized = normalize_az_text(text)
    words = re.findall(r"[A-Za-zƏəĞğIıİiÖöÜüÇçŞş]+", normalized)
    word_phonemes = [
        {
            "word": w,
            "orthoepy": orthoepy_pronunciation(w),
            "ipa": "".join(text_to_phonemes(w)),
            "syllables": split_syllables(w),
            "stress_index": find_stress(w),
        }
        for w in words
    ]
    return {
        "original_text": text,
        "normalized_text": normalized,
        "ipa_text": " ".join(item["ipa"] for item in word_phonemes),
        "word_count": len(words),
        "words": word_phonemes,
        "prosody_segments": [{"clause": c, "pause_ms": p} for c, p in split_tts_segments(normalized)],
        "syntax": analyze_syntax(normalized),
    }
