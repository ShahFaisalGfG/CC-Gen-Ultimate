# test_urdu_roman_map.py - Urdu <-> Roman Urdu as people type it

import pytest

from ccgen.engines.transliteration.urdu_roman_map import by_rules, roman_to_urdu, urdu_to_roman


class TestUrduToRoman:
    @pytest.mark.parametrize("urdu, roman", [
        ("کیا حال ہے پیارے؟", "kya haal hai piyare?"),
        ("مجھے نہیں معلوم کہ وہ آج کہاں ہے۔", "mujhe nahi maloom ke woh aaj kahan hai."),
        ("زبان، کتاب، بات", "zabaan, kitaab, baat"),
    ])
    def test_it_reads_as_people_write(self, urdu, roman):
        assert urdu_to_roman(urdu) == roman

    def test_a_word_nobody_was_asked_about_gets_its_vowels(self):
        word = "کمپیوٹرستان"
        spelled = urdu_to_roman(word)
        assert spelled.isascii() and spelled.startswith("comp") or spelled.startswith("kamp")
        assert sum(letter in "aeiou" for letter in spelled) >= 4

    def test_vowel_marks_and_arabic_letters_do_not_hide_a_word(self):
        assert urdu_to_roman("زَبان") == urdu_to_roman("زبان")
        assert urdu_to_roman("كتاب") == urdu_to_roman("کتاب")  # the Arabic keyboard's kaf
        assert urdu_to_roman("ا\u0653ج") == urdu_to_roman("آج")

    def test_everything_else_stays(self):
        assert urdu_to_roman("CC-Gen   میں ۳.۵ GB (نہیں)؛ ۱۰٪") == "CC-Gen   mein 3.5 GB (nahi); 10%"
        assert urdu_to_roman("") == ""


class TestRomanToUrdu:
    @pytest.mark.parametrize("roman, urdu", [
        ("kya haal hai", "کیا حال ہے"),
        ("Mujhe nahi maloom tum kahan ho, jaldi ghar aao!", "مجھے نہیں معلوم تم کہاں ہو، جلدی گھر آؤ!"),
        ("KYA khan baat?", "کیا خان بات؟"),
    ])
    def test_words_people_write(self, roman, urdu):
        assert roman_to_urdu(roman) == urdu

    def test_everything_else_stays(self):
        assert roman_to_urdu("3.5 GB. acha...") == "3.5 " + roman_to_urdu("GB") + "۔ اچھا۔۔۔"
        assert roman_to_urdu("") == ""

    def test_there_and_back(self):
        original = "کیا حال ہے؟ مجھے نہیں معلوم۔"
        assert roman_to_urdu(urdu_to_roman(original)) == original


def test_the_most_exact_rule_wins():
    rules = {"00a": "x", "01ab": "y", "11#a#": "z"}
    assert (by_rules(rules, "ab"), by_rules(rules, "a"), by_rules(rules, "ca")) == ("y", "z", "x")
