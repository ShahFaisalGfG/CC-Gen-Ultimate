# test_voices_ctrl.py - the Voices page: lists, choices, playing, and saving

import numpy as np
import pytest

from ccgen.config.voices import USE_ANY, USE_PERSONAL, USE_UNCLEAR
from ccgen.controllers import voices_ctrl
from ccgen.controllers.voices_ctrl import VoicesController
from ccgen.core.voice_library import VoiceLibrary
from tests.fake_api import FakeApi, ensure_app

_RATE = 24000


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(str(tmp_path / "voices"))


@pytest.fixture
def voices(library, tmp_path, monkeypatch):
    monkeypatch.setattr(voices_ctrl, "voice_samples_dir", lambda: str(tmp_path / "samples"))
    ensure_app()
    made = VoicesController("http://127.0.0.1:1", library)
    made._runner_api = FakeApi()  # type: ignore[assignment]
    made.said, made.played = [], []  # type: ignore[attr-defined]
    made.notice.connect(made.said.append)  # type: ignore[attr-defined]
    made.playRequested.connect(lambda *args: made.played.append(args))  # type: ignore[attr-defined]
    return made


def _keep(library, name="Amina"):
    sound = (0.3 * np.sin(np.arange(_RATE * 4) / 20)).astype(np.float32)
    words = [{"word": "Hello", "start": 0.2, "end": 3.8}]
    return library.save(name, sound, _RATE, words, "ur", "file", True)


def _end(voices, success=True, **extra):
    voices._runner_api.send("job1", {"event": "finished", "success": success, "error": "", **extra})


def test_stock_voices_say_what_they_may_be_used_for(voices):
    urdu = voices.stockVoices("ur")
    assert urdu and all(row["useText"] == "Any use" and row["licenceUrl"].startswith("https://") for row in urdu)
    english = [row["use"] for row in voices.stockVoices("en")]
    assert english[0] == USE_ANY and english == sorted(english, key=[USE_ANY, USE_UNCLEAR, USE_PERSONAL].index)


def test_a_dub_offers_the_original_voice_and_a_voice_change_does_not(voices, library):
    voice = _keep(library)
    voices._reload()
    dub = [row["code"] for row in voices.choices("dub", "ur", False)]
    assert dub[:4] == ["auto", "original", "stock", voice.key]
    assert [row["code"] for row in voices.choices("voice", "ur", False)][:2] == ["stock", voice.key]
    assert voices.choices("dub", "ur", True)[0] == {"label": "Same as the project", "code": ""}


def test_a_saved_voice_plays_at_once(voices, library):
    voice = _keep(library)
    voices._reload()
    voices.play(voice.key)
    assert voices.played[0][0] == voice.key and voices._runner_api.jobs() == []


def test_a_stock_voice_speaks_first_and_is_kept(voices, tmp_path):
    voices.play("kokoro:af_heart")
    assert voices._runner_api.jobs()[0] == {"task": "voice_sample", "voice": "kokoro:af_heart"}
    assert voices.busyKey == "kokoro:af_heart" and not voices.saving
    (tmp_path / "samples").mkdir()
    (tmp_path / "samples" / "kokoro-af_heart.wav").write_bytes(b"x")
    _end(voices)
    voices.play("kokoro:af_heart")
    assert [key for key, _ in voices.played] == ["kokoro:af_heart"] * 2 and len(voices._runner_api.jobs()) == 1


def test_saving_names_the_new_voice(voices, library, tmp_path):
    made = []
    voices.saved.connect(made.append)
    recording = tmp_path / "me.wav"
    recording.write_bytes(b"x")
    voices.saveFromFile(str(recording), "Amina", True)
    job = voices._runner_api.jobs()[0]
    assert (job["task"], job["name"], job["permission"], job["source"]) == ("save_voice", "Amina", True, "file")
    assert voices.saving
    key = _keep(library).key
    _end(voices)
    assert made == [key] and [row["name"] for row in voices.savedVoices] == ["Amina"]


def test_a_project_speaker_is_saved_from_its_project(voices, library):
    voices.saveSpeaker("0123456789ab", "C:\\talk.mp4", 2, "Guest", True)
    job = voices._runner_api.jobs()[0]
    assert (job["project"], job["speaker"], job["source"], job["library"]) == ("0123456789ab", 2, "project", library.folder)


def test_one_voice_is_prepared_at_a_time(voices):
    voices.play("kokoro:af_heart")
    voices.play("kokoro:af_bella")
    assert voices.said == ["Another voice is still being prepared."] and len(voices._runner_api.jobs()) == 1


def test_a_removed_voice_is_named_as_such(voices, library):
    voice = _keep(library)
    voices._reload()
    assert voices.nameOf(voice.key) == "Amina"
    voices.remove(voice.key)
    assert voices.nameOf(voice.key) == "A voice you removed" and voices.savedVoices == []


def test_two_voices_cannot_be_renamed_alike(voices, library):
    first, _ = _keep(library), _keep(library, "Bilal")
    voices._reload()
    assert not voices.rename(first.key, "Bilal") and voices.said
    assert voices.rename(first.key, "Sana") and voices.nameOf(first.key) == "Sana"


def test_a_name_that_is_taken_is_said_while_typing(voices, library):
    first, _ = _keep(library), _keep(library, "Bilal")
    assert voices.nameProblem("Sana", "") == "" and voices.nameProblem("Amina", first.key) == ""
    assert "already have a voice" in voices.nameProblem(" bilal ", first.key) and voices.nameProblem("  ", "")


def test_a_recording_is_kept_only_while_it_can_still_be_saved(voices, tmp_path):
    failed = []
    voices.saveFailed.connect(lambda: failed.append(1))
    recording = tmp_path / "samples" / "recording.wav"
    recording.parent.mkdir()
    recording.write_bytes(b"x")
    voices.saveFromFile(str(recording), "Amina", True)
    assert voices._runner_api.jobs()[0]["source"] == "microphone"
    _end(voices, success=False, error="boom")
    assert failed == [1] and voices.recordingUrl
    voices.saveFromFile(str(recording), "Amina", True)
    voices._runner_api.send("job2", {"event": "finished", "success": False, "cancelled": True, "error": ""})
    assert failed == [1] and not recording.exists()


def test_a_recording_left_by_a_crash_is_deleted(voices, library, tmp_path):
    recording = tmp_path / "samples" / "recording.wav"
    recording.parent.mkdir()
    recording.write_bytes(b"x")
    VoicesController("http://127.0.0.1:1", library)
    assert not recording.exists()
