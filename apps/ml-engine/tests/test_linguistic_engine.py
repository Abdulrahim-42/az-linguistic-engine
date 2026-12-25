"""Comprehensive pytest suite for the AzLingo Azerbaijani linguistic engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nlp.alphabet import (
    AZ_ALPHABET,
    CONSONANTS,
    VOWELS,
    az_lower,
    az_upper,
    consonant_features,
    obeys_vowel_harmony,
    vowel_features,
)
from nlp.lemma import get_lemma, is_lemma
from nlp.lexicon import find_phraseologisms, lookup_lexicology
from nlp.morphology import decline, derive, morphological_analyze, pluralize, possess
from nlp.phoneme import orthoepy_pronunciation
from nlp.syllable import find_stress, hyphenate, split_syllables
from nlp.syntax import classify_sentence
from services.analyzer_service import analyze_text, analyze_text_full
from tts.frontend import normalize_az_text, prepare_for_tts


def test_alphabet_and_vowel_harmony():
    assert len(AZ_ALPHABET) == 32
    assert len(VOWELS) == 9
    assert len(CONSONANTS) == 23
    assert az_lower("BAKI İLƏ İŞ") == "bakı ilə iş"
    assert az_upper("bakı ilə iş") == "BAKI İLƏ İŞ"
    assert obeys_vowel_harmony("məktəblər") is True
    assert obeys_vowel_harmony("dünya") is False
    assert vowel_features("ə")["backness"] == "incə"
    assert vowel_features("o")["rounding"] == "dodaqlanan"
    assert consonant_features("m")["sonorant"] is True


def test_orthoepy_rules():
    assert orthoepy_pronunciation("saat") == "[sa:t]"
    assert orthoepy_pronunciation("ailə") == "[ayilə]"
    assert orthoepy_pronunciation("doqquz") == "[dokkuz]"
    assert orthoepy_pronunciation("şənbə") == "[şəmbə]"
    assert orthoepy_pronunciation("otaq") == "[otax]"
    assert orthoepy_pronunciation("çörək") == "[çörəx']"
    assert orthoepy_pronunciation("kitab") == "[kitap]"
    assert orthoepy_pronunciation("getdi") == "[geddi]"
    assert orthoepy_pronunciation("insanlar") == "[insannar]"
    assert orthoepy_pronunciation("xalq") == "[xalk]"


def test_syllables_hyphenation_and_stress():
    assert split_syllables("məktəblərimiz") == ["mək", "təb", "lə", "ri", "miz"]
    assert split_syllables("Bakı") == ["ba", "kı"]
    assert hyphenate("Azərbaycan") == "Azər-bay-can"
    assert find_stress("dünən") == 1
    assert find_stress("kitabdır") == 2
    assert find_stress("gəlirsiniz") == 2
    assert find_stress("respublika") == 2


def test_morphology_and_stem_alternations():
    assert pluralize("kitab") == "kitablar"
    assert possess("otaq", "3sg") == "otağı"
    assert possess("çörək", "1sg") == "çörəyim"
    assert possess("burun", "3sg") == "burnu"
    assert possess("su", "3sg") == "suyu"
    assert decline("su", "genitive") == "suyun"
    assert decline("xətt", "ablative") == "xətdən"
    assert decline("xətt", "accusative") == "xətti"
    assert decline("kitab", "locative", "1sg") == "kitabımda"
    assert derive("dəmir", "agent") == "dəmirçi"

    m1 = morphological_analyze("kitablarımızda")
    assert m1["pos"] == "isim"
    assert m1["lemma"] == "kitab"
    assert m1["features"]["case"] == "yerlik"
    assert m1["features"]["possessive"] == "1pl"
    assert m1["features"]["number"] == "cəm"

    m2 = morphological_analyze("oxuyaraq")
    assert m2["pos"] == "feil"
    assert m2["features"]["non_finite"] == "feili bağlama"


def test_context_disambiguation_homographs():
    noun_ctx = analyze_text("Qırmızı alma yedim.")
    alma_noun = [w for w in noun_ctx if w["word"] == "alma"][0]
    assert alma_noun["pos"] == "isim"
    assert alma_noun["stress_index"] == 2

    verb_ctx = analyze_text("Onu alma!")
    alma_verb = [w for w in verb_ctx if w["word"] == "alma"][0]
    assert alma_verb["pos"] == "feil"
    assert alma_verb["stress_index"] == 1


def test_spaced_ordinals_and_hyphens_in_frontend():
    assert normalize_az_text("11 -ci fəsil") == "on birinci fəsil"
    assert normalize_az_text("bir -birinin") == "bir-birinin"
    prep = prepare_for_tts("XXI əsr: saat 14:30, 50 manat.")
    assert "iyirmi birinci əsr" in prep["normalized_text"]
    assert len(prep["prosody_segments"]) >= 2


def test_lexicon_and_syntax():
    assert is_lemma("xalq") is True
    assert get_lemma("ged") == "get"
    assert lookup_lexicology("gül")["is_homonym"] is True
    assert len(find_phraseologisms("O, dostuna qulaq asdı.")) == 1
    s1 = classify_sentence("Sən bu gün məktəbə getdinmi?")
    assert s1["purpose_type"] == "sual" and s1["intonation"] == "rising_question"
    full = analyze_text_full("Əlbəttə, biz qalib gələcəyik, çünki haqlıyıq.")
    assert full["syntax"]["sentences"][0]["structure"] == "tabeli mürəkkəb"
