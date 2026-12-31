# test_task_voices.py - unit tests for saving a voice, playing a stock voice's sample, and where both live

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf

from ccgen.config.reading_texts import SAMPLE_TEXTS
from ccgen.config.voices import VOICES
from ccgen.core.projects import Line, ProjectStore
from ccgen.core.tasks import voices as voice_tasks
from ccgen.core.tasks.configs import SaveVoiceConfig, SpeakConfig, VoiceSampleConfig
from ccgen.core.tasks.registry import create_task
from ccgen.core.recording_checks import FILE_NOTES, NOISY, TWO_VOICES
from ccgen.core.voice_library import VoiceLibrary
from ccgen.engines.speech import speaker_vectors
from ccgen.utils import app_dirs
from tests.test_task_dub import FakeEngine

_RATE = 24000


def _words(*texts, start=0.5, each=1.0):
    return [{"word": f" {text}", "start": start + i * each, "end": start + (i + 0.8) * each} for i, text in enumerate(texts)]


@pytest.fixture
def recording(tmp_path):
    """Six seconds of a steady tone."""
    path = tmp_path / "me.wav"
    sf.write(path, 0.3 * np.sin(np.arange(6 * _RATE) * 0.05), _RATE)
    return str(path)


@pytest.fixture
def heard(monkeypatch):
    """What the speech recognition hears; change `words` to hear something else."""
    engine = MagicMock()
    engine.words = _words("I", "make", "glass", "every", "day.")
    engine.transcribe.side_effect = lambda *args, **kwargs: [
        {"id": 0, "start": 0.0, "end": 6.0, "text": "", "words": engine.words, "language": "en"}] if engine.words else []
    monkeypatch.setattr(voice_tasks, "create_caption_engine", lambda **kwargs: engine)
    monkeypatch.setattr(voice_tasks, "speaker_vectors_cached", lambda: False)
    return engine


class TestSaveVoice:
    def _save(self, tmp_path, recording, **options):
        config = SaveVoiceConfig(input_path=recording, name="Ali", library=str(tmp_path / "voices"), **options)
        return create_task(config).run(), VoiceLibrary(str(tmp_path / "voices")).voices()

    def test_a_recording_becomes_a_voice(self, tmp_path, recording, heard):
        result, saved = self._save(tmp_path, recording, permission=True)
        assert result.success, result.error
        assert [(v.name, v.language, v.text, v.source) for v in saved] == [
            ("Ali", "en", "I make glass every day.", "file")]
        assert result.output_files == [VoiceLibrary(str(tmp_path / "voices")).sample_path(saved[0])]

    def test_permission_is_required(self, tmp_path, recording):
        with pytest.raises(ValueError, match="permission"):
            self._save(tmp_path, recording)

    def test_a_recording_without_speech_saves_nothing(self, tmp_path, recording, heard):
        heard.words = []
        result, saved = self._save(tmp_path, recording, permission=True)
        assert not result.success and "No clear speech" in result.error and saved == []

    def test_a_silent_recording_is_called_silent(self, tmp_path, heard):
        sf.write(tmp_path / "quiet.wav", np.zeros(5 * _RATE), _RATE)
        heard.words = []
        result, _ = self._save(tmp_path, str(tmp_path / "quiet.wav"), permission=True)
        assert "is silent" in result.error

    def test_a_long_recording_is_heard_only_until_there_is_enough_speech(self, tmp_path, heard, monkeypatch):
        """Music at the start is passed over, and the hour after the first good part isn't listened to."""
        monkeypatch.setattr(voice_tasks, "_PART_S", 20.0)
        sf.write(tmp_path / "film.wav", 0.3 * np.sin(np.arange(100 * _RATE) * 0.05), _RATE)
        speech = _words(*["word"] * 12)
        heard.transcribe.side_effect = lambda *args, **kwargs: [
            {"id": 0, "start": 0.0, "end": 14.0, "text": "", "words": speech, "language": "ur"}
        ] if heard.transcribe.call_count == 2 else []
        result, saved = self._save(tmp_path, str(tmp_path / "film.wav"), permission=True)
        assert result.success, result.error
        assert heard.transcribe.call_count == 2 and heard.load.call_count == 1
        assert saved[0].language == "ur" and saved[0].seconds == pytest.approx(12.1, abs=0.3)

    def test_the_one_who_speaks_most_is_saved_from_a_talk(self, tmp_path, heard, monkeypatch):
        """Nine seconds of one person, broken by a question from another."""
        parts = [np.full(3 * _RATE, 0.3), np.full(2 * _RATE, 0.1), np.full(6 * _RATE, 0.3)]
        sf.write(tmp_path / "talk.wav", np.concatenate(parts), _RATE)
        lines = [(0.0, 3.0, "First."), (3.0, 5.0, "Why?"), (5.0, 11.0, "Because it is glass.")]
        heard.transcribe.side_effect = lambda *args, **kwargs: [
            {"id": n, "start": start, "end": end, "text": text, "language": "en",
             "words": [{"word": f" {text}", "start": start + 0.1, "end": end - 0.1}]}
            for n, (start, end, text) in enumerate(lines)]
        monkeypatch.setattr(voice_tasks, "speaker_vectors_cached", lambda: True)
        monkeypatch.setattr(speaker_vectors, "speaker_vector",
                            lambda clip, rate: np.array([1.0, 0.0] if np.median(clip) > 0.2 else [0.6, 0.8]))
        monkeypatch.setattr("ccgen.core.speakers.MIN_SPEAKER_SECONDS", 1.0)
        result, saved = self._save(tmp_path, str(tmp_path / "talk.wav"), permission=True)
        assert result.success, result.error
        assert saved[0].text == "Because it is glass." and TWO_VOICES in result.warnings

    def test_a_noisy_file_is_saved_with_a_note(self, tmp_path, recording, heard):
        result, saved = self._save(tmp_path, recording, permission=True)  # a tone without a pause is all noise
        assert result.warnings == [FILE_NOTES[NOISY]] and len(saved) == 1

    @pytest.mark.parametrize("speaker, language, works", [(1, "es", True), (4, "", False)])
    def test_a_projects_speaker_becomes_a_voice(self, tmp_path, recording, heard, speaker, language, works):
        store = ProjectStore(str(tmp_path / "projects"))
        project = store.create(recording, "dub", {})
        project.language = "es"
        store.save(project)
        store.save_lines(project, [
            Line(id=0, start=0.0, end=1.0, text="Hola.", speaker=0),
            Line(id=1, start=1.0, end=6.0, text="Hago vidrio cada dia.", speaker=1,
                 words=_words("Hago", "vidrio", "cada", "dia.", start=1.2)),
        ])
        result, saved = self._save(tmp_path, recording, permission=True, source="project", project=project.id,
                                   speaker=speaker, store=store.folder)
        assert result.success is works
        assert [v.language for v in saved] == ([language] if works else [])
        if works:
            assert saved[0].text.startswith("Hago vidrio")
        else:
            assert "isn't in the project" in result.error


