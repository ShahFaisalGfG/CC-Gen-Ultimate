# test_task_dub.py - unit tests for track assembly and the dub task

import threading
import time
import wave
from unittest.mock import MagicMock, patch

import av
import numpy as np
import pytest
import soundfile as sf

from ccgen.core.dubbing import TRACK_RATE, speak_text, synthesize_track
from ccgen.core.takes import TakeStore
from ccgen.core.tasks.base import RunContext, Track
from ccgen.core.tasks.configs import DubConfig
from ccgen.core.tasks.dub import DubTask
from ccgen.core.tasks.dubber import Dubber, DubSettings, Source
from ccgen.core.voice_library import VoiceLibrary
from ccgen.engines.speech.base import CloningEngine, SpeechEngine, finish_sentence, split_for_speech
from ccgen.engines.speech.cast import Cast, Role
from ccgen.engines.speech.kokoro_engine import KokoroEngine
from ccgen.utils.callbacks import JobCancelled

_ENGINE_RATE = 24000


class FakeEngine(SpeechEngine):
    """Speaks each character as 0.1 s of tone, divided by the requested speed."""

    def __init__(self, voice=None, device="auto"):
        super().__init__(voice, device)
        self.device_label = "CPU"
        self.calls: list[tuple[str, float, int]] = []

    def load(self, status_cb=None, progress_cb=None):
        pass

    def synthesize(self, text, speed=1.0, speaker=0):
        self.calls.append((text, speed, speaker))
        return np.full(int(len(text) * 0.1 * _ENGINE_RATE / speed), 0.5, dtype=np.float32), _ENGINE_RATE


class SideBySide(FakeEngine):
    """Speaks two lines at once, and remembers how many were being spoken at the same time."""

    def __init__(self, fail_on=""):
        super().__init__()
        self.fail_on = fail_on
        self.busy = self.most = 0
        self._lock = threading.Lock()

    def lines_at_once(self, speaker=0):
        return 2

    def fingerprint(self, speaker=0):
        return "side by side"

    def synthesize(self, text, speed=1.0, speaker=0):
        with self._lock:
            self.busy += 1
            self.most = max(self.most, self.busy)
        time.sleep(0.02)
        try:
            if self.fail_on and self.fail_on in text:
                raise RuntimeError("no voice")
            return super().synthesize(text, speed, speaker)
        finally:
            with self._lock:
                self.busy -= 1


class FakeCloner(FakeEngine, CloningEngine):
    """Fake cloning engine recording the reference clips it was given."""

    def __init__(self, voice=None, device="auto"):
        super().__init__(voice, device)
        self.references = None

    def _register(self, references):
        self.references = references


class FakeSeparator:
    """Writes a quiet background without a model."""

    runs = 0

    def load(self, status_cb=None, progress_num_cb=None):
        pass

    def write_background(self, media_path, path, progress=None, cancelled=None, speech=None):
        FakeSeparator.runs += 1
        sf.write(path, np.full((48000 * 3, 2), 0.1, dtype=np.float32), 48000)


def _cue(i, start, end, text):
    """A cue with the given timing and text."""
    return {"id": i, "start": start, "end": end, "text": text, "words": [], "language": "es"}


def _read_track(path):
    """Return the samples of a written 16-bit mono WAV."""
    with wave.open(str(path), "rb") as wav:
        assert (wav.getnchannels(), wav.getframerate()) == (1, TRACK_RATE)
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")


