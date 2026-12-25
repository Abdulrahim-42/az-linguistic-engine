"""Azerbaijani morphology: suffix allomorphy, inflection and segmentation.

Azerbaijani is agglutinative; suffixes carry archiphonemes whose surface form
is chosen by the **vowel-harmony law** ("ahəng qanunu") and by **consonant
assimilation**:

* vowel harmony picks the front/back (and, for high vowels, rounded/unrounded)
  variant of a suffix to match the stem's last vowel;
* consonant assimilation devoices a suffix-initial ``d`` after a voiceless
  stem-final consonant (``kitab-da`` but ``səs-tə`` in pronunciation);
* vowel-final stems insert a **linking consonant** (``n`` / ``y``) before
  vowel-initial suffixes (``ata`` -> ``atanın``, ``ata`` -> ``ataya``).

This module provides the productive rules plus the documented lexical
exceptions (final-vowel deletion in a few disyllabic nouns).  It also keeps the
legacy :func:`analyze_word` segmenter used by ``services.analyzer_service``.

Confidence note: the harmony tables are standard.  Individual paradigms marked
below should still be spot-checked against a cited grammar before being called
``verified_rule``.
"""

import json
import os

from nlp.alphabet import (
    BACK_VOWELS,
    ROUNDED_VOWELS,
    VOICED_TO_VOICELESS,
    VOWELS,
    az_lower,
    is_vowel,
    is_voiceless,
    last_vowel,
)
from nlp.lemma import get_lemma, restore_stem_alternation

# --------------------------------------------------------------------------
# Legacy suffix inventory (used by analyze_word for segmentation).
# --------------------------------------------------------------------------
_DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "suffixes.json")
try:
    with open(_DATA_PATH, encoding="utf-8") as _f:
        SUFFIXES = json.load(_f)
        SUFFIXES.sort(key=len, reverse=True)
except FileNotFoundError:
    SUFFIXES = []

# --------------------------------------------------------------------------
# Vowel harmony
# --------------------------------------------------------------------------
CASES = ("nominative", "genitive", "dative", "accusative", "locative", "ablative")


def pick_2(stem: str, back_form: str, front_form: str) -> str:
    """Choose a two-way (back/front) suffix variant from the stem's last vowel."""
    vowel = last_vowel(stem)
    return back_form if (vowel is None or vowel in BACK_VOWELS) else front_form


def pick_4(stem: str, back_unrounded: str, front_unrounded: str,
           back_rounded: str, front_rounded: str) -> str:
    """Choose a four-way suffix variant (harmony x rounding) from the stem."""
    vowel = last_vowel(stem)
    back = vowel is None or vowel in BACK_VOWELS
    rounded = vowel is not None and vowel in ROUNDED_VOWELS
    if back:
        return back_rounded if rounded else back_unrounded
    return front_rounded if rounded else front_unrounded


def assimilate(suffix: str, stem: str) -> str:
    """Devoice a suffix-initial voiced consonant after a voiceless stem-final.

    This is the *pronounced* form ("səs-də" is said [sæstæ]); standard spelling
    keeps the voiced letter.
    """
    if suffix and stem and is_voiceless(stem[-1]) and suffix[0] in VOICED_TO_VOICELESS:
        return VOICED_TO_VOICELESS[suffix[0]] + suffix[1:]
    return suffix


# --------------------------------------------------------------------------
# Final-vowel deletion ("sonu saitlə bitən bəzi ikihecalı isimlərdə sait düşür")
# --------------------------------------------------------------------------
VOWEL_DELETION = {
    "burun": "burn",
    "ağız": "ağz",
    "qarın": "qarn",
    "alın": "aln",
    "boyun": "boyn",
    "oğul": "oğl",
    "beyin": "beyn",
    "qoyun": "qoyn",
    "çiyin": "çiyn",
    "əyin": "əyn",
    "isim": "ism",
    "qisim": "qism",
    "şəkil": "şəkl",
    "fəsil": "fəsl",
    "sətir": "sətr",
    "xətir": "xətr",
    "ömür": "ömr",
    "səbir": "səbr",
    "qəbir": "qəbr",
    "zəhir": "zəhr",
    "kəsir": "kəsr",
    "heyif": "heyf",
    "sinif": "sinf",
    "eyib": "eyb",
}


