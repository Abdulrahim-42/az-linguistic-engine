"""Curated Azerbaijani lexicon: exceptions that orthography does not mark.

Everything here is a *reviewed exception table*, not a generated rule.  Per the
project grammar taxonomy each entry should eventually carry a citation; entries
without one are marked ``unverified`` in the comment next to them.

Tables
------
``STRESS_EXCEPTIONS``
    1-based index of the stressed syllable for words whose stress is *not* on
    the final syllable (mostly time adverbs, question words and loanwords).
``UNSTRESSED_SUFFIXES``
    Suffixes that do **not** take stress ("vurğu qəbul etməyən şəkilçilər"):
    they leave stress on the syllable before them.
``LONG_VOWEL_WORDS``
    Words with a lexically long vowel ("uzun sait") that the script does not
    mark, mapped to the 0-based character indices of the long vowels.
``ORTHOEPY_OVERRIDES``
    Word -> explicit IPA string, for the rare word whose pronunciation the
    general G2P rules get wrong.
"""

# --------------------------------------------------------------------------
# Stress ("vurğu") exceptions — stress on a non-final syllable.
# --------------------------------------------------------------------------
STRESS_EXCEPTIONS = {
    # Time / manner adverbs & function-like words (standard school lists).
    "dünən": 1,
    "bayaq": 1,
    "bildir": 1,
    "indi": 1,
    "necə": 1,
    "niyə": 1,
    "ancaq": 1,
    "sanki": 1,
    "bəlkə": 1,
    "əlbəttə": 1,
    "heç": 1,
    "bəzən": 1,
    "həmişə": 1,
    "əvvəlcə": 1,
    "yenə": 1,
    "məsələn": 1,
    "xüsusən": 2,
    "təxminən": 2,
    # Deictic place words: stress stays on the first syllable.
    "burada": 1,
    "orada": 1,
    "harada": 1,
    # International / Greek / Latin / Russian loanwords with non-final stress.
    "opera": 1,
    "texnika": 1,
    "lirika": 1,
    "algebra": 1,
    "logika": 1,
    "respublika": 2,
    "kosmos": 1,
    "radio": 1,
    "kompüter": 2,
    "televizor": 3,
}

# --------------------------------------------------------------------------
# Homographic stress pairs ("vurğuya görə mənası dəyişən sözlər")
# --------------------------------------------------------------------------
STRESS_HOMOGRAPHS: dict[str, list[dict[str, str | int]]] = {
    "alma": [
        {"stress_index": 1, "pos": "feil", "meaning": "almaq feilinin inkarı (alma!)"},
        {"stress_index": 2, "pos": "isim", "meaning": "meyvə adı (qırmızı alma)"},
    ],
    "gəlmə": [
        {"stress_index": 1, "pos": "feil", "meaning": "gəlmək feilinin inkarı (gəlmə!)"},
        {"stress_index": 2, "pos": "isim/sifət", "meaning": "başqa yerdən gəlmiş (gəlmə adam)"},
    ],
    "yazma": [
        {"stress_index": 1, "pos": "feil", "meaning": "yazmaq feilinin inkarı"},
        {"stress_index": 2, "pos": "isim", "meaning": "yazmaq işi / məsdər-isim"},
    ],
    "bağlama": [
        {"stress_index": 1, "pos": "feil", "meaning": "bağlamaq feilinin inkarı"},
        {"stress_index": 3, "pos": "isim", "meaning": "paket, bağlanmış şey"},
    ],
    "şaxta": [
        {"stress_index": 1, "pos": "isim", "meaning": "yeraltı mədən quyusu"},
        {"stress_index": 2, "pos": "isim", "meaning": "soyuq, don"},
    ],
    "akademik": [
        {"stress_index": 3, "pos": "sifət", "meaning": "elmi, akademiyaya aid"},
        {"stress_index": 4, "pos": "isim", "meaning": "akademiya üzvü olan alim"},
    ],
    "elektrik": [
        {"stress_index": 2, "pos": "isim", "meaning": "elektrik enerjisi / sahə"},
        {"stress_index": 3, "pos": "isim", "meaning": "elektrik ustası"},
    ],
}

# --------------------------------------------------------------------------
# Suffixes that reject stress ("vurğu qəbul etməyən şəkilçilər").
# --------------------------------------------------------------------------
UNSTRESSED_SUFFIXES = (
    "dır", "dir", "dur", "dür",
    "tır", "tir", "tur", "tür",
    "mı", "mi", "mu", "mü",
    "kı", "ki", "ku", "kü",
    "gil",
    "stan", "istan",
    "sov", "ov", "ova", "yev", "yeva",
    "cana", "cənə",
    "arkən", "ərkən", "kən",
    "dıqca", "dikcə", "duqca", "dükcə",
    "madan", "mədən",
    "sınız", "siniz", "sunuz", "sünüz",
    "am", "əm", "san", "sən", "ıq", "ik", "uq", "ük",
    "la", "lə",
)