def _write_media(path, seconds=3, video=True, start=0):
    """Write a small media file with a stereo tone, optionally video, starting at `start` seconds."""
    with av.open(str(path), "w") as container:
        # Every stream must exist before the first packet is muxed.
        video_stream = container.add_stream("mpeg4", rate=10) if video else None
        audio = container.add_stream("aac", rate=44100, layout="stereo")
        if video_stream is not None:
            video_stream.width = video_stream.height = 32
            video_stream.pix_fmt = "yuv420p"
            for index in range(seconds * 10):
                frame = av.VideoFrame.from_ndarray(np.zeros((32, 32, 3), dtype=np.uint8), format="rgb24")
                frame.pts = start * 10 + index
                for packet in video_stream.encode(frame):
                    container.mux(packet)
        tone = (0.2 * np.sin(np.arange(44100 * seconds) * 0.03)).astype(np.float32)
        for offset in range(0, tone.size, 1024):
            frame = av.AudioFrame.from_ndarray(np.stack([tone[offset:offset + 1024]] * 2), format="fltp", layout="stereo")
            frame.sample_rate, frame.pts = 44100, start * 44100 + offset
            for packet in audio.encode(frame):
                container.mux(packet)
        for stream in container.streams:
            for packet in stream.encode():
                container.mux(packet)


class TestLineLengths:
    """A voice that knows how long a line will take speaks it at the right speed the first time."""

    class Planner(FakeEngine):
        def __init__(self, guess):
            super().__init__()
            self.guess = guess

        def natural_seconds(self, text, speaker=0):
            return self.guess

    def _speeds(self, engine, tmp_path, end=None):
        cues = [_cue(0, 0.0, 1.0, "a" * 11 + "."), _cue(1, 1.0, 2.0, "b.")]
        cues = cues[:1] if end else cues
        synthesize_track(cues, [0] * len(cues), engine, 1.35, str(tmp_path / "t.wav"), end=end)
        return [round(speed, 2) for text, speed, _ in engine.calls if text[0] == "a"]

    def test_right_the_first_time(self, tmp_path):
        assert self._speeds(self.Planner(1.2), tmp_path) == [1.2]

    def test_a_small_miss_is_let_go_and_a_large_one_is_not(self, tmp_path):
        assert self._speeds(self.Planner(1.16), tmp_path) == [1.16]
        assert self._speeds(self.Planner(1.1), tmp_path) == [1.1, 1.2]

    def test_nothing_is_let_go_at_the_end_of_the_media(self, tmp_path):
        assert self._speeds(self.Planner(1.16), tmp_path, end=1.0) == [1.16, 1.2]

    def test_kokoro_learns_from_the_lines_it_spoke(self):
        engine = KokoroEngine(MagicMock(key="kokoro:a", voice_id="a", locale="es"), "cpu")
        engine._kokoro = MagicMock()
        engine._kokoro.tokenizer.phonemize.side_effect = lambda text, locale: text
        engine._kokoro.create.side_effect = lambda sounds, speed, **_: (
            np.zeros(round((0.5 + 0.1 * len(sounds)) / speed * 24000)), 24000)
        for length in range(10, 17):
            engine.synthesize("a" * length)
        engine.synthesize("a" * 30, 1.3)  # says nothing about the normal speed
        assert engine.natural_seconds("a" * 20) is None
        engine.synthesize("a" * 17)
        assert engine.natural_seconds("a" * 20) == pytest.approx(2.5, abs=0.01)


