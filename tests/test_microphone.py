# test_microphone.py - a microphone's bytes become samples, whatever its format; no microphone is opened

import numpy as np
import pytest
from PySide6.QtMultimedia import QAudioDevice, QAudioFormat

from ccgen.services import microphone as mic
from tests.fake_api import ensure_app

_Format = QAudioFormat.SampleFormat


@pytest.fixture
def microphone():
    ensure_app()
    return mic.Microphone()


@pytest.mark.parametrize("sample, raw", [
    (_Format.Int16, np.array([16384, -16384], np.int16)), (_Format.Int32, np.array([2 ** 30, -(2 ** 30)], np.int32)),
    (_Format.Float, np.array([0.5, -0.5], np.float32)), (_Format.UInt8, np.array([192, 64], np.uint8)),
])
def test_every_format_becomes_the_same_samples(microphone, sample, raw):
    microphone._sample = sample
    assert microphone._decode(raw.tobytes()).tolist() == [0.5, -0.5]


def test_two_channels_are_mixed_and_a_split_sample_waits_for_its_rest(microphone):
    microphone._channels = 2
    data = np.array([16384, 0, -16384, 0], np.int16).tobytes()
    assert microphone._decode(data[:5]).tolist() == [0.25]
    assert microphone._decode(data[5:]).tolist() == [-0.25]


def test_a_pc_without_a_microphone_says_so(microphone, monkeypatch):
    monkeypatch.setattr(mic.QMediaDevices, "audioInputs", staticmethod(lambda: []))
    monkeypatch.setattr(mic.QMediaDevices, "defaultAudioInput", staticmethod(QAudioDevice))
    assert mic.microphones() == [] and not microphone.start("gone") and not microphone.open