# --------------------------------------------------------------------------
# Lexically long vowels ("bəzi saitlərin uzun tələffüzü").
# --------------------------------------------------------------------------
LONG_VOWEL_WORDS = {
    "saat": {1},
    "səadət": {1},
    "maarif": {1},
    "camaat": {2},
    "təbii": {3},
    "bədii": {3},
    "alim": {0},
    "şair": {1},
    "dairə": {1},
    "qənaət": {3},
    "əla": {2},
    "məna": {1},
    "bəzi": {1},
    "tətil": {1},
    "təmir": {1},
    "tərif": {1},
    "xüsusi": {4},
    "rəsmi": {4},
    "ədalət": {2},
    "cəsarət": {3},
    "şikayət": {3},
    "xalq": set(),
}


# --------------------------------------------------------------------------
# Word-level pronunciation overrides (rare).
# --------------------------------------------------------------------------
ORTHOEPY_OVERRIDES: dict[str, str] = {}

# --------------------------------------------------------------------------
# Lexicology ("Leksikologiya"): Homonyms, Synonyms, Antonyms, Phraseologisms
# --------------------------------------------------------------------------
HOMONYMS: dict[str, list[dict[str, str]]] = {
    "at": [{"pos": "isim", "meaning": "heyvan"}, {"pos": "feil", "meaning": "atmaq"}],
    "gül": [{"pos": "isim", "meaning": "çiçək"}, {"pos": "feil", "meaning": "gülmək"}],
    "yay": [{"pos": "isim", "meaning": "ilin fəsli / silah"}, {"pos": "feil", "meaning": "yaymaq"}],
    "yaz": [{"pos": "isim", "meaning": "bahar fəsli"}, {"pos": "feil", "meaning": "yazmaq"}],
    "qaz": [{"pos": "isim", "meaning": "quş / yanacaq maddə"}, {"pos": "feil", "meaning": "qazmaq"}],
    "üz": [{"pos": "isim", "meaning": "sima / səth"}, {"pos": "feil", "meaning": "üzmək / qoparmaq"}],
    "saç": [{"pos": "isim", "meaning": "başdakı tük"}, {"pos": "feil", "meaning": "saçmaq"}],
    "bel": [{"pos": "isim", "meaning": "bədən üzvü / alət"}],
    "baş": [{"pos": "isim", "meaning": "bədən üzvü / rəhbər"}],
    "dil": [{"pos": "isim", "meaning": "danışıq vasitəsi / bədən üzvü"}],
    "göz": [{"pos": "isim", "meaning": "görmə üzvü / otaq bölməsi"}],
    "dağ": [{"pos": "isim", "meaning": "hündür yer / yanmış iz"}],
    "bağ": [{"pos": "isim", "meaning": "meyvə bağı / ip, düyün"}],
    "dolu": [{"pos": "sifət", "meaning": "boş olmayan"}, {"pos": "isim", "meaning": "yağıntı növü"}],
    "kök": [{"pos": "isim", "meaning": "bitki hissəsi / sözün kökü"}, {"pos": "sifət", "meaning": "gombul"}],
    "düz": [{"pos": "sifət", "meaning": "əyriliyi olmayan"}, {"pos": "feil", "meaning": "düzmək"}, {"pos": "isim", "meaning": "çöl, düzənlik"}],
    "yaş": [{"pos": "isim", "meaning": "ömür ili / göz yaşı"}, {"pos": "sifət", "meaning": "nəm, islaq"}],
    "ac": [{"pos": "sifət", "meaning": "yemək istəyən"}, {"pos": "feil", "meaning": "açmaq (dialekt/feil deyil: acımaq/ac)"}],
    "yol": [{"pos": "isim", "meaning": "keçid"}, {"pos": "feil", "meaning": "yolmaq"}],
    "oyun": [{"pos": "isim", "meaning": "əyləncə / kələk"}],
}

SYNONYMS: dict[str, list[str]] = {
    "gözəl": ["qəşəng", "göyçək", "yaraşıqlı"],
    "böyük": ["iri", "nəhəng", "uca"],
    "kiçik": ["balaca", "xırda", "cır"],
    "yaxşı": ["əla", "gözəl", "münasib"],
    "pis": ["yaman", "bəd", "yararsız"],
    "ürək": ["qəlb", "könül"],
    "vətən": ["yurd", "diyar", "el"],
    "danışmaq": ["söyləmək", "demək", "bəhs etmək"],
    "baxmaq": ["nəzər salmaq", "seyr etmək"],
    "tez": ["cəld", "sürətli", "yeyin"],
}

