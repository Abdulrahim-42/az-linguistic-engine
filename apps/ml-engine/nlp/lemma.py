"""Azerbaijani lemmatization and stem-alternation restoration."""

from nlp.alphabet import az_lower

LEMMAS_SET = {
    "salam", "sağol", "gözəl", "kitab", "müəllim", "oxu", "yaz", "iş", "ev",
    "məktəb", "azərbaycan", "dil", "qələm", "dəniz", "səma", "ana", "ata",
    "bacı", "qardaş", "yaxşı", "pis", "böyük", "kiçik", "qara", "ağ",
    "qırmızı", "yaşıl", "mavi", "göy", "sarı", "günəş", "ay", "ulduz",
    "kompüter", "telefon", "maşın", "yol", "küçə", "şəhər", "kənd",
    "insan", "adam", "uşaq", "körpə", "baba", "nənə", "xala", "bibi",
    "dayı", "əmi", "dost", "yoldaş", "mən", "sən", "o", "biz", "siz", "onlar",
    "nə", "necə", "niyə", "haçan", "hara", "kim", "vətən", "torpaq", "su",
    "çörək", "otaq", "budaq", "ürək", "çiçək", "əmək", "külək", "mələk",
    "get", "et", "gəl", "gör", "bil", "al", "ver", "dur", "otur", "danış",
    "dinlə", "sev", "yaşa", "çalış", "başla", "bitir", "düşün", "anla",
}

# Irregular / stem-alternating forms -> canonical lemma
LEMMA_MAPPING = {
    # Verb t -> d alternation
    "ged": "get",
    "ed": "et",
    "güt": "güd",
    # Two-syllable vowel-drop nouns ("bezi ikihecali isimlərdə son saitin düşməsi")
    "burn": "burun",
    "ağz": "ağız",
    "qarn": "qarın",
    "aln": "alın",
    "boyn": "boyun",
    "oğl": "oğul",
    "beyn": "beyin",
    "qoyn": "qoyun",
    "çiyn": "çiyin",
    "əyn": "əyin",
    "ism": "isim",
    "qism": "qisim",
    "şəkl": "şəkil",
    "fəsl": "fəsil",
    "sətr": "sətir",
    "xətr": "xətir",
    "ömr": "ömür",
    "səbr": "səbir",
    "qəbr": "qəbir",
    "zəhr": "zəhir",
    "kəsr": "kəsir",
    "heyf": "heyif",
    "sinf": "sinif",
    "eyb": "eyib",
}


def restore_stem_alternation(stem: str) -> str:
    """Restore ``ğ -> q``, ``y -> k``, ``d -> t``, and vowel-drop stems."""
    s = az_lower(stem)
    if s in LEMMA_MAPPING:
        return LEMMA_MAPPING[s]
    if s.endswith("ğ") and len(s) >= 3:
        candidate = s[:-1] + "q"
        if candidate in LEMMAS_SET or len(candidate) >= 4:
            return candidate
    if s.endswith("əy") or s.endswith("iy") or s.endswith("üy"):
        candidate = s[:-1] + "k"
        if candidate in LEMMAS_SET or len(candidate) >= 4:
            return candidate
    return s


def is_lemma(word: str) -> bool:
    """Checks if the word is a known lemma (root word)."""
    w = az_lower(word)
    return w in LEMMAS_SET or w in LEMMA_MAPPING


def get_lemma(word: str) -> str:
    """Returns the canonical lemma of a word."""
    w = az_lower(word)
    if w in LEMMAS_SET:
        return w
    return restore_stem_alternation(w)