def _stem_for_suffix(noun: str, suffix: str) -> str:
    """Return the stem to attach ``suffix`` to, applying vowel deletion and
    ``q -> ğ`` / ``k -> y`` consonant softening before vowel-initial suffixes."""
    lowered = az_lower(noun)
    if suffix[:1] in VOWELS:
        if lowered in VOWEL_DELETION:
            return VOWEL_DELETION[lowered]
        vowel_count = sum(1 for ch in lowered if ch in VOWELS)
        if vowel_count >= 2:
            if lowered.endswith("q"):
                return lowered[:-1] + "ğ"
            if lowered.endswith("k"):
                return lowered[:-1] + "y"
    # Consonant-initial suffix after a twin-consonant root ("xətt", "sirr",
    # "həll", "hiss", "fənn", "haqq", "zidd", "sədd") drops one twin consonant.
    if suffix and suffix[0] not in VOWELS and len(lowered) >= 3 and lowered[-1] == lowered[-2] and lowered[-1] not in VOWELS:
        return noun[:-1]
    return noun


# --------------------------------------------------------------------------
# Inflection
# --------------------------------------------------------------------------
def pluralize(noun: str) -> str:
    """Plural form: ``-lar`` / ``-lər`` ("tək və cəm isimlər")."""
    suf = pick_2(noun, "lar", "lər")
    return _stem_for_suffix(noun, suf) + suf


_POSSESSIVE = {
    # person: (after-consonant variants, after-vowel form)
    "1sg": (("ım", "im", "um", "üm"), "m"),
    "2sg": (("ın", "in", "un", "ün"), "n"),
    "3sg": (("ı", "i", "u", "ü"), ("sı", "si", "su", "sü")),
    "1pl": (("ımız", "imiz", "umuz", "ümüz"), ("mız", "miz", "muz", "müz")),
    "2pl": (("ınız", "iniz", "unuz", "ünüz"), ("nız", "niz", "nuz", "nüz")),
    "3pl": (("ları", "ləri"), ("ları", "ləri")),
}


def possess(noun: str, person: str) -> str:
    """Attach a possessive suffix ("ismin mənsubiyyətə görə dəyişməsi").

    ``person`` is one of ``1sg 2sg 3sg 1pl 2pl 3pl``.
    """
    if person not in _POSSESSIVE:
        raise ValueError(f"unknown possessive person: {person!r}")
    lowered = az_lower(noun)
    # "su" and "nə" take linking consonant 'y' instead of 's' (suyu, nəyi).
    if lowered in {"su", "nə"} and person == "3sg":
        return lowered + pick_4(lowered, "yu", "yi", "yu", "yü")
    cons_forms, vowel_form = _POSSESSIVE[person]
    after_vowel = bool(noun) and is_vowel(noun[-1])
    stem = _stem_for_suffix(noun, vowel_form if after_vowel else "ı")
    if after_vowel:
        suffix = vowel_form if isinstance(vowel_form, str) else pick_4(stem, *vowel_form)
    else:
        suffix = pick_4(stem, *cons_forms)
    return stem + suffix


def decline(noun: str, case: str, possessive_person: str | None = None) -> str:
    """Inflect a noun for one of the six cases ("ismin hallanması").

    Cases: ``nominative genitive dative accusative locative ablative``.
    When ``possessive_person`` is given, the possessive suffix is attached first
    (``kitab`` -> ``kitabım`` -> ``kitabımda``).
    """
    if case not in CASES:
        raise ValueError(f"unknown case: {case!r}")

    stem = possess(noun, possessive_person) if possessive_person else noun
    after_vowel = bool(stem) and is_vowel(stem[-1])

    if case == "nominative":
        return stem
    if case == "genitive":
        if az_lower(stem) in {"su", "nə"}:
            suf = pick_4(stem, "yun", "yin", "yun", "yün")
        else:
            suf = pick_4(stem, "nın", "nin", "nun", "nün") if after_vowel else pick_4(stem, "ın", "in", "un", "ün")
        return _stem_for_suffix(stem, suf) + suf
    if case == "dative":
        suf = pick_2(stem, "ya", "yə") if after_vowel else pick_2(stem, "a", "ə")
        return _stem_for_suffix(stem, suf) + suf
    if case == "accusative":
        if az_lower(stem) in {"su", "nə"}:
            suf = pick_4(stem, "yu", "yi", "yu", "yü")
        else:
            suf = pick_4(stem, "nı", "ni", "nu", "nü") if after_vowel else pick_4(stem, "ı", "i", "u", "ü")
        return _stem_for_suffix(stem, suf) + suf
    if case == "locative":
        suf = pick_2(stem, "da", "də")
        return _stem_for_suffix(stem, suf) + suf
    if case == "ablative":
        suf = pick_2(stem, "dan", "dən")
        return _stem_for_suffix(stem, suf) + suf
    return stem  # unreachable


