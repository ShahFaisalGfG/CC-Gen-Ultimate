# test_consent.py - the sentence that lets a voice leave the app: its code, how it is heard, and who read it

import json
import os

import numpy as np
import pytest
import soundfile as sf

from ccgen.config.consent_texts import CODE_DIGITS, CONSENT_TEXTS
from ccgen.config.defaults import DubbingDefaults
from ccgen.core import consent
from ccgen.core.consent import ConsentQuestion, consent_problem, new_question
from ccgen.core.recording_checks import INCOMPLETE, OTHER_WORDS, SHORT
from ccgen.core.tasks import voices as voice_tasks
from ccgen.core.tasks.configs import CheckConsentConfig
from ccgen.core.tasks.registry import create_task
from ccgen.core.voice_library import VoiceLibrary
from ccgen.engines.speech import voice_print

_RATE = 48000


def spoken(seconds=8.0, loud=0.4, rate=_RATE):
    """Sound with quiet around it, as somebody who speaks."""
    voice = loud * np.sin(np.arange(int(seconds * rate)) * 0.05)
    return np.concatenate([np.zeros(rate // 2), voice, np.zeros(rate // 2)]).astype(np.float32)


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(str(tmp_path / "voices"))


@pytest.fixture
def amina(library):
    return library.save("Amina", spoken(4.0), _RATE, [{"word": " Good", "start": 0.6, "end": 4.0}], "en", "file", True)


@pytest.fixture
def check(library, amina, tmp_path, monkeypatch):
    """Check a recording in which these words are heard, spoken by the same person or another one."""
    def run(heard, same=True, sound=None):
        sf.write(tmp_path / "said.wav", spoken() if sound is None else sound, _RATE)
        monkeypatch.setattr(voice_tasks, "_heard", lambda _sound, _language: (heard, []))
        monkeypatch.setattr(voice_tasks, "voice_print_cached", lambda: True)
        prints = iter([np.array([2.0, 0.0]), np.array([1.0, 0.8] if same else [0.3, 0.8])])
        monkeypatch.setattr(voice_print, "_voice_print", lambda *_: next(prints))
        result = create_task(CheckConsentConfig(input_path=str(tmp_path / "said.wav"), voice=amina.key,
                                                library=library.folder)).run()
        assert result.success, result.error
        return result.report["problem"]

    return run


class TestSentence:
    def test_every_spoken_language_has_one(self):
        assert set(CONSENT_TEXTS) == {code for _, code in DubbingDefaults.LANGUAGES}
        assert all(len(text.words) == len(CODE_DIGITS) for text in CONSENT_TEXTS.values())

    @pytest.mark.parametrize("language", CONSENT_TEXTS)
    def test_it_is_heard_as_written_and_with_the_code_in_digits(self, language):
        for _ in range(20):
            question = new_question(language)
            digits = CONSENT_TEXTS[language].text.format(code=" ".join(question.code))
            joined = CONSENT_TEXTS[language].text.format(code=question.code)
            for heard in (question.text, digits, joined):
                assert consent_problem(heard, question, 9.0) == ""

    @pytest.mark.parametrize("language", CONSENT_TEXTS)
    def test_another_code_is_noticed(self, language):
        question, other = new_question(language), CONSENT_TEXTS[language].text.format(code="2 2 2 2")
        assert consent_problem(other, question, 9.0) == consent.WRONG_CODE

    @pytest.mark.parametrize("heard, problem", [
        ("four, seven, two, mine", ""), ("4 7 29", ""), ("four, evan, too, wind", ""), ("four, door, too, wind", consent.WRONG_CODE),
        ("nine, two, seven, four", consent.WRONG_CODE)])
    def test_one_digit_may_be_misheard(self, heard, problem):
        question = ConsentQuestion("en", "4729", CONSENT_TEXTS["en"].text.format(code="four, seven, two, nine"))
        assert consent_problem(CONSENT_TEXTS["en"].text.format(code=heard), question, 9.0) == problem

    def test_codes_differ_and_an_unknown_language_gets_english(self):
        assert len({new_question("en").code for _ in range(50)}) > 20
        assert new_question("it").language == "en"

    def test_urdu_can_be_read_in_latin_letters(self):
        assert new_question("ur").roman.startswith("Meri ijazat") and new_question("en").roman == ""

    def test_other_words_and_half_a_sentence_are_told(self):
        question = ConsentQuestion("en", "4729", "I agree that this app may copy my voice. My code is four, seven, two, nine.")
        assert consent_problem("My code is 4729.", question, 4.0) == INCOMPLETE
        assert consent_problem("The morning train was late again, so I walked along the river 4729.", question,
                               6.0) == OTHER_WORDS


class TestLibrary:
    def test_the_code_stays_until_it_was_read_and_then_changes(self, library, amina):
        question = library.consent_question(amina.key)
        assert library.consent_question("amina") == question
        voice = library.give_consent(amina.key, spoken(), "heard", 0.987654)
        assert voice.consent["text"] == question.text and voice.consent["similar"] == 0.988 and voice.consent["given"]
        assert library.get(amina.key).consent == voice.consent
        assert library.consent_question(amina.key) != question
        library.rename("Amina", "Zara")
        assert library.for_outside("Zara").consent == voice.consent

    def test_the_reader_can_have_it_in_their_language(self, library, amina):
        first = library.consent_question(amina.key)
        urdu = library.consent_question(amina.key, "ur")
        assert (first.language, urdu.language) == ("en", "ur")
        assert library.consent_question(amina.key) == urdu == library.consent_question(amina.key, "ur")

    def test_a_voice_without_it_doesnt_leave(self, library, amina, tmp_path):
        with pytest.raises(ValueError, match="Amina can't be used outside"):
            library.export(amina.key, str(tmp_path / "a.ccvoice"))
        assert not (tmp_path / "a.ccvoice").exists()

    def test_without_its_recording_it_doesnt_count(self, library, amina):
        library.give_consent(amina.key, spoken(), "heard", 0.9)
        os.remove(os.path.join(library.folder, amina.id, "consent.wav"))
        assert library.get(amina.key).consent == {}

    def test_another_recording_of_the_voice_needs_it_again(self, library, amina):
        library.give_consent(amina.key, spoken(), "heard", 0.9)
        library.save("Amina", spoken(5.0), _RATE, [{"word": " Hi", "start": 0.6, "end": 5.0}], "en", "file", True,
                     replaces=amina.key)
        assert library.get(amina.key).consent == {}

    def test_a_damaged_question_is_asked_anew(self, library, amina):
        library.consent_question(amina.key)
        path = os.path.join(library.folder, amina.id, "consent-question.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(["no"], fh)
        assert library.consent_question(amina.key).language == "en"


class TestCheck:
    def test_the_sentence_in_the_same_voice_is_kept_with_it(self, library, amina, check):
        text = library.consent_question(amina.key).text
        assert check(text) == ""
        assert library.for_outside(amina.key).consent["heard"] == text
        assert sf.info(os.path.join(library.folder, amina.id, "consent.wav")).samplerate == _RATE

    def test_somebody_else_reading_it_changes_nothing(self, library, amina, check):
        assert check(library.consent_question(amina.key).text, same=False) == consent.OTHER_VOICE
        assert library.get(amina.key).consent == {}

    def test_an_old_recording_has_another_code(self, library, amina, check):
        assert check(CONSENT_TEXTS["en"].text.format(code="2 2 2 2")) == consent.WRONG_CODE

    def test_a_sound_that_cant_be_it_isnt_listened_to(self, library, amina, check):
        assert check(library.consent_question(amina.key).text, sound=spoken(0.5)) == SHORT