class TestSpeakingAhead:
    """Lines spoken at the same time give the same track as lines spoken in turn."""

    # Short lines, one that is sped up, one that runs into the next one's time, and one cut by the end.
    CUES = [_cue(0, 0.0, 1.0, "abc."), _cue(1, 1.0, 2.0, "a" * 11 + "."), _cue(2, 2.0, 3.0, "b" * 16 + "."),
            _cue(3, 3.0, 4.0, "c" * 10 + "."), _cue(4, 4.0, 5.0, "abcd."), _cue(5, 5.0, 6.0, "d" * 25 + ".")]

    def _track(self, engine, path, **more):
        report = synthesize_track(self.CUES, [0] * 6, engine, 1.35, str(path), end=6.0, **more)
        return _read_track(path), report

    def test_same_track_and_notes_as_in_turn(self, tmp_path):
        engine = SideBySide()
        track, report = self._track(engine, tmp_path / "ahead.wav")
        plain, in_turn = self._track(FakeEngine(), tmp_path / "turn.wav")
        assert engine.most == 2
        assert np.array_equal(track, plain) and report == in_turn
        assert report.sped_up and report.trimmed == [6]

    def test_saved_lines_are_not_spoken_again(self, tmp_path):
        takes = TakeStore(str(tmp_path / "takes"))
        first, _ = self._track(SideBySide(), tmp_path / "a.wav", takes=takes)
        engine = SideBySide()
        again, report = self._track(engine, tmp_path / "b.wav", takes=takes)
        assert engine.calls == [] and report.reused == 6
        assert np.abs(first.astype(int) - again).max() <= 1

    def test_a_failure_ends_the_dub(self, tmp_path):
        engine = SideBySide(fail_on="c")
        with pytest.raises(RuntimeError, match="no voice"):
            self._track(engine, tmp_path / "t.wav")
        assert engine.busy == 0

    def test_cancel_stops_the_waiting_lines(self, tmp_path):
        engine, asked = SideBySide(), iter([False, True])
        with pytest.raises(JobCancelled):
            self._track(engine, tmp_path / "t.wav", cancelled=lambda: next(asked))
        assert engine.busy == 0 and len({text for text, _, _ in engine.calls}) < 6

    def test_lines_that_are_heard_back_are_spoken_in_turn(self, tmp_path):
        engine = SideBySide()
        engine.needs_check = lambda speaker=0: True
        checker = MagicMock()
        checker.score.return_value = 0.0
        self._track(engine, tmp_path / "t.wav", checker=checker)
        assert engine.most == 1

    def test_a_plain_text_too(self, tmp_path):
        engine, texts = SideBySide(), [["One.", "Two two."], ["Three three three."]]
        ahead = speak_text(texts, engine, "en", str(tmp_path / "a.wav"))
        assert engine.most == 2
        assert ahead == speak_text(texts, FakeEngine(), "en", str(tmp_path / "b.wav"))
        assert np.array_equal(_read_track(tmp_path / "a.wav"), _read_track(tmp_path / "b.wav"))

    def test_a_cast_speaks_at_once_only_when_every_voice_can(self):
        both = Cast({0: Role(SideBySide(), 0, "a"), 1: Role(SideBySide(), 0, "b")})
        mixed = Cast({0: Role(SideBySide(), 0, "a"), 1: Role(FakeCloner(), 1, "b")})
        assert both.lines_at_once(0) == 2 and mixed.lines_at_once(0) == 1