# --------------------------------------------------------------------------
# Derivation ("söz yaradıcılığı") — the most frequent deverbal/denominal affixes
# --------------------------------------------------------------------------
_DERIVATIONAL = {
    # kind: (variants, four_way?)
    "having": ("lı", "li", "lu", "lü"),        # -lı/-li ("-lı, -li, -lu, -lü")
    "without": ("sız", "siz", "suz", "süz"),   # -sız/-siz (privative)
    "abstract": ("lıq", "lik", "luq", "lüq"),  # -lıq/-lik (abstract noun)
    "agent": ("çı", "çi", "çu", "çü"),         # -çı/-çi (profession), c/ç harmony
}


def derive(stem: str, kind: str) -> str:
    """Derive a new word with a frequent denominal suffix.

    ``kind`` is one of ``having without abstract agent``.
    """
    if kind not in _DERIVATIONAL:
        raise ValueError(f"unknown derivational kind: {kind!r}")
    variants = _DERIVATIONAL[kind]
    return stem + pick_4(stem, *variants)


# --------------------------------------------------------------------------
# Legacy segmentation (kept for services.analyzer_service)
# --------------------------------------------------------------------------
def analyze_word(word: str):
    """Strip known suffixes from the end of ``word``.

    Returns ``(root, [suffixes_found])``.  Matching is greedy (longest suffix
    first) and stops when the stem is <= 2 characters.
    """
    detected_suffixes: list[str] = []
    current_stem = word

    while len(current_stem) > 2:
        found = False
        for suffix in SUFFIXES:
            if current_stem.endswith(suffix) and len(current_stem) - len(suffix) > 0:
                detected_suffixes.insert(0, suffix)
                current_stem = current_stem[: -len(suffix)]
                found = True
                break
        if not found:
            break

    return current_stem, detected_suffixes


# --------------------------------------------------------------------------
# Parts of Speech ("Nitq hissələri") & full morphological analysis
# --------------------------------------------------------------------------
PRONOUNS = {
    # Şəxs əvəzlikləri
    "mən": "şəxs", "sən": "şəxs", "o": "şəxs/işarə", "biz": "şəxs", "siz": "şəxs", "onlar": "şəxs",
    # İşarə əvəzlikləri
    "bu": "işarə", "elə": "işarə", "belə": "işarə", "həmin": "işarə", "həmən": "işarə",
    # Sual əvəzlikləri
    "kim": "sual", "nə": "sual", "hara": "sual", "hansı": "sual", "necə": "sual",
    "nə cür": "sual", "neçə": "sual", "nə qədər": "sual", "haçan": "sual", "niyə": "sual",
    # Təyini və qayıdış əvəzlikləri
    "hər": "təyini", "bütün": "təyini", "həmin": "işarə", "öz": "qayıdış", "özüm": "qayıdış",
    "hamı": "qeyri-müəyyən", "kimsə": "qeyri-müəyyən", "nəsə": "qeyri-müəyyən",
    "heç kim": "qeyri-müəyyən", "heç nə": "qeyri-müəyyən", "bəzi": "qeyri-müəyyən",
}

POSTPOSITIONS = {
    "üçün", "ilə", "görə", "kimi", "qədər", "haqqında", "barədə", "tərəf",
    "sarı", "doğru", "qarşı", "əvvəl", "sonra", "bəri", "savayı", "başqa",
    "qeyri", "özgə", "əlavə", "nəzərən", "xas", "əsasən", "dair", "aid",
}

