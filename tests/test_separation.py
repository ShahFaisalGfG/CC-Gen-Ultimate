# test_separation.py - unit tests for taking the voices out of a soundtrack (no model is loaded)

import numpy as np
import pytest
import soundfile as sf

from ccgen.engines.separation import bandit_engine
from ccgen.engines.separation.base import OVERLAP_S, RATE, WINDOW_S, Separator
from ccgen.utils.callbacks import JobCancelled


class _Half(Separator):
    """Calls half of every window the voices, and counts the windows it is asked about."""

    def __init__(self):
        self.windows = 0

    def load(self, status_cb=None, progress_num_cb=None):
        pass

    def voices(self, sound):
        self.windows += 1
        return sound * 0.5


@pytest.fixture
def media(tmp_path):
    """20 seconds of a steady stereo tone."""
    tone = np.sin(np.arange(20 * RATE) * 0.02).astype(np.float32) * 0.5
    sf.write(tmp_path / "in.wav", np.stack([tone, -tone], axis=1), RATE, subtype="FLOAT")
    return tmp_path


def _background(media, engine, **kwargs):
    path = media / "background.flac"
    engine.write_background(str(media / "in.wav"), str(path), **kwargs)
    return sf.read(path, dtype="float32")[0]


class TestWriteBackground:
    def test_windows_join_without_a_seam(self, media):
        source, _ = sf.read(media / "in.wav", dtype="float32")
        got = _background(media, _Half())
        assert got.shape == source.shape
        assert np.abs(got - source / 2).max() < 1e-4

    def test_the_model_is_only_asked_where_somebody_speaks(self, media):
        engine = _Half()
        source, _ = sf.read(media / "in.wav", dtype="float32")
        got = _background(media, engine, speech=[(1.0, 2.0)])
        assert engine.windows == 1
        later = int((WINDOW_S + OVERLAP_S) * RATE)
        assert np.abs(got[later:] - source[later:]).max() < 1e-4
        assert np.abs(got[RATE: 2 * RATE] - source[RATE: 2 * RATE] / 2).max() < 1e-4

    def test_a_soundtrack_shorter_than_a_window(self, media):
        sf.write(media / "in.wav", np.full((RATE // 2, 2), 0.2, dtype=np.float32), RATE)
        assert _background(media, _Half()).shape == (RATE // 2, 2)

    def test_cancel_leaves_no_file(self, media):
        with pytest.raises(JobCancelled):
            _background(media, _Half(), cancelled=lambda: True)
        assert [p.name for p in media.iterdir()] == ["in.wav"]

    def test_progress_reaches_the_end(self, media):
        seen = []
        _background(media, _Half(), progress=lambda done, total: seen.append((done, total)))
        assert seen[-1][0] == seen[-1][1]


class TestBandit:
    def test_the_transform_is_undone_exactly(self):
        sound = np.random.default_rng(1).normal(0, 0.1, 30000).astype(np.float32)
        back = bandit_engine._sound(bandit_engine._spectrum(sound), sound.size)
        assert np.abs(back - sound).max() < 1e-5

    @pytest.mark.parametrize("left, right, looks", [(1.0, 1.0, 1), (1.4, 0.6, 2), (2.0, 0.0, 2)])
    def test_the_difference_is_looked_at_only_where_it_carries_voice(self, left, right, looks):
        class Session:
            looks = 0

            def run(self, _, inputs):
                self.looks += 1
                return [inputs["spec"].transpose(0, 2, 1, 3)]  # everything is voice

        engine = bandit_engine.BanditSeparator("cpu")
        engine._session = Session()
        voice = np.random.default_rng(2).normal(0, 0.1, RATE).astype(np.float32)
        sound = np.stack([left * voice, right * voice], axis=1)
        assert np.abs(engine.voices(sound) - sound).max() < 1e-4
        assert engine._session.looks == looks

    def test_music_beside_the_voice_is_no_reason_for_a_second_look(self):
        rng = np.random.default_rng(3)
        voice, music = (bandit_engine._spectrum(rng.normal(0, 0.1, 8 * RATE).astype(np.float32)) for _ in range(2))
        assert bandit_engine._repeated_share(voice, music) < bandit_engine._SIDE_VOICE
        assert bandit_engine._repeated_share(voice, music + 0.2 * voice) > bandit_engine._SIDE_VOICE

    def test_the_processor_goes_on_when_the_gpu_fails(self, monkeypatch):
        from ccgen.engines.devices import Accelerator

        class Session:
            def __init__(self, works):
                self.works = works

            def run(self, _, given):
                if not self.works:
                    raise RuntimeError("DXGI_ERROR_DEVICE_REMOVED")
                return [given["spec"].transpose(0, 2, 1, 3)]

        opened = []

        def onnx_session(path, device, probe):
            opened.append(device)
            on_gpu = device != "cpu"
            return Session(works=not on_gpu), Accelerator(None, "GPU (DirectML)" if on_gpu else "CPU")

        monkeypatch.setattr(bandit_engine, "ensure_separator", lambda progress: "folder")
        monkeypatch.setattr(bandit_engine, "onnx_session", onnx_session)
        engine = bandit_engine.BanditSeparator("auto")
        engine.load()
        sound = np.random.default_rng(1).normal(0, 0.1, (RATE, 2)).astype(np.float32)
        assert engine.voices(sound).shape == sound.shape
        assert opened == ["auto", "cpu"]
        assert bandit_engine.BanditSeparator("auto")._device == "cpu"  # the next file starts there

    def test_silence_is_not_looked_at(self):
        engine = bandit_engine.BanditSeparator("cpu")
        engine._session = object()
        assert not engine.voices(np.zeros((RATE, 2), dtype=np.float32)).any()
