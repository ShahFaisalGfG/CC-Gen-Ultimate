# conftest.py - shared pytest fixtures

import os
import wave

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ccgen.engines import devices, model_cache
from ccgen.utils import leftovers


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """One application for every test, with windows: a test that made a plain one would leave the
    tests of windows after it without the kind they need."""
    yield QApplication.instance() or QApplication([])


@pytest.fixture(scope="session")
def _notes_folder(tmp_path_factory):
    return str(tmp_path_factory.mktemp("in-use"))


@pytest.fixture(autouse=True)
def _private_work_notes(_notes_folder, monkeypatch):
    """Keep the notes about open work files out of the app's own folder."""
    monkeypatch.setattr(leftovers, "work_notes_dir", lambda: _notes_folder)


@pytest.fixture
def user_folders(tmp_path, monkeypatch):
    """The user's own folders of either system, for settings and for data, moved into the test's folder."""
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def _fresh_model_caches():
    """Clear the shared model caches so a model mocked in one test never leaks into another."""
    model_cache.release_all()
    yield
    model_cache.release_all()
    devices._left_gpu.clear()


@pytest.fixture
def sample_segments():
    """Return a minimal list of Segment dicts for subtitle tests."""
    return [
        {
            "id": 0,
            "start": 0.0,
            "end": 3.5,
            "text": " Hello world, this is a test.",
            "words": [
                {"word": " Hello", "start": 0.0, "end": 0.5},
                {"word": " world,", "start": 0.5, "end": 1.0},
                {"word": " this", "start": 1.0, "end": 1.4},
                {"word": " is", "start": 1.4, "end": 1.6},
                {"word": " a", "start": 1.6, "end": 1.8},
                {"word": " test.", "start": 1.8, "end": 2.2},
            ],
            "language": "en",
        },
        {
            "id": 1,
            "start": 4.0,
            "end": 7.2,
            "text": " The quick brown fox jumps over the lazy dog.",
            "words": [],
            "language": "en",
        },
    ]


@pytest.fixture
def sample_translated_segments():
    """Return a minimal list of TranslatedSegment dicts for subtitle tests."""
    return [
        {
            "id": 0,
            "start": 0.0,
            "end": 3.5,
            "original": "Hello world, this is a test.",
            "translated": "Hola mundo, esto es una prueba.",
            "language": "es",
        },
        {
            "id": 1,
            "start": 4.0,
            "end": 7.2,
            "original": "The quick brown fox jumps over the lazy dog.",
            "translated": "El veloz zorro marrón salta sobre el perro perezoso.",
            "language": "es",
        },
    ]


@pytest.fixture
def tmp_wav(tmp_path):
    """Return a path to a small WAV file: five seconds of silence, 16 kHz mono."""
    wav_path = tmp_path / "test.wav"
    with wave.open(str(wav_path), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(2 * 16000 * 5))
    return str(wav_path)


@pytest.fixture(autouse=True)
def _private_workflow_store(tmp_path, monkeypatch):
    """Keep the Workflow tab's remembered and saved workflows in the test's own folder."""
    from ccgen.utils import workflow_presets

    path = str(tmp_path / "workflows.json")
    monkeypatch.setattr(workflow_presets, "store_path", lambda: path)