CONJUNCTIONS = {
    "və", "amma", "ancaq", "lakin", "fəqət", "çünki", "əgər", "hərgah",
    "ki", "həm", "ya", "gah", "istər", "hətta", "beləliklə", "yəni",
}

PARTICLES = {
    "ən", "lap", "olduqca", "daha", "axı", "bəs", "məgər", "da", "də",
    "belə", "tək", "yalnız", "təkcə", "barı", "kaş", "gərək", "bəli",
    "xeyr", "hə", "yox", "məhz", "elə", "ki",
}

MODAL_WORDS = {
    "əlbəttə", "şübhəsiz", "doğrudan", "həqiqətən", "yəqin", "bəlkə",
    "görünür", "deyəsən", "məncə", "səncə", "bizcə", "deməli", "nəhayət",
    "ümumiyyətlə", "təəssüf", "xülasə", "müxtəsər",
}

INTERJECTIONS = {
    "ah", "oh", "eh", "ay", "oy", "uf", "vay", "heyif", "əfsus",
    "afərin", "yaşasın", "ura", "salam", "xudahafiz", "bəh-bəh",
}

NUMERALS = {
    "sıfır", "bir", "iki", "üç", "dörd", "beş", "altı", "yeddi", "səkkiz", "doqquz",
    "on", "iyirmi", "otuz", "qırx", "əlli", "altmış", "yetmiş", "səksən", "doxsan",
    "yüz", "min", "milyon", "milyard", "birinci", "ikinci", "üçüncü", "az", "çox", "xeyli",
}

ADVERBS = {
    "dünən", "bugün", "bu gün", "sabah", "indi", "bayaq", "bildir", "axşam", "səhər",
    "gecə", "gündüz", "həmişə", "bəzən", "burada", "orada", "harada", "yuxarı", "aşağı",
    "irəli", "geri", "içəri", "bayır", "yaxşı", "pis", "tez", "gec", "sürətlə", "əvvəlcə",
}

ADJECTIVES = {
    "gözəl", "yaxşı", "pis", "böyük", "kiçik", "qara", "ağ", "qırmızı", "yaşıl",
    "mavi", "göy", "sarı", "uzun", "qısa", "isti", "soyuq", "açıq", "qapalı",
    "yeni", "köhnə", "təmiz", "çirkli", "ucuz", "baha", "qıpqırmızı", "dümağ", "yamyaşıl",
}

_VERB_TENSES = (
    ("acaq", "qəti gələcək"), ("əcək", "qəti gələcək"),
    ("mış", "nəqli keçmiş"), ("miş", "nəqli keçmiş"), ("muş", "nəqli keçmiş"), ("müş", "nəqli keçmiş"),
    ("ır", "indiki"), ("ir", "indiki"), ("ur", "indiki"), ("ür", "indiki"),
    ("dı", "şühudi keçmiş"), ("di", "şühudi keçmiş"), ("du", "şühudi keçmiş"), ("dü", "şühudi keçmiş"),
    ("ar", "qeyri-qəti gələcək"), ("ər", "qeyri-qəti gələcək"),
)

_VERB_MOODS = (
    ("malı", "vacib"), ("məli", "vacib"),
    ("ası", "lazım"), ("əsi", "lazım"),
    ("sa", "şərt"), ("sə", "şərt"),
)

_VERB_NON_FINITE = (
    ("dıqca", "feili bağlama"), ("dikcə", "feili bağlama"), ("duqca", "feili bağlama"), ("dükcə", "feili bağlama"),
    ("arkən", "feili bağlama"), ("ərkən", "feili bağlama"),
    ("madan", "feili bağlama"), ("mədən", "feili bağlama"),
    ("araq", "feili bağlama"), ("ərək", "feili bağlama"),
    ("ınca", "feili bağlama"), ("incə", "feili bağlama"), ("unca", "feili bağlama"), ("üncə", "feili bağlama"),
    ("ıb", "feili bağlama"), ("ib", "feili bağlama"), ("ub", "feili bağlama"), ("üb", "feili bağlama"),
    ("an", "feili sifət"), ("ən", "feili sifət"),
)

