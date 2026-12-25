# test_mixdown.py - unit tests for laying the new voice over the background

import numpy as np
import pytest
import soundfile as sf

from ccgen.core.mixdown import TRACK_RATE, background_gain, matching_gain, mix, voice_level


def _write(path, value, seconds, channels=1):
    sf.write(path, np.full((int(seconds * TRACK_RATE), channels), value, dtype=np.float32), TRACK_RATE, subtype="PCM_16")
    return str(path)


def test_the_mix_is_as_long_as_the_longer_sound(tmp_path):
    speech, bed = _write(tmp_path / "s.wav", 0.2, 1), _write(tmp_path / "b.wav", 0.1, 2, channels=2)
    mix(speech, bed, str(tmp_path / "m.wav"), 1.0, 0.5)
    sound, rate = sf.read(tmp_path / "m.wav", dtype="float32")
    assert (rate, sound.shape) == (TRACK_RATE, (2 * TRACK_RATE, 2))
    assert sound[100, 0] == pytest.approx(0.25, abs=1e-3)
    assert sound[-100, 1] == pytest.approx(0.05, abs=1e-3)


def test_loud_sounds_are_rounded_off_not_clipped(tmp_path):
    speech, bed = _write(tmp_path / "s.wav", 0.9, 1), _write(tmp_path / "b.wav", 0.9, 1, channels=2)
    mix(speech, bed, str(tmp_path / "m.wav"), 1.0, 1.0)
    assert 0.85 < sf.read(tmp_path / "m.wav")[0].max() < 1.0


def test_background_choices():
    assert background_gain("keep") == 1.0
    assert 0.3 < background_gain("quieter") < 0.4
    assert background_gain("remove") == 0.0


def test_the_new_speech_is_matched_within_limits():
    assert matching_gain(0.1, 0.2) == pytest.approx(2.0)
    assert matching_gain(0.01, 0.9) < 3.0
    assert matching_gain(0.0, 0.2) == matching_gain(0.2, 0.0) == 1.0


def test_voice_level_is_measured_inside_the_cues():
    audio = np.concatenate([np.full(1000, 0.9), np.full(1000, 0.2)]).astype(np.float32)
    assert voice_level(audio, 1000, [{"start": 1.0, "end": 2.0}]) == pytest.approx(0.2)