class TestSynthesizeTrack:
    def test_places_speech_at_cue_start(self, tmp_path):
        engine = FakeEngine()
        report = synthesize_track([_cue(0, 1.0, 2.0, "abc")], [0], engine, 1.35, str(tmp_path / "t.wav"))
        samples = _read_track(str(tmp_path / "t.wav"))
        assert samples[: TRACK_RATE - 1].max() == 0
        assert samples[TRACK_RATE] > 0
        assert samples.size == TRACK_RATE + int(0.3 * TRACK_RATE)
        assert report.spoken == 1 and not report.warnings()

    def test_speeds_up_speech_that_overruns_its_slot(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "a" * 11 + "."), _cue(1, 1.0, 2.0, "b.")]
        report = synthesize_track(cues, [0, 0], engine, 1.35, str(tmp_path / "t.wav"))
        assert engine.calls[1] == ("a" * 11 + ".", 1.2, 0)
        assert report.sped_up == 1 and report.trimmed == []

    def test_speed_up_uses_the_engines_cheaper_retime(self, tmp_path):
        class Retimer(FakeEngine):
            def retime(self, text, speed, speaker=0):
                self.calls.append(("retime", speed, speaker))
                return super().synthesize(text, speed, speaker)

        engine = Retimer()
        cues = [_cue(0, 0.0, 1.0, "a" * 11 + "."), _cue(1, 1.0, 2.0, "b.")]
        synthesize_track(cues, [0, 0], engine, 1.35, str(tmp_path / "t.wav"))
        assert engine.calls[1] == ("retime", 1.2, 0)

    def test_trims_and_warns_when_speed_up_is_not_enough(self, tmp_path):
        cues = [_cue(0, 0.0, 1.0, "a" * 29 + "."), _cue(1, 1.0, 2.0, "b.")]
        report = synthesize_track(cues, [0, 0], FakeEngine(), 1.35, str(tmp_path / "t.wav"))
        assert report.trimmed == [1]
        assert "1 line(s) were too long" in report.warnings()[0]
        # Faded to silence a second past the slot end, where the next line then starts.
        assert _read_track(str(tmp_path / "t.wav"))[2 * TRACK_RATE - 1] == 0

    def test_overrun_within_a_second_delays_the_next_line(self, tmp_path):
        cues = [_cue(0, 0.0, 0.5, "abc."), _cue(1, 0.2, 2.0, "d.")]
        report = synthesize_track(cues, [0, 0], FakeEngine(), 1.0, str(tmp_path / "t.wav"))
        assert report.trimmed == []
        assert _read_track(str(tmp_path / "t.wav")).size == int(0.4 * TRACK_RATE) + int(0.2 * TRACK_RATE)

    def test_the_last_line_is_sped_up_to_end_with_the_media(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "a" * 9 + ".")]
        report = synthesize_track(cues, [0], engine, 1.35, str(tmp_path / "t.wav"), end=0.8)
        assert engine.calls[-1][1] == pytest.approx(1.25)
        assert report.trimmed == []
        assert _read_track(str(tmp_path / "t.wav")).size <= int(0.8 * TRACK_RATE)

    def test_speech_past_the_media_end_is_cut_and_reported(self, tmp_path):
        cues = [_cue(0, 0.0, 1.0, "a" * 19 + ".")]
        report = synthesize_track(cues, [0], FakeEngine(), 1.35, str(tmp_path / "t.wav"), end=1.0)
        assert report.trimmed == [1]
        assert _read_track(str(tmp_path / "t.wav")).size == TRACK_RATE

    def test_a_line_starting_after_the_media_ends_is_reported_not_spoken(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "a."), _cue(1, 3.0, 4.0, "b.")]
        report = synthesize_track(cues, [0, 0], engine, 1.35, str(tmp_path / "t.wav"), end=2.0)
        assert [c[0] for c in engine.calls] == ["a."]
        assert report.trimmed == [2] and report.spoken == 1

    def test_a_sentence_over_several_cues_is_spoken_once_in_their_time(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "one two"), _cue(1, 1.0, 2.0, "three."), _cue(2, 2.0, 3.0, "four.")]
        report = synthesize_track(cues, [0, 0, 0], engine, 1.35, str(tmp_path / "t.wav"))
        assert [c[0] for c in engine.calls] == ["one two three.", "four."]
        assert engine.calls[0][1] == 1.0  # 1.4 s fits the two cues' 2 s, so no speed-up
        assert report.spoken == 2

    def test_a_sentence_is_split_where_the_speaker_changes(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "hello"), _cue(1, 1.0, 2.0, "there.")]
        synthesize_track(cues, [0, 1], engine, 1.35, str(tmp_path / "t.wav"))
        assert [(c[0], c[2]) for c in engine.calls] == [("hello", 0), ("there.", 1)]

    def test_chinese_cues_are_joined_without_spaces(self, tmp_path):
        engine = FakeEngine()
        cues = [_cue(0, 0.0, 1.0, "你好"), _cue(1, 1.0, 2.0, "世界。")]
        synthesize_track(cues, [0, 0], engine, 1.35, str(tmp_path / "t.wav"), language="zh")
        assert engine.calls[0][0] == "你好世界。"

    def test_passes_each_cues_speaker(self, tmp_path):
        engine = FakeEngine()
        synthesize_track([_cue(0, 0, 1, "a"), _cue(1, 1, 2, "b")], [0, 1], engine, 1.35, str(tmp_path / "t.wav"))
        assert [c[2] for c in engine.calls] == [0, 1]

    def test_cancel_stops_between_cues(self, tmp_path):
        from ccgen.utils.callbacks import JobCancelled

        with pytest.raises(JobCancelled):
            synthesize_track([_cue(0, 0, 1, "a")], [0], FakeEngine(), 1.35, str(tmp_path / "t.wav"), cancelled=lambda: True)