_NOUN_CASES = (
    ("dan", "çıxışlıq"), ("dən", "çıxışlıq"),
    ("da", "yerlik"), ("də", "yerlik"),
    ("nın", "yiyəlik"), ("nin", "yiyəlik"), ("nun", "yiyəlik"), ("nün", "yiyəlik"),
    ("ın", "yiyəlik"), ("in", "yiyəlik"), ("un", "yiyəlik"), ("ün", "yiyəlik"),
    ("ya", "yönlük"), ("yə", "yönlük"), ("a", "yönlük"), ("ə", "yönlük"),
    ("nı", "təsirlik"), ("ni", "təsirlik"), ("nu", "təsirlik"), ("nü", "təsirlik"),
    ("ı", "təsirlik"), ("i", "təsirlik"), ("u", "təsirlik"), ("ü", "təsirlik"),
)

_POSSESSIVE_ENDINGS = (
    ("ımız", "1pl"), ("imiz", "1pl"), ("umuz", "1pl"), ("ümüz", "1pl"),
    ("ınız", "2pl"), ("iniz", "2pl"), ("unuz", "2pl"), ("ünüz", "2pl"),
    ("mız", "1pl"), ("miz", "1pl"), ("muz", "1pl"), ("müz", "1pl"),
    ("nız", "2pl"), ("niz", "2pl"), ("nuz", "2pl"), ("nüz", "2pl"),
    ("sı", "3sg"), ("si", "3sg"), ("su", "3sg"), ("sü", "3sg"),
    ("ım", "1sg"), ("im", "1sg"), ("um", "1sg"), ("üm", "1sg"),
    ("ın", "2sg"), ("in", "2sg"), ("un", "2sg"), ("ün", "2sg"),
    ("ı", "3sg"), ("i", "3sg"), ("u", "3sg"), ("ü", "3sg"),
)
_PLURALS = ("lar", "lər")
_QUESTION_PARTICLES = ("mı", "mi", "mu", "mü")
_COPULA_PERSON = ("dır", "dir", "dur", "dür", "sınız", "siniz", "sunuz", "sünüz", "am", "əm", "san", "sən", "ıq", "ik", "uq", "ük")
_DERIV_ADJECTIVE = ("lı", "li", "lu", "lü", "sız", "siz", "suz", "süz", "ımtıl", "imtil", "umtul", "ümtül", "sov", "dakı", "dəki")
_DERIV_NOUN = ("lıq", "lik", "luq", "lüq", "çı", "çi", "çu", "çü", "cı", "ci", "cu", "cü", "xana", "stan", "istan", "şünas")


