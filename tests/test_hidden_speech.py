# test_hidden_speech.py - which parts of a recording Whisper listens to when loud sound hides speech

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ccgen.engines.captions import hidden_speech
from ccgen.engines.captions.hidden_speech import HiddenSpeech, find_hidden_speech, is_made_up
from ccgen.engines.captions.whisper_engine import WhisperEngine

RATE = 16000
FRAMES = RATE / 512  # the detector's answers in a second


@pytest.fixture
def recording(monkeypatch):
    """Build a recording from (seconds, loudness, how sure the detector is of speech) and find what is hidden in it."""
    def find(*pieces):
        sound = [np.full(int(seconds * RATE), loudness, dtype=np.float32) for seconds, loudness, _ in pieces]
        signs = [np.full(round(seconds * FRAMES), sign) for seconds, _, sign in pieces]
        monkeypatch.setattr(hidden_speech, "get_vad_model", lambda: lambda _samples: np.concatenate(signs)[:, None])
        return find_hidden_speech(np.concatenate(sound))
    return find


def test_speech_under_music_is_listened_to_with_what_is_around_it(recording):
    hidden = recording((8, 0.1, 0.9), (20, 0.1, 0.0), (1.6, 0.1, 0.1), (20, 0.1, 0.0))
    assert hidden.stretches == pytest.approx([0, 11, 25, 32.6], abs=0.1)
    assert hidden.clear.size / RATE == pytest.approx(8.5, abs=0.1)  # the language is told by clear speech only


def test_stretches_close_to_each_other_are_heard_as_one(recording):
    hidden = recording((8, 0.1, 0.0), (0.64, 0.1, 0.2), (6.4, 0.1, 0.0), (0.64, 0.1, 0.2), (8, 0.1, 0.0))
    assert hidden.stretches == pytest.approx([5, 18.7], abs=0.1) and hidden.clear.size == 0


def test_a_plain_talk_is_left_to_the_detector(recording):
    assert recording((8, 0.1, 0.9), (4, 0.001, 0.1), (8, 0.1, 0.9)) is None  # a quiet pause
    assert recording((8, 0.1, 0.9), (1, 0.1, 0.0), (8, 0.1, 0.9)) is None  # one loud breath


def test_music_silence_and_nothing_at_all_hide_no_speech(recording):
    assert recording((60, 0.2, 0.01)) is None
    assert recording((60, 0.0, 0.0)) is None
    assert find_hidden_speech(np.zeros(100, dtype=np.float32)) is None


def test_the_detector_answers_for_every_512_samples():
    assert find_hidden_speech(np.zeros(RATE * 2 + 5, dtype=np.float32)) is None  # with the one in use


def _line(text, no_speech, sure):
    return SimpleNamespace(start=1.0, end=2.0, text=text, words=[], no_speech_prob=no_speech, avg_logprob=sure)


def test_only_a_line_that_is_doubtful_twice_is_made_up():
    assert is_made_up(_line(" You", 0.93, -0.83))
    assert not is_made_up(_line(" The gardener visited a small orchard.", 0.79, -0.08))
    assert not is_made_up(_line(" Run! Run!", 0.05, -0.75))


@pytest.mark.parametrize("clear, chosen, language", [(RATE * 4, None, "en"), (0, "ur", "ur"), (0, None, "cy")])
def test_the_engine_hears_the_stretches_once_it_knows_the_language(clear, chosen, language):
    found = HiddenSpeech([5.0, 18.5], np.zeros(clear, dtype=np.float32))
    used = language != "cy"  # which is what the music sounds like
    lines = [_line(" You", 0.9, -0.8), _line(" Run!", 0.1, -0.4)]
    with patch("ccgen.engines.captions.whisper_engine.WhisperModel") as model_class, \
            patch("ccgen.engines.captions.whisper_engine.find_hidden_speech", return_value=found) as find:
        model = model_class.return_value
        model.transcribe.return_value = (iter(lines), MagicMock(language="cy", duration_after_vad=30.0))
        model.detect_language.return_value = ("en", 0.9, [])
        engine = WhisperEngine(model_name="tiny", device="cpu")
        engine.load()
        heard = engine.transcribe(np.zeros(RATE * 30, dtype=np.float32), chosen)
        asked = model.transcribe.call_args.kwargs
        assert [line["text"] for line in heard] == ([" Run!"] if used else [" You", " Run!"])
        assert asked["clip_timestamps"] == ([5.0, 18.5] if used else "0") and asked["vad_filter"] is not used
        assert asked["language"] == (language if used else None) and heard[-1]["language"] == language
        model.transcribe.return_value = (iter([]), MagicMock(language="en", duration_after_vad=1.0))
        engine.transcribe(np.zeros(RATE, dtype=np.float32), vad_filter=False)
        assert find.call_count == 1  # everything is heard anyway
        assert model.transcribe.call_args.kwargs["clip_timestamps"] == "0"