class TestSavedLines:
    """Lines kept on disk (TakeStore) are only spoken again when something about them changed."""

    CUES = [_cue(0, 0.0, 1.0, "one."), _cue(1, 1.0, 2.0, "two."), _cue(2, 2.0, 3.0, "three.")]

    def _speak(self, tmp_path, cues=None, tries=None, **kwargs):
        engine = FakeEngine(voice=MagicMock(key="kokoro:a"))
        cues = cues or self.CUES
        report = synthesize_track(cues, [0] * len(cues), engine, 1.35, str(tmp_path / "t.wav"),
                                  takes=TakeStore(str(tmp_path / "lines")), tries=tries, **kwargs)
        return [c[0] for c in engine.calls], report

    def test_a_second_run_speaks_nothing_and_sounds_the_same(self, tmp_path):
        spoken, _ = self._speak(tmp_path)
        first = _read_track(tmp_path / "t.wav")
        again, report = self._speak(tmp_path)
        assert (spoken, again) == (["one.", "two.", "three."], [])
        assert report.reused == report.spoken == 3
        assert np.abs(first.astype(int) - _read_track(tmp_path / "t.wav")).max() <= 1

    def test_only_the_edited_line_is_spoken_again(self, tmp_path):
        self._speak(tmp_path)
        cues = [self.CUES[0], {**self.CUES[1], "text": "new."}, self.CUES[2]]
        assert self._speak(tmp_path, cues)[0] == ["new."]

    def test_progress_counts_mostly_the_lines_that_are_spoken(self, tmp_path):
        seen, parts = [], []
        note = {"progress": lambda done, total: seen.append(done / total), "planned": lambda *plan: parts.append(plan)}
        self._speak(tmp_path, **note)
        assert parts == [(3, 3, 1.0)] and seen == pytest.approx([1 / 3, 2 / 3, 1.0])
        seen.clear()
        self._speak(tmp_path, [self.CUES[0], {**self.CUES[1], "text": "new."}, self.CUES[2]], **note)
        assert parts[1][:2] == (1, 3) and 0.33 < parts[1][2] < 0.35
        assert seen[0] < 0.05 and seen[1] > 0.95 and seen[2] == 1.0

    def test_another_try_speaks_that_line_again(self, tmp_path):
        self._speak(tmp_path)
        assert self._speak(tmp_path, tries=[0, 0, 1])[0] == ["three."]

    def test_a_stopped_dub_continues_where_it_was(self, tmp_path):
        from ccgen.utils.callbacks import JobCancelled

        with pytest.raises(JobCancelled):
            stops = iter([False, False, True])
            self._speak(tmp_path, cancelled=lambda: next(stops, True))
        assert self._speak(tmp_path)[0] == ["three."]


class TestDubConfig:
    def test_media_needs_a_subtitle(self, tmp_path):
        with pytest.raises(ValueError, match="Choose the subtitle file"):
            DubConfig(input_path=str(tmp_path / "a.mp4"))

    def test_subtitle_alone_cannot_add_a_track(self, tmp_path):
        with pytest.raises(ValueError, match="audio only"):
            DubConfig(input_path=str(tmp_path / "a_es.srt"))

    def test_unknown_quality_is_rejected(self, tmp_path):
        with pytest.raises(ValueError, match="voice cloning quality"):
            DubConfig(input_path=str(tmp_path / "a.mp4"), subtitle_path=str(tmp_path / "a.srt"), quality="slow")

    def test_speed_up_range(self, tmp_path):
        with pytest.raises(ValueError, match="speed-up"):
            DubConfig(input_path=str(tmp_path / "a.mp4"), subtitle_path=str(tmp_path / "a.srt"), max_speedup=5)