def morphological_analyze(word: str) -> dict:
    """Comprehensive Azerbaijani morphological & POS analysis for ``word``."""
    lowered = az_lower(word)
    if not lowered:
        return {"word": word, "root": "", "lemma": "", "pos": "unknown", "structure": "sadə", "suffixes": [], "features": {}}

    # Closed-class check first (exact word)
    if lowered in PRONOUNS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "əvəzlik", "pos_subtype": PRONOUNS[lowered], "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in INTERJECTIONS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "nida", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in MODAL_WORDS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "modal söz", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in CONJUNCTIONS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "bağlayıcı", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in POSTPOSITIONS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "qoşma", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in PARTICLES:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "ədat", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in NUMERALS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "say", "pos_subtype": "müəyyən", "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in ADVERBS:
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "zərf", "pos_subtype": None, "structure": "sadə", "suffixes": [], "features": {}}
    if lowered in ADJECTIVES:
        degree = "çoxaltma" if lowered.startswith(("qıp", "düm", "yam", "göm", "sap", "bom")) else "adi"
        return {"word": lowered, "root": lowered, "lemma": lowered, "pos": "sifət", "pos_subtype": degree, "structure": "sadə", "suffixes": [], "features": {"degree": degree}}

    stem = lowered
    suffixes: list[str] = []
    features: dict[str, object] = {}
    pos = "isim"
    pos_subtype = None

    # 1. Question particle (-mı/-mi/-mu/-mü)
    for qp in _QUESTION_PARTICLES:
        if stem.endswith(qp) and len(stem) > len(qp) + 1:
            suffixes.insert(0, qp)
            stem = stem[: -len(qp)]
            features["question"] = True
            break

    # 2. Infinitive (-maq/-mək)
    if stem.endswith(("maq", "mək")) and len(stem) > 4:
        suf = stem[-3:]
        suffixes.insert(0, suf)
        stem = stem[:-3]
        pos = "feil"
        features["non_finite"] = "məsdər"
        if stem.endswith(("ma", "mə")) and len(stem) > 3:
            suffixes.insert(0, stem[-2:])
            stem = stem[:-2]
            features["polarity"] = "inkar"
        lemma = get_lemma(stem)
        return {
            "word": lowered, "root": stem, "lemma": lemma, "pos": pos, "pos_subtype": "məsdər",
            "structure": "mürəkkəb" if "-" in lowered else ("düzəltmə" if any(s in _DERIV_NOUN + _DERIV_ADJECTIVE for s in suffixes) else "sadə"),
            "suffixes": suffixes, "features": features,
        }

    # 3. Copula / personal ending
    for cp in _COPULA_PERSON:
        if stem.endswith(cp) and len(stem) > len(cp) + 1:
            suffixes.insert(0, cp)
            stem = stem[: -len(cp)]
            features["person_marker"] = cp
            break

    # 4. Verb tense / mood check
    verb_matched = False
    for suf, tense_name in _VERB_TENSES:
        if stem.endswith(suf) and len(stem) > len(suf) + 1:
            suffixes.insert(0, suf)
            stem = stem[: -len(suf)]
            pos = "feil"
            features["tense"] = tense_name
            verb_matched = True
            break
    if not verb_matched:
        for suf, mood_name in _VERB_MOODS:
            if stem.endswith(suf) and len(stem) > len(suf) + 1:
                suffixes.insert(0, suf)
                stem = stem[: -len(suf)]
                pos = "feil"
                features["mood"] = mood_name
                verb_matched = True
                break

    if not verb_matched:
        for suf, nf_name in _VERB_NON_FINITE:
            if stem.endswith(suf) and len(stem) > len(suf) + 1:
                suffixes.insert(0, suf)
                stem = stem[: -len(suf)]
                pos = "feil"
                features["non_finite"] = nf_name
                verb_matched = True
                break

    if verb_matched:
        if stem.endswith(("ma", "mə")) and len(stem) > 3:
            suffixes.insert(0, stem[-2:])
            stem = stem[:-2]
            features["polarity"] = "inkar"
        else:
            features["polarity"] = "təsdiq"
        lemma = get_lemma(stem)
        return {
            "word": lowered, "root": stem, "lemma": lemma, "pos": pos, "pos_subtype": features.get("tense") or features.get("mood"),
            "structure": "mürəkkəb" if "-" in lowered else "sadə",
            "suffixes": suffixes, "features": features,
        }

    # 5. Noun / nominal inflection: case -> possessive -> plural
    for suf, case_name in _NOUN_CASES:
        if stem.endswith(suf) and len(stem) > len(suf) + 1:
            suffixes.insert(0, suf)
            stem = stem[: -len(suf)]
            features["case"] = case_name
            break

    for suf, poss_person in _POSSESSIVE_ENDINGS:
        if stem.endswith(suf) and len(stem) > len(suf) + 1:
            suffixes.insert(0, suf)
            stem = stem[: -len(suf)]
            features["possessive"] = poss_person
            break

    for pl in _PLURALS:
        if stem.endswith(pl) and len(stem) > len(pl) + 1:
            suffixes.insert(0, pl)
            stem = stem[: -len(pl)]
            features["number"] = "cəm"
            break

    # 6. Derivational suffixes
    derivational_found = False
    for suf in _DERIV_ADJECTIVE:
        if stem.endswith(suf) and len(stem) > len(suf) + 1:
            suffixes.insert(0, suf)
            stem = stem[: -len(suf)]
            pos = "sifət"
            derivational_found = True
            break
    if not derivational_found:
        for suf in _DERIV_NOUN:
            if stem.endswith(suf) and len(stem) > len(suf) + 1:
                suffixes.insert(0, suf)
                stem = stem[: -len(suf)]
                pos = "isim"
                derivational_found = True
                break

    if not suffixes:
        # Fallback to legacy suffix stripper if nothing matched above
        legacy_root, legacy_sufs = analyze_word(lowered)
        if legacy_sufs:
            stem = legacy_root
            suffixes = legacy_sufs

    restored_root = restore_stem_alternation(stem)
    lemma = get_lemma(restored_root)
    if restored_root in ADJECTIVES and not derivational_found:
        pos = "sifət"
    elif restored_root in PRONOUNS:
        pos = "əvəzlik"
        pos_subtype = PRONOUNS[restored_root]
    elif restored_root in NUMERALS:
        pos = "say"

    structure = "mürəkkəb" if "-" in lowered else ("düzəltmə" if derivational_found else "sadə")
    return {
        "word": lowered,
        "root": restored_root,
        "lemma": lemma,
        "pos": pos,
        "pos_subtype": pos_subtype,
        "structure": structure,
        "suffixes": suffixes,
        "features": features,
    }


