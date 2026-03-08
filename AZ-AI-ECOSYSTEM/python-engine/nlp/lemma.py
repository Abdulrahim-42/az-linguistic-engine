# Simple lemma list for demonstration
# In a real scenario, this should be a large dictionary loaded from JSON/DB
LEMMAS = {
    "gözəl": "gözəl",
    "kitab": "kitab",
    "müəllim": "müəllim",
    "oxu": "oxu",
    "yaz": "yaz",
    "iş": "iş",
    "ev": "ev",
    "məktəb": "məktəb",
    "azərbaycan": "azərbaycan",
    "dil": "dil"
}

def get_lemma(word: str):
    return LEMMAS.get(word, word)