class TestDubTask:
    @pytest.fixture
    def files(self, tmp_path):
        _write_media(tmp_path / "movie.mp4")
        (tmp_path / "movie_es.srt").write_text(
            "1\n00:00:00,000 --> 00:00:01,000\nhola\n\n2\n00:00:01,500 --> 00:00:02,500\nadios\n",
            encoding="utf-8",
        )
        return tmp_path

    def _run(self, config, engine, voice_print=lambda clip, rate: np.array([1.0, 0.0])):
        heard = MagicMock()
        heard.transcribe.side_effect = lambda audio, language=None, vad_filter=False: [{"text": "hola adios"}]
        with (
            patch("ccgen.core.tasks.dubber.create_engine", return_value=engine),
            patch("ccgen.core.tasks.dubber.load_transcriber", return_value=heard),
            patch("ccgen.core.tasks.dubber.separation.create_separator", return_value=FakeSeparator()),
            patch("ccgen.engines.speech.voice_print.voice_print", voice_print),
        ):
            task = DubTask(config)
            task.prepare()
            return task.run()

    def test_replaces_the_voice_and_keeps_the_format(self, files):
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"), mode="kokoro")
        result = self._run(cfg, FakeEngine())
        assert result.success, result.error
        assert result.output_files == [str(files / "movie_dub_es.mp4")]
        assert result.detected_language == "es"
        with av.open(result.output_files[0]) as out:
            assert [s.type for s in out.streams] == ["video", "audio"]

    @pytest.mark.parametrize("background, separated", [("keep", True), ("quieter", True), ("remove", False)])
    def test_the_background_is_only_separated_when_it_is_wanted(self, files, background, separated):
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"), mode="kokoro",
                        background=background)
        FakeSeparator.runs = 0
        assert self._run(cfg, FakeEngine()).success
        assert FakeSeparator.runs == int(separated)
        assert DubTask(cfg).stages.count("separate") == int(separated)

    def test_nothing_is_left_beside_the_result(self, files):
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"), mode="kokoro")
        self._run(cfg, FakeEngine())
        assert sorted(p.name for p in files.iterdir()) == ["movie.mp4", "movie_dub_es.mp4", "movie_es.srt"]

    def test_stock_voices_still_dub_when_speakers_cannot_be_told_apart(self, files):
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"), mode="kokoro")
        with patch("ccgen.core.tasks.dubber.assign_speakers", side_effect=OSError("offline")):
            result = self._run(cfg, FakeEngine())
        assert result.success and "one voice speaks every line" in result.warnings[0]

    def test_cloning_registers_the_original_voices(self, files):
        cloner = FakeCloner()
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"))
        result = self._run(cfg, cloner)
        assert result.success, result.error
        assert sorted(cloner.references) == [0]

    @pytest.mark.parametrize("second, speakers", [([0.2, 0.98], [0, 1]), ([0.5, 0.87], [0])])
    def test_two_people_are_cloned_apart(self, files, monkeypatch, second, speakers):
        """One person's lines score 0.34 or more against each other, two people's rarely above 0.3."""
        cloner = FakeCloner()
        heard = iter([np.array([1.0, 0.0]), np.array(second)])
        monkeypatch.setattr("ccgen.core.speakers.MIN_SPEAKER_SECONDS", 0.5)
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_es.srt"))
        result = self._run(cfg, cloner, lambda clip, rate: next(heard))
        assert result.success, result.error
        assert sorted(cloner.references) == speakers

    def test_wav_output_for_subtitle_only_input(self, files):
        cfg = DubConfig(input_path=str(files / "movie_es.srt"), output="wav", mode="piper")
        result = self._run(cfg, FakeEngine())
        assert result.output_files == [str(files / "movie_dub_es.wav")]

    def test_subtitle_only_input_cannot_clone_and_says_so(self, files):
        cfg = DubConfig(input_path=str(files / "movie_es.srt"), output="wav", mode="omnivoice")
        result = self._run(cfg, FakeEngine())
        assert "has no original voice to clone, so Kokoro was used instead." in result.warnings[0]

    def test_a_foreign_voice_gives_way_to_free_stock_voices_in_urdu(self, files):
        (files / "movie_es.srt").rename(files / "movie_ur.srt")
        engine = FakeEngine()
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie_ur.srt"), mode="zonos")
        result = self._run(cfg, engine)
        assert result.success and engine.calls
        assert result.warnings == [
            "ZONOS3-Mini can't copy a voice from another language into Urdu clearly, so Piper was used instead."]

    def test_automatic_voices_fall_back_without_a_note(self, files):
        # Automatic on Balanced picks OmniVoice; a subtitle alone has no voice to clone, which is expected.
        cfg = DubConfig(input_path=str(files / "movie_es.srt"), output="wav", profile="balanced")
        result = self._run(cfg, FakeEngine())
        assert not any("was used instead" in warning for warning in result.warnings)

    def test_unknown_language_fails_in_prepare(self, files):
        (files / "movie.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhola\n", encoding="utf-8")
        cfg = DubConfig(input_path=str(files / "movie.mp4"), subtitle_path=str(files / "movie.srt"))
        with pytest.raises(ValueError, match="Choose the speech language"):
            DubTask(cfg).prepare()


