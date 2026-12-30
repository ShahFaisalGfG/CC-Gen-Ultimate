# test_task_voices.py - unit tests for saving a voice, playing a stock voice's sample, and where both live

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf

from ccgen.config.voices import VOICES
from ccgen.core.projects import Line, ProjectStore
from ccgen.core.tasks import voices as voice_tasks
from ccgen.core.tasks.configs import SaveVoiceConfig, VoiceSampleConfig
from ccgen.core.tasks.registry import create_task
from ccgen.core.voice_library import VoiceLibrary
from ccgen.engines.speech import speaker_vectors
from ccgen.utils import app_dirs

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
        engine.synthesize.assert_called_once_with(voice_tasks.SAMPLE_TEXT["es"])
        assert sf.info(result.output_files[0]).duration == 1.0

    def test_every_stock_voice_has_something_to_say(self):
        assert {voice.language for voice in VOICES} <= set(voice_tasks.SAMPLE_TEXT)

    def test_an_unknown_voice_is_refused(self):
        with pytest.raises(ValueError, match="Unknown voice"):
            VoiceSampleConfig(voice="piper:nobody")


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
    def test_the_installed_app_keeps_its_work_on_this_pc(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        assert app_dirs.projects_dir() == str(tmp_path / "CC-Gen-Ultimate" / "projects")

    def test_from_source_nothing_leaves_the_repository(self):
        folders = [app_dirs.projects_dir(), app_dirs.saved_voices_dir(), app_dirs.work_notes_dir(), app_dirs.voice_samples_dir()]
        assert len(set(folders)) == 4
        assert {folder.replace("\\", "/").rsplit("/", 1)[0].rsplit("/", 2)[-2:] == ["build", "local"] for folder in folders} == {True}
