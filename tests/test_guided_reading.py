# test_guided_reading.py - the sentences that were read become a voice

import numpy as np
import pytest
import soundfile as sf

from ccgen.core.guided_reading import GuidedReading, ReadSentence, timed_words
from ccgen.core.tasks import voices as voice_tasks
from ccgen.core.tasks.configs import CheckReadingConfig, SaveVoiceConfig
from ccgen.core.tasks.registry import create_task
from ccgen.core.voice_library import MAX_SAMPLE_S, SAMPLE_RATE, VoiceLibrary

_RATE = 16000


def _take(seconds, peak=0.4):
    """Half a second of quiet, a steady voice, and half a second of quiet."""
    voice = peak * np.sin(np.arange(int(seconds * _RATE)) * 0.07)
    return np.concatenate([np.zeros(_RATE // 2), voice, np.zeros(_RATE // 2)]).astype(np.float32)


@pytest.fixture
def reading(tmp_path):
    made = GuidedReading(str(tmp_path / "reading"), "en")
    for number, error in enumerate((0.1, 0.0, 0.3, 0.0, 0.2)):
        made.write_take(number, _take(4.0), _RATE)
        words = [{"word": f" one{number}", "start": 0.5, "end": 2.4}, {"word": " two.", "start": 2.5, "end": 4.5}]
        made.sentences.append(ReadSentence(f"one{number} two.", f"{number:02}.wav", error, words))
    return made


def test_a_reading_comes_back_as_it_was_saved(reading):
    assert GuidedReading.load(reading.save()) == reading


def test_the_sample_holds_the_sentences_heard_best_in_reading_order(reading):
    audio, words = reading.sample()
    assert "".join(w["word"] for w in words).strip() == "one0 two. one1 two. one3 two."
    assert audio.size / SAMPLE_RATE <= MAX_SAMPLE_S
    assert all(a["end"] <= b["start"] for a, b in zip(words, words[1:])) and words[-1]["end"] <= audio.size / SAMPLE_RATE


def test_everything_that_was_read_is_kept(reading):
    audio, sentences = reading.reading()
    assert [s["text"] for s in sentences] == [s.text for s in reading.sentences]
    assert sentences[-1]["end"] <= audio.size / SAMPLE_RATE and audio.size / SAMPLE_RATE > 20
    for sentence in sentences:  # each one is where it says
        piece = audio[int(sentence["start"] * SAMPLE_RATE): int(sentence["end"] * SAMPLE_RATE)]
        assert np.sqrt(np.mean(piece ** 2)) > 0.3


def test_heard_words_take_the_spelling_of_the_text():
    heard = [{"word": " the", "start": 0.0, "end": 0.7}, {"word": " Gray", "start": 0.7, "end": 1.2},
             {"word": " cat", "start": 1.2, "end": 2.4}]
    words = timed_words(heard, "The grey cat.", "en", (0.5, 2.0))
    assert [w["word"] for w in words] == [" The", " grey", " cat."]
    assert words[0]["start"] == 0.5 and words[-1]["end"] == 2.0  # recognition starts words too early


@pytest.mark.parametrize("language, text, heard", [("en", "The grey cat.", [" The", " graycat"]), ("ja", "今朝も電車が。", ["今朝", "も"])])
def test_a_sentence_whose_words_dont_line_up_stays_whole(language, text, heard):
    times = [{"word": word, "start": n, "end": n + 1.0} for n, word in enumerate(heard)]
    assert timed_words(times, text, language, (0.5, 2.0)) == [{"word": f" {text}", "start": 0.5, "end": 2.0}]


class TestTasks:
    def test_a_reading_becomes_a_voice_and_then_a_better_one_in_its_place(self, tmp_path, reading):
        library = VoiceLibrary(str(tmp_path / "voices"))

        def save(**options):
            result = create_task(SaveVoiceConfig(input_path=reading.save(), name="Amina", permission=True, reading=True,
                                                 source="microphone", library=library.folder, **options)).run()
            assert result.success, result.error
            return library.get(result.report["voice"])

        first = save()
        assert (first.language, first.source, len(first.sentences)) == ("en", "microphone", 5)
        assert sf.info(library.reading_path(first)).duration > sf.info(library.sample_path(first)).duration
        reading.sentences = reading.sentences[:3]
        second = save(replaces=first.key)
        assert second.id == first.id and [len(v.sentences) for v in library.voices()] == [3]

    def test_nothing_read_is_said_in_plain_words(self, tmp_path):
        path = GuidedReading(str(tmp_path / "reading"), "en").save()
        result = create_task(SaveVoiceConfig(input_path=path, name="A", permission=True, reading=True,
                                             library=str(tmp_path / "voices"))).run()
        assert not result.success and "Nothing was read" in result.error

    @pytest.mark.parametrize("heard, good", [("one two three four five", True), ("something else entirely here", False)])
    def test_a_sentence_is_heard_back(self, tmp_path, monkeypatch, heard, good):
        class Heard:
            def transcribe(self, audio, language, vad_filter):
                assert language == "en"
                return [{"text": heard, "words": [{"word": f" {w}", "start": n * 0.7, "end": (n + 1) * 0.7}
                                                  for n, w in enumerate(heard.split())]}]

        monkeypatch.setattr(voice_tasks, "load_transcriber", lambda _model: Heard())
        sf.write(tmp_path / "take.wav", _take(3.5), _RATE)
        result = create_task(CheckReadingConfig(input_path=str(tmp_path / "take.wav"), text="One two three four five.",
                                                language="en")).run()
        assert result.success, result.error
        assert (result.report["problem"] == "") is good and len(result.report["words"]) == (5 if good else 1)