class TestForeignVoices:
    """Which voice speaks a language that ZONOS3-Mini speaks clearly only in a native's voice."""

    def _dubber(self, tmp_path, voice="auto", original="en", recording=None):
        library = VoiceLibrary(str(tmp_path / "voices"))
        words = [{"word": " Hello.", "start": 0.0, "end": 1.0}]
        for language in ("en", "ur"):
            saved = library.save(language, np.full(24000 * 4, 0.1, dtype=np.float32), 24000, words, language, "file", True)
            voice = saved.key if voice == f"saved {language}" else voice
        settings = DubSettings(mode="zonos", fast=False, voice=voice, speakers="auto", max_speakers=2, max_speedup=1.35,
                               output="replace", default_track=True, device="cpu")
        source = Source("movie.mp4", Track([], original), recording)
        ctx = RunContext(MagicMock(), None, None)
        with patch("ccgen.core.tasks.dubber.has_sound", return_value=True):
            return Dubber(settings, "ur", source, ctx, library).voice.engine, ctx.warnings

    @pytest.mark.parametrize("options, engine, warns", [
        ({"original": "en"}, "piper", True),
        ({"original": "en", "voice": "original"}, "piper", True),
        ({"original": "ur"}, "zonos", False),
        ({"original": "ur", "voice": "original"}, "zonos", False),
        # What the user picked to be copied is copied, with a note where it may be unclear.
        ({"voice": "saved en"}, "zonos", True),
        ({"voice": "saved ur"}, "zonos", False),
        ({"recording": "me.wav"}, "zonos", True),
    ])
    def test_choice(self, tmp_path, options, engine, warns):
        spoken_by, warnings = self._dubber(tmp_path, **options)
        assert (spoken_by, len(warnings)) == (engine, int(warns))


class _Checker:
    """Line check stand-in that fails the first `bad` takes of every line."""

    def __init__(self, bad: int) -> None:
        self.bad = bad
        self.seen: dict[str, int] = {}

    def score(self, audio, rate, text):
        self.seen[text] = self.seen.get(text, 0) + 1
        return 0.9 if self.seen[text] <= self.bad else 0.1


class TestLineCheck:
    def test_a_garbled_line_is_spoken_again(self, tmp_path):
        engine = FakeCloner()
        report = synthesize_track([_cue(0, 0.0, 2.0, "abc")], [0], engine, 1.35, str(tmp_path / "t.wav"),
                                  checker=_Checker(bad=1))
        assert len(engine.calls) == 2
        assert (report.retaken, report.unclear, report.warnings()) == ([1], [], [])

    def test_a_line_still_unclear_after_every_retake_is_reported(self, tmp_path):
        engine = FakeCloner()
        report = synthesize_track([_cue(0, 0.0, 2.0, "abc")], [0], engine, 1.35, str(tmp_path / "t.wav"),
                                  checker=_Checker(bad=5))
        assert len(engine.calls) == 3
        assert report.unclear == [1]
        assert "may be hard to understand" in report.warnings()[0]

    def test_clear_lines_are_spoken_once(self, tmp_path):
        engine = FakeCloner()
        synthesize_track([_cue(0, 0.0, 2.0, "abc")], [0], engine, 1.35, str(tmp_path / "t.wav"), checker=_Checker(bad=0))
        assert len(engine.calls) == 1

    def test_stock_voices_are_not_checked(self, tmp_path):
        engine, checker = FakeEngine(), _Checker(bad=5)
        synthesize_track([_cue(0, 0.0, 2.0, "abc")], [0], engine, 1.35, str(tmp_path / "t.wav"), checker=checker)
        assert len(engine.calls) == 1 and not checker.seen


