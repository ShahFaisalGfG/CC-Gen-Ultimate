# test_recording_checks.py - good and spoiled recordings are told apart, each with its own advice

import numpy as np
import pytest

from ccgen.config.defaults import DubbingDefaults
from ccgen.config.reading_texts import QUICK_COUNT, READING_TEXTS, SAMPLE_TEXTS
from ccgen.core import recording_checks as checks
from ccgen.engines.speech.line_check import normalize

_RATE = 16000


def _noise(seconds, db, seed=0):
    return (10 ** (db / 20) * np.random.default_rng(seed).standard_normal(int(seconds * _RATE))).astype(np.float32)


def _speech(seconds=4.0, peak=0.5, room=-65.0):
    """Syllables between two moments of quiet, in a room of some loudness."""
    time = np.arange(int(seconds * _RATE)) / _RATE
    voice = peak * np.sin(2 * np.pi * 180 * time) * np.clip(np.sin(2 * np.pi * 2 * time), 0, 1)
    quiet = np.zeros(int(0.5 * _RATE))
    sound = np.concatenate([quiet, voice, quiet]).astype(np.float32)
    return sound + _noise(sound.size / _RATE, room)


@pytest.mark.parametrize("sound, problem", [
    (_speech(), ""),
    (np.zeros(3 * _RATE, np.float32), checks.SILENT),
    (np.zeros(0, np.float32), checks.SILENT),
    (np.clip(_speech() * 6, -1, 1), checks.CLIPPED),
    (_speech(peak=0.01, room=-90), checks.QUIET),
    (_speech(room=-28), checks.NOISY),
    (_speech(seconds=0.5), checks.SHORT),
    (_speech(seconds=14), checks.SLOW),
])
def test_each_spoiled_recording_gets_its_own_advice(sound, problem):
    assert checks.sentence_problem(sound, _RATE) == problem


@pytest.mark.parametrize("db, loud", [(-65, False), (-50, False), (-35, True)])
def test_a_loud_room_is_noticed_before_anything_is_read(db, loud):
    assert bool(checks.room_problem(_noise(2, db), _RATE)) is loud


def test_speech_is_found_between_the_quiet():
    start, end = checks.speech_span(_speech(), _RATE)
    assert 0.4 <= start / _RATE <= 0.7 and 4.0 <= end / _RATE <= 4.6


_TEXT = "Did you remember to close the blue window before you left the house?"


@pytest.mark.parametrize("heard, seconds, problem", [
    ("did you remember to close the blue window before you left the house", 4.0, ""),
    ("Did you remember to close the blew window before she left the house?", 4.0, ""),
    ("Did you remember to close the blue", 2.0, checks.INCOMPLETE),
    ("My younger brother fixes old radios and sells them at the market.", 4.0, checks.OTHER_WORDS),
    ("", 4.0, checks.OTHER_WORDS),
    (_TEXT, 1.5, checks.RUSHED),
])
def test_the_words_are_compared_with_the_text(heard, seconds, problem):
    assert checks.words_problem(heard, _TEXT, "en", seconds) == problem


class TestTexts:
    def test_every_spoken_language_has_a_text_to_read_and_a_sentence_to_compare(self):
        languages = {code for _, code in DubbingDefaults.LANGUAGES}
        assert set(READING_TEXTS) == languages and set(SAMPLE_TEXTS) == languages
        assert {len(texts) for texts in READING_TEXTS.values()} == {10} and QUICK_COUNT == 3

    @pytest.mark.parametrize("language", sorted(READING_TEXTS))
    def test_a_text_reads_and_is_heard_back_without_doubt(self, language):
        """Digits and Latin names are heard back in several spellings, and no sentence comes twice."""
        texts = [t.text for t in READING_TEXTS[language]]
        assert len(set(texts)) == len(texts) and SAMPLE_TEXTS[language] not in texts
        assert not any(ch.isdigit() for text in texts for ch in text)
        assert any(t.rstrip()[-1] in "?？؟" for t in texts[:QUICK_COUNT]) or language == "ja"
        assert any(t.rstrip()[-1] in "!！" for t in texts[:QUICK_COUNT])

    def test_urdu_can_also_be_read_in_roman_letters(self):
        assert all(t.roman and t.roman.isascii() for t in READING_TEXTS["ur"])

    @pytest.mark.parametrize("language", sorted(READING_TEXTS))
    def test_a_sentence_fits_what_cloning_takes_when_read_calmly(self, language):
        limit = checks._RUSHED_IN.get(language, checks._RUSHED)
        for text in READING_TEXTS[language]:
            assert len(normalize(text.text, language).replace(" ", "")) / 9.0 < limit
