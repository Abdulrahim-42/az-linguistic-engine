# Simple lemma list for demonstration
# In a real scenario, this should be a large dictionary loaded from JSON/DB

LEMMAS_SET = {
    "salam", "sağol", "gözəl", "kitab", "müəllim", "oxu", "yaz", "iş", "ev",
    "məktəb", "azərbaycan", "dil", "qələm", "dəniz", "səma", "ana", "ata",
    "bacı", "qardaş", "yaxşı", "pis", "böyük", "kiçik", "qara", "ağ",
    "qırmızı", "yaşıl", "mavi", "göy", "sarı", "günəş", "ay", "ulduz",
    "kompüter", "telefon", "maşın", "yol", "küçə", "şəhər", "kənd",
    "insan", "adam", "uşaq", "körpə", "baba", "nənə", "xala", "bibi",
    "dayı", "əmi", "dost", "yoldaş", "mən", "sən", "o", "biz", "siz", "onlar",
    "nə", "necə", "niyə", "haçan", "hara", "kim"
}

# Mapping for irregular forms if needed
LEMMA_MAPPING = {
    "ged": "get",
    "ed": "et",
    "gəl": "gəl" 
}

def is_lemma(word: str) -> bool:
    """Checks if the word is a known lemma (root word)."""
    return word in LEMMAS_SET or word in LEMMA_MAPPING

def get_lemma(word: str) -> str:
    """Returns the lemma of a word if known, otherwise returns the word itself."""
    return LEMMA_MAPPING.get(word, word)