_STRESS_VERB_NOUN_HOMOGRAPHS = {"alma", "gəlmə", "yazma", "bağlama"}
_POS_HOMONYMS_NOUN_VERB = {"at", "gül", "yay", "yaz", "qaz", "üz", "saç", "yol"}
_NOMINAL_MODIFIERS = {"sifət", "say"}
_DEMONSTRATIVE_MODIFIERS = {"bu", "o", "həmin", "bir", "hər", "bütün", "mənim", "sənin", "onun", "bizim", "sizin"}


def disambiguate_sentence(analyses: list[dict], sentence_text: str = "") -> list[dict]:
    """Resolve POS and stress for homographs/homonyms using neighboring words.

    Handles classic Azerbaijani pairs such as ``qırmızı alma`` (noun, final
    stress) vs ``onu alma!`` (negative imperative verb, initial stress).
    """
    n = len(analyses)
    if n == 0:
        return analyses

    has_excl = "!" in sentence_text
    for i, item in enumerate(analyses):
        w = item.get("word", "")
        prev_item = analyses[i - 1] if i > 0 else None
        next_item = analyses[i + 1] if i < n - 1 else None
        prev_pos = prev_item.get("pos") if prev_item else None
        prev_word = prev_item.get("word") if prev_item else ""
        prev_case = (prev_item.get("features") or {}).get("case") if prev_item else None

        is_modified_nominal = (
            prev_pos in _NOMINAL_MODIFIERS
            or prev_word in _DEMONSTRATIVE_MODIFIERS
            or prev_case == "yiyəlik"
        )
        at_predicate_end = i == n - 1

        if w in _STRESS_VERB_NOUN_HOMOGRAPHS:
            if is_modified_nominal and not (at_predicate_end and has_excl):
                item["pos"] = "isim"
                item["pos_subtype"] = "ümumi"
                item["features"] = {**(item.get("features") or {}), "disambiguated": "context_nominal"}
                item["stress_override"] = "final"
            elif at_predicate_end or prev_case in {"təsirlik", "yönlük", "çıxışlıq", "yerlik"} or has_excl:
                item["pos"] = "feil"
                item["pos_subtype"] = "əmr/inkar"
                item["features"] = {**(item.get("features") or {}), "polarity": "inkar", "disambiguated": "context_verb"}
                item["stress_override"] = 1
            elif next_item and next_item.get("pos") == "feil":
                item["pos"] = "isim"
                item["stress_override"] = "final"
        elif w in _POS_HOMONYMS_NOUN_VERB and not item.get("suffixes"):
            if is_modified_nominal:
                item["pos"] = "isim"
                item["features"] = {**(item.get("features") or {}), "disambiguated": "context_nominal"}
            elif at_predicate_end and (prev_case in {"təsirlik", "yönlük", "yerlik"} or prev_pos in {"əvəzlik", "zərf"}):
                item["pos"] = "feil"
                item["pos_subtype"] = "əmr"
                item["features"] = {**(item.get("features") or {}), "disambiguated": "context_verb"}
    return analyses