ANTONYMS: dict[str, str] = {
    "ağ": "qara",
    "qara": "ağ",
    "böyük": "kiçik",
    "kiçik": "böyük",
    "yaxşı": "pis",
    "pis": "yaxşı",
    "uzun": "qısa",
    "qısa": "uzun",
    "gecə": "gündüz",
    "gündüz": "gecə",
    "isti": "soyuq",
    "soyuq": "isti",
    "açıq": "qapalı",
    "qapalı": "açıq",
    "əvvəl": "sonra",
    "sonra": "əvvəl",
    "getmək": "gəlmək",
    "gəlmək": "getmək",
    "gözəl": "çirkin",
    "çirkin": "gözəl",
}

PHRASEOLOGISMS: dict[str, str] = {
    "ağzına su almaq": "susmaq, danışmamaq",
    "dil tökmək": "yalvarmaq, şirin dillə razı salmağa çalışmaq",
    "göz yummaq": "bilərəkdən görməməzliyə vurmaq",
    "ürəyi yanmaq": "yazığı gəlmək, acımaq",
    "qulaq asmaq": "dinləmək",
    "baş çəkmək": "ziyarət etmək, yoxlamaq",
    "əldən düşmək": "çox yorulmaq",
    "ayaq saxlamaq": "dayanmaq",
    "söz vermək": "vəd etmək",
    "can vermək": "ölmək / həyat bəxş etmək",
    "gözü qalmaq": "çox istəmək, tamahsılanmaq",
    "başı çıxmaq": "anlamaq, bacarmaq",
    "dilə gəlmək": "danışmağa başlamaq",
    "qəlbinə dəymək": "incitmək",
}

LEXICAL_LAYERS: dict[str, str] = {
    "əsr": "alınma (ərəb)",
    "kitab": "alınma (ərəb)",
    "məktəb": "alınma (ərəb)",
    "şagird": "alınma (fars)",
    "kompüter": "neologizm / alınma (beynəlmiləl)",
    "internet": "neologizm / alınma (beynəlmiləl)",
    "süni intellekt": "termin / neologizm",
    "fonem": "termin (dilçilik)",
    "morfologiya": "termin (dilçilik)",
    "sintaksis": "termin (dilçilik)",
    "sayğı": "arxaizm / yenidən işlənən",
    "oğuz": "arxaizm / tarixizm",
    "xış": "arxaizm / tarixizm",
    "bəli": "ümumişlək",
    "çörək": "ümumişlək",
}


def lookup_lexicology(word: str) -> dict:
    """Return lexicological annotations (homonyms, synonyms, antonyms, layer)."""
    from nlp.alphabet import az_lower

    w = az_lower(word)
    return {
        "is_homonym": w in HOMONYMS,
        "homonyms": HOMONYMS.get(w, []),
        "synonyms": SYNONYMS.get(w, []),
        "antonym": ANTONYMS.get(w),
        "lexical_layer": LEXICAL_LAYERS.get(w, "ümumişlək"),
    }


def find_phraseologisms(text: str) -> list[dict[str, str]]:
    """Detect known Azerbaijani phraseological units in ``text``."""
    from nlp.alphabet import az_lower

    lowered = az_lower(text)
    found: list[dict[str, str]] = []
    for idiom, meaning in PHRASEOLOGISMS.items():
        # Match on the root prefix (first words) so inflected forms like "qulaq asdı" match too
        parts = idiom.split()
        stem = " ".join(parts[:-1]) + " " + parts[-1][:-3] if parts[-1].endswith(("maq", "mək")) else idiom
        if idiom in lowered or (len(parts) >= 2 and stem in lowered):
            found.append({"phrase": idiom, "meaning": meaning})
    return found


# Optional external lexicon extension (apps/ml-engine/data/az_lexicon.json)
def _load_external_lexicon() -> None:
    import json
    from pathlib import Path

    ext_path = Path(__file__).resolve().parents[1] / "data" / "az_lexicon.json"
    if not ext_path.exists():
        return
    try:
        data = json.loads(ext_path.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(data, dict):
        return
    for w, idx in (data.get("stress_exceptions") or {}).items():
        STRESS_EXCEPTIONS[str(w)] = int(idx)
    for w, positions in (data.get("long_vowel_words") or {}).items():
        LONG_VOWEL_WORDS[str(w)] = set(positions)
    for w, ipa in (data.get("orthoepy_overrides") or {}).items():
        ORTHOEPY_OVERRIDES[str(w)] = str(ipa)


_load_external_lexicon()


def long_vowel_positions(word: str) -> set[int]:
    """Return 0-based character indices realised as long vowels.

    Combines the curated word list with the productive "adjacent identical
    vowels -> long" rule (e.g. ``saat``, ``camaat``).
    """
    from nlp.alphabet import az_lower, VOWELS

    lowered = az_lower(word)
    positions: set[int] = set(LONG_VOWEL_WORDS.get(lowered, set()))
    chars = list(lowered)
    for i in range(len(chars) - 1):
        if chars[i] in VOWELS and chars[i] == chars[i + 1]:
            positions.add(i)
    return positions