class TestCharacterErrorRate:
    def test_case_punctuation_and_spacing_are_ignored(self):
        from ccgen.engines.speech.line_check import character_error_rate

        assert character_error_rate("hello world", "Hello, World!", "en") == 0.0
        assert character_error_rate("يہ ايک", "یہ ایک", "ur") == 0.0
        assert character_error_rate("", "abc", "en") == 1.0

    def test_run_on_speech_counts(self):
        from ccgen.engines.speech.line_check import run_on

        assert run_on("one two three four", "one two", "en") > 0.3
        assert run_on("one", "one two", "en") == 0.0


class TestLineChecker:
    def _score(self, heard, text, language):
        from ccgen.engines.speech.line_check import LineChecker

        transcriber = MagicMock()
        transcriber.transcribe.return_value = [{"text": heard}]
        return LineChecker(lambda: transcriber, language).score(np.zeros(16000, np.float32), 16000, text)

    def test_names_in_latin_letters_are_not_held_against_a_native_script_line(self):
        assert self._score("میرا نام ابھیشیک ہے", "میرا نام Abhishek ہے", "ur") == 0.0

    def test_a_garbled_line_with_a_name_still_fails(self):
        from ccgen.engines.speech.line_check import FAILED_CER

        assert self._score("یہاں تر نتا مدس", "میرا نام Abhishek ہے اور خوش آمدید", "ur") >= FAILED_CER

    def test_a_line_of_only_latin_words_cannot_fail(self):
        assert self._score("ایم ایل آپس", "ML Ops", "ur") == 0.0

    def test_garbled_and_run_on_speech_fails(self):
        from ccgen.engines.speech.line_check import FAILED_CER

        assert self._score("یہاں تر نتا", "بھی جوڑے ہیں", "ur") >= FAILED_CER
        assert self._score("hello there and then some more words", "hello there", "en") >= FAILED_CER


class TestFinishSentence:
    @pytest.mark.parametrize("text, language, spoken", [
        ("my name is", "en", "my name is."),
        ("मेरा नाम", "hi", "मेरा नाम।"),
        ("میرا نام", "ur", "میرا نام۔"),
        ("私の名前は", "ja", "私の名前は。"),
        ("Hello, world!", "en", "Hello, world!"),
        ("and then,", "en", "and then,"),
        ('He said "stop"', "en", 'He said "stop"'),
        ("  ", "en", ""),
    ])
    def test_lines_end_with_the_languages_full_stop(self, text, language, spoken):
        assert finish_sentence(text, language) == spoken


class TestSplitForSpeech:
    def test_short_text_is_one_piece(self):
        assert split_for_speech("  Hello.  ", 20) == ["Hello."]

    def test_splits_at_sentence_ends_then_spaces(self):
        text = "Hello there. This is a long sentence that keeps going on and on."
        pieces = split_for_speech(text, 30)
        assert pieces == ["Hello there.", "This is a long sentence that", "keeps going on and on."]
        assert all(len(p) <= 30 for p in pieces)

    def test_unspaced_scripts_split_at_their_punctuation(self):
        # No spaces to break at, so a sentence longer than the limit is cut at the limit.
        assert split_for_speech("短い。これは長い文章です。", 8) == ["短い。", "これは長い文章で", "す。"]

    def test_empty_text_has_no_pieces(self):
        assert split_for_speech("   ", 10) == []