class TestVoiceSample:
    def test_a_sample_is_spoken_once_in_the_voices_language(self, tmp_path):
        voice = next(v for v in VOICES if v.language == "es")
        engine = MagicMock()
        engine.synthesize.return_value = (np.zeros(_RATE, np.float32), _RATE)
        with patch.object(voice_tasks, "create_engine", return_value=engine):
            for _ in range(2):
                result = create_task(VoiceSampleConfig(voice=voice.key, folder=str(tmp_path / "samples"))).run()
                assert result.success, result.error
        engine.synthesize.assert_called_once_with(SAMPLE_TEXTS["es"])
        assert sf.info(result.output_files[0]).duration == 1.0

    def test_every_stock_voice_has_something_to_say(self):
        assert {voice.language for voice in VOICES} <= set(SAMPLE_TEXTS)

    def test_an_unknown_voice_is_refused(self):
        with pytest.raises(ValueError, match="Unknown voice"):
            VoiceSampleConfig(voice="piper:nobody")


class TestSpeak:
    def test_a_text_is_spoken_at_its_own_pace_into_a_file(self, tmp_path):
        engine = FakeEngine()
        path = tmp_path / "out" / "line.wav"
        with patch("ccgen.core.tasks.dubber.create_engine", return_value=engine):
            task = create_task(SpeakConfig(text=" Hola a todos. ", language="es", output_path=str(path), voice="stock"))
            task.prepare()
            result = task.run()
        assert result.success, result.error
        assert engine.calls == [("Hola a todos.", 1.0, 0)] and result.report["unclear"] is False
        assert sf.info(path).duration == pytest.approx(1.3, abs=0.1)

    def _speak(self, engine, path, text, **more):
        heard = []
        with patch("ccgen.core.tasks.dubber.create_engine", return_value=engine):
            task = create_task(SpeakConfig(text=text, language="es", output_path=str(path), voice="stock", **more))
            task.prepare()
            result = task.run(segment_cb=heard.append)
        assert result.success, result.error
        return result, heard

    def test_only_a_changed_sentence_is_spoken_again(self, tmp_path):
        """The others come from the takes, and another try for one leaves the rest alone."""
        engine, path, takes = FakeEngine(), tmp_path / "speech.wav", str(tmp_path / "takes")
        text = "Hoy hacemos un vaso. Mañana hacemos una jarra.\n\nEl horno está caliente."
        result, heard = self._speak(engine, path, text, takes=takes)
        assert [call[0] for call in engine.calls] == ["Hoy hacemos un vaso.", "Mañana hacemos una jarra.", "El horno está caliente."]
        assert [(s["id"], s["text"], s["file"]) for s in heard] == [
            (n, s["text"], s["file"]) for n, s in enumerate(result.report["sentences"])]
        assert all(sf.info(s["file"]).duration == pytest.approx(s["seconds"], abs=0.01) for s in result.report["sentences"])
        first = path.read_bytes()

        engine.calls.clear()
        self._speak(engine, path, text, takes=takes)
        assert engine.calls == [] and path.read_bytes() == first
        self._speak(engine, path, text.replace("jarra", "copa"), takes=takes)
        assert [call[0] for call in engine.calls] == ["Mañana hacemos una copa."]
        engine.calls.clear()
        self._speak(engine, path, text, takes=takes, tries=[0, 0, 1])
        assert [call[0] for call in engine.calls] == ["El horno está caliente."]

    def test_pauses_are_longer_between_paragraphs(self, tmp_path):
        sentences = self._speak(FakeEngine(), tmp_path / "a.wav",
                                "Hoy hacemos un vaso. Mañana hacemos una jarra.\nEl horno está caliente.")[0].report["sentences"]
        pauses = [after["start"] - before["start"] - before["seconds"] for before, after in zip(sentences, sentences[1:])]
        assert pauses == pytest.approx([0.35, 0.8], abs=0.01)

    def test_speech_is_saved_as_an_mp3_too(self, tmp_path):
        self._speak(FakeEngine(), tmp_path / "a.mp3", "Hoy hacemos un vaso.")
        assert sf.info(tmp_path / "a.mp3").format == "MP3" and os.listdir(tmp_path) == ["a.mp3"]

    def test_unclear_sentences_are_named(self, tmp_path, monkeypatch):
        monkeypatch.setattr(voice_tasks.Dubber, "_checker", lambda self, cast: MagicMock(score=lambda clip, rate, text: float("jarra" in text)))
        engine = FakeEngine()
        engine.needs_check = lambda speaker=0: True
        result, _ = self._speak(engine, tmp_path / "a.wav", "Hoy hacemos un vaso. Mañana hacemos una jarra.")
        assert result.report["unclear"] and ": 2. Listen" in result.warnings[0]
        assert len(engine.calls) == 4  # the unclear one was tried three times

    def test_old_takes_are_dropped_once_there_are_many(self, tmp_path, monkeypatch):
        monkeypatch.setattr(voice_tasks, "_TAKES_KEPT", 1)
        takes = str(tmp_path / "takes")
        self._speak(FakeEngine(), tmp_path / "a.wav", "Hoy hacemos un vaso.", takes=takes)
        result, _ = self._speak(FakeEngine(), tmp_path / "a.wav", "Mañana hacemos una jarra.", takes=takes)
        assert [os.path.join(takes, name) for name in os.listdir(takes) if name.endswith(".flac")] == [
            result.report["sentences"][0]["file"]]

    @pytest.mark.parametrize("change, message", [
        ({"text": "..."}, "Write something"), ({"output_path": "x.ogg"}, "WAV or MP3"),
        ({"text": "  "}, "Write something"), ({"language": "xx"}, "No voice speaks"), ({"voice": "piper:nobody"}, "voice"),
    ])
    def test_what_cant_be_spoken_is_refused(self, change, message):
        with pytest.raises(ValueError, match=message):
            SpeakConfig(**{"text": "Hola.", "language": "es", "output_path": "x.wav", **change})


