# test_watermark.py - the inaudible mark in cloned speech, and the switch that turns it off

import wave

import numpy as np
import pytest

from ccgen.core import jobs
from ccgen.core.dubbing import speak_text, synthesize_track
from ccgen.core.projects import ProjectStore
from ccgen.core.takes import TakeStore
from ccgen.engines.speech.cast import Cast, Role
from ccgen.engines.speech.watermark import mark
from tests.test_task_dub import FakeCloner, FakeEngine

_OFF = {"dubbing": {"watermark": False}}


def _voice(seconds, rate=48_000):
    """Something like speech: a low tone with its overtones that comes and goes."""
    time = np.arange(round(seconds * rate)) / rate
    tones = sum(np.sin(2 * np.pi * 140 * n * time) / n for n in range(1, 60))
    return (0.15 * tones * np.abs(np.sin(2 * np.pi * 2 * time))).astype(np.float32)


def _strength(sound, low, high, rate=48_000):
    """How much of a sound lies between two frequencies."""
    spectrum = np.abs(np.fft.rfft(sound))
    frequencies = np.fft.rfftfreq(len(sound), 1 / rate)
    return float(np.sqrt(np.sum(spectrum[(frequencies >= low) & (frequencies < high)] ** 2)))


class TestMark:
    def test_it_is_quieter_than_the_voice_and_below_2_khz(self):
        voice = _voice(3)
        marked = mark(voice, 48_000)
        added = marked - voice
        assert marked.shape == voice.shape and marked.dtype == np.float32
        assert 0.02 < _strength(added, 0, 24_000) / _strength(voice, 0, 24_000) < 0.4
        assert _strength(added, 2_200, 24_000) < 0.02 * _strength(added, 0, 2_200)

    def test_the_same_speech_gets_the_same_mark(self):
        voice = _voice(1)
        assert np.array_equal(mark(voice, 48_000), mark(voice, 48_000))

    def test_silence_and_very_short_sounds_go_through(self):
        assert not np.any(mark(np.zeros(48_000, dtype=np.float32), 48_000))
        for length in (0, 1, 50, 1_500):
            marked = mark(_voice(1)[:length], 48_000)
            assert marked.shape == (length,) and np.all(np.isfinite(marked))


def _written(path):
    with wave.open(str(path)) as track:
        return np.frombuffer(track.readframes(track.getnframes()), dtype=np.int16)


class TestOnTheTrack:
    def test_the_saved_lines_stay_without_it(self, tmp_path):
        """So turning it on or off speaks no line again."""
        engine, takes = Cast({0: Role(FakeCloner(), 0, "a")}), TakeStore(str(tmp_path / "takes"))

        def half(clip, _speaker):
            return clip * 0.5

        def speak(name, finish):
            speak_text([["Hello there."]], engine, "en", str(tmp_path / name), takes=takes, finish=finish)
            return np.abs(_written(tmp_path / name)).max()

        plain, finished = speak("a.wav", None), speak("b.wav", half)
        assert finished == pytest.approx(plain / 2, abs=2) and speak("c.wav", None) == plain
        assert len(engine.roles[0].engine.calls) == 1

    def test_each_line_is_finished_for_its_speaker_and_stays_undistorted(self, tmp_path):
        cues = [{"id": n, "start": 2.0 * n, "end": 2.0 * n + 1.5, "text": "Hello.", "words": []} for n in range(2)]
        seen = []

        def louder(clip, speaker):
            seen.append(speaker)
            return clip * 50

        synthesize_track(cues, [0, 1], FakeEngine(), 1.35, str(tmp_path / "t.wav"), finish=louder)
        assert seen == [0, 1] and 32_000 < np.abs(_written(tmp_path / "t.wav")).max() < 32_767

    def test_only_a_cloned_voice_is_marked(self):
        cast = Cast({0: Role(FakeCloner(), 0, "a"), 1: Role(FakeEngine(), 0, "b")})
        assert cast.clones(0) and not cast.clones(1)


class TestSwitch:
    def test_it_is_on_until_it_is_turned_off(self):
        assert jobs.watermarked({}) and not jobs.watermarked(_OFF)

    @pytest.mark.parametrize("settings, on", [({}, True), (_OFF, False)])
    def test_every_kind_of_job_follows_it(self, tmp_path, settings, on):
        video = {"path": str(tmp_path / "talk.mp4"), "kind": "media"}
        options = {**jobs.dub_options(settings), "language": "es", "spoken_language": "en"}
        dub = jobs.dub_job(video, options, settings)["steps"][-1]
        # A step that was saved while the switch stood the other way.
        step = {**jobs.new_step("dub", settings, "source"), "watermark": not on}
        workflow = jobs.workflow_job(video, {**options, **jobs.generate_options(settings)}, [step], settings)["steps"][-1]
        speech = jobs.speak_job("Hello.", "stock", "en", settings, "a.wav")
        assert [made["watermark"] for made in (dub, workflow, speech, jobs.studio_options(settings))] == [on] * 4

    def test_a_project_from_before_the_switch_is_marked_and_can_follow_it(self, tmp_path):
        options = jobs.studio_options({})
        del options["watermark"]
        (tmp_path / "talk.mp4").write_bytes(b"x")
        project = ProjectStore(str(tmp_path / "projects")).create(str(tmp_path / "talk.mp4"), "dub", options)
        assert "watermark" not in jobs.settings_changes(project, {})
        assert jobs.settings_changes(project, _OFF)["watermark"] is False