class TestSpeakerVectors:
    def test_a_clip_is_resampled_and_the_model_is_loaded_once(self, monkeypatch):
        torch = pytest.importorskip("torch")
        loads, sizes = [], []

        def load():
            loads.append(1)
            return (
                lambda sound, sampling_rate, return_tensors: sizes.append((sound.size, sampling_rate)) or {},
                lambda: SimpleNamespace(embeddings=torch.tensor([[1.0, 2.0]])),
            )

        monkeypatch.setattr(speaker_vectors, "_models", type(speaker_vectors._models)("Speaker vectors"))
        monkeypatch.setattr(speaker_vectors, "_load", load)
        for _ in range(2):
            assert speaker_vectors.speaker_vector(np.zeros(_RATE, np.float32), _RATE).tolist() == [1.0, 2.0]
        assert len(loads) == 1 and sizes == [(16000, 16000)] * 2


class TestFolders:
    def test_the_installed_app_keeps_its_work_on_this_pc(self, monkeypatch, user_folders):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        assert app_dirs.projects_dir() == str(user_folders / "CC-Gen-Ultimate" / "projects")

    def test_from_source_nothing_leaves_the_repository(self):
        folders = [app_dirs.projects_dir(), app_dirs.saved_voices_dir(), app_dirs.work_notes_dir(), app_dirs.voice_samples_dir()]
        assert len(set(folders)) == 4
        assert {folder.replace("\\", "/").rsplit("/", 1)[0].rsplit("/", 2)[-2:] == ["build", "local"] for folder in folders} == {True}
