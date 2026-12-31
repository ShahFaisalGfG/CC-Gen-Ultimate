# test_speak_ctrl.py - Voices > Speak: the text, who speaks it, the sentences, and saving

import json

import numpy as np
import pytest
import soundfile as sf
from PySide6.QtCore import QThreadPool, QUrl

from ccgen.controllers.speak_ctrl import SpeakController
from ccgen.controllers.voices_ctrl import VoicesController
from ccgen.core.voice_library import VoiceLibrary
from tests.fake_api import FakeApi, ensure_app

_SETTINGS = {"dubbing": {"mode": "auto", "quality": "auto", "device": "auto"}, "performance": {"profile": "balanced"}}
_ENGLISH = "The kiln is warm this morning. We are going to make a bowl for the table."
_URDU = "آج موسم بہت خوشگوار ہے۔ ہم نے باغ میں چائے پی اور دیر تک باتیں کیں۔"


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(str(tmp_path / "voices"))


@pytest.fixture
def make(library, tmp_path):
    """Starts the page as the app does; a second call is a restart."""
    ensure_app()

    def start():
        voices = VoicesController("http://127.0.0.1:1", library)
        control = SpeakController("http://127.0.0.1:1", voices, str(tmp_path / "speaking"))
        control._runner_api = FakeApi()  # type: ignore[assignment]
        control.said = []  # type: ignore[attr-defined]
        control.notice.connect(control.said.append)  # type: ignore[attr-defined]
        return control

    return start


def _keep(library, name="Amina", language="ur"):
    sound = (0.3 * np.sin(np.arange(24000 * 4) / 20)).astype(np.float32)
    return library.save(name, sound, 24000, [{"word": "Hello", "start": 0.2, "end": 3.8}], language, "file", True)


def _sentence(folder, number, text, unclear=False):
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{number}.flac"
    file.write_bytes(b"x")
    return {"text": text, "start": 2.0 * number, "seconds": 1.5, "file": str(file), "unclear": unclear}


def _finish(control, tmp_path, *texts, **more):
    """The job ends with these sentences spoken."""
    api = control._runner_api
    rows = [_sentence(tmp_path / "speaking" / "takes", number, text) for number, text in enumerate(texts)]
    sf.write(tmp_path / "speaking" / "speech.wav", np.zeros(48000, dtype=np.int16), 48000)
    api.send(f"job{len(api.jobs())}", {"event": "finished", "success": True, "error": "", "report": {"sentences": rows, "use_note": "Not for sale."}, **more})
    return rows


def test_the_language_follows_the_text_until_one_is_chosen(make, library):
    control = make()
    assert control.language == "en" and control.voice.startswith("kokoro:")
    control.setText(_URDU)
    assert control.language == "ur" and control.voice.startswith("piper:ur_PK")
    control.setLanguage("es")
    control.setText(_ENGLISH)
    assert control.language == "es" and control.voice.startswith("kokoro:e")


def test_the_users_own_voice_is_offered_first_and_kept_in_every_language(make, library):
    voice = _keep(library)
    control = make()
    control.setText(_URDU)
    assert control.voice == voice.key and control.voiceOptions[0] == {"label": "Amina (saved)", "code": voice.key}
    control.setLanguage("en")
    assert control.voice == voice.key


def test_a_language_without_stock_voices_has_no_voice(make):
    control = make()
    control.setLanguage("ja")
    assert control.voice == "" and control.voiceOptions == [] and control.needs(_SETTINGS) == {}
    control.setText("今日はいい天気です。")
    control.speak(_SETTINGS)
    assert control._runner_api.jobs() == []


def test_a_voice_is_taken_over_with_its_language(make, library):
    voice = _keep(library)
    control = make()
    control.speakWith(voice.key)
    assert (control.voice, control.language) == (voice.key, "ur")
    control.setText(_ENGLISH)  # recognised as English, which a clone speaks as well
    control.speakWith(voice.key)
    assert (control.voice, control.language) == (voice.key, "en")
    control.speakWith("piper:es_ES-davefx-medium")
    assert (control.voice, control.language) == ("piper:es_ES-davefx-medium", "es")


def test_latin_letters_are_pointed_out(make):
    control = make()
    control.setLanguage("ur")
    control.setText("Aaj mausam bohat acha hai.")
    assert "Latin letters" in control.problem
    control.setText(_URDU)
    assert control.problem == ""


def test_what_stands_before_a_cloned_voice(make, library):
    voice = _keep(library)
    control = make()
    control.setVoice(voice.key)
    assert control.needs(_SETTINGS)["licence"] == "omnivoice"
    accepted = {**_SETTINGS, "dubbing": {**_SETTINGS["dubbing"], "omnivoice_terms_accepted": True}}
    assert control.needs(accepted)["licence"] == ""
    control.setVoice("kokoro:af_heart")
    assert control.needs(_SETTINGS)["licence"] == ""


def test_sentences_come_in_and_one_is_said_again(make, tmp_path):
    control = make()
    control.setText(_ENGLISH)
    control.speak(_SETTINGS)
    job = control._runner_api.jobs()[0]
    assert (job["task"], job["text"], job["voice"], job["mode"], job["tries"]) == (
        "speak", _ENGLISH, "kokoro:af_heart", "kokoro", [0, 0])
    texts = [s["text"] for s in control.sentences]
    assert texts == ["The kiln is warm this morning.", "We are going to make a bowl for the table."]
    first = _sentence(tmp_path / "speaking" / "takes", 0, texts[0])
    control._runner_api.send("job1", {"event": "segment", "kind": "speech", "id": 0, "start": 0.0, "end": 1.5,
                                      "text": texts[0], "file": first["file"], "unclear": False})
    assert [bool(s["url"]) for s in control.sentences] == [True, False] and control.soundUrl == ""
    _finish(control, tmp_path, *texts, warnings=["Listen to it."])
    assert control.soundUrl.endswith("speech.wav") and control.warnings == ["Listen to it."] and not control.busy
    assert control.useNote == "Not for sale."

    control.sayAgain(1, _SETTINGS)
    assert control._runner_api.jobs()[1]["tries"] == [0, 1]
    _finish(control, tmp_path, *texts)
    control.setText(_ENGLISH.replace("bowl", "vase"))
    assert control.changed
    control.sayAgain(0, _SETTINGS)  # the list is of the text before the change
    assert len(control._runner_api.jobs()) == 2
    control.speak(_SETTINGS)
    assert control._runner_api.jobs()[2]["tries"] == [0, 0] and not control.changed


def test_a_stop_keeps_what_was_spoken_and_a_failure_is_told(make, tmp_path):
    control = make()
    control.setText(_ENGLISH)
    control.speak(_SETTINGS)
    row = _sentence(tmp_path / "speaking" / "takes", 0, "The kiln is warm this morning.")
    control._runner_api.send("job1", {"event": "segment", "id": 0, "start": 0.0, "end": 1.5, **row})
    control.stop()
    control._runner_api.send("job1", {"event": "finished", "success": False, "error": "Cancelled by user.", "cancelled": True})
    assert [bool(s["url"]) for s in control.sentences] == [True, False] and control.said == []
    control.speak(_SETTINGS)
    control._runner_api.send("job2", {"event": "finished", "success": False, "error": "It broke."})
    assert len(control.said) == 1 and not control.busy


def test_the_text_and_its_speech_are_there_after_a_restart(make, tmp_path):
    control = make()
    control.setText(_ENGLISH)
    control.speak(_SETTINGS)
    rows = _finish(control, tmp_path, "The kiln is warm this morning.", "We are going to make a bowl for the table.")
    control.shutdown()
    again = make()
    assert again.text == _ENGLISH and [s["file"] for s in again.sentences] == [r["file"] for r in rows]
    assert again.soundUrl and not again.changed
    assert again.useNote == "Not for sale."
    again.clear()
    assert again.text == "" and again.sentences == [] and not (tmp_path / "speaking").exists()
    assert make().text == ""


@pytest.mark.parametrize("content", ["{", "[]", json.dumps({"text": "a"}), json.dumps({"text": "a", "sentences": [{"bad": 1}]})])
def test_a_damaged_draft_starts_empty(make, tmp_path, content):
    (tmp_path / "speaking").mkdir()
    (tmp_path / "speaking" / "draft.json").write_text(content, encoding="utf-8")
    control = make()
    assert control.text == "" and control.voice and control.sentences == []


@pytest.mark.parametrize("name, kind", [("Kiln.mp3", "MP3"), ("Kiln.wav", "WAV"), ("Kiln", "WAV")])
def test_the_speech_is_saved(make, tmp_path, name, kind):
    control = make()
    control.setText(_ENGLISH)
    control.exportTo(QUrl.fromLocalFile(str(tmp_path / name)).toString())  # nothing to save yet
    control.speak(_SETTINGS)
    _finish(control, tmp_path, "The kiln is warm this morning.", "We are going to make a bowl for the table.")
    assert control.fileName == "The kiln is warm this morning"
    saved = []
    control.exported.connect(saved.append)
    control.exportTo(QUrl.fromLocalFile(str(tmp_path / name)).toString())
    assert control.exporting
    QThreadPool.globalInstance().waitForDone()
    ensure_app().processEvents()
    assert len(saved) == 1 and sf.info(saved[0]).format == kind and not control.exporting


def test_a_place_that_cant_be_written_is_told(make, tmp_path):
    control = make()
    control.setText(_ENGLISH)
    control.speak(_SETTINGS)
    _finish(control, tmp_path, "The kiln is warm this morning.")
    (tmp_path / "taken").write_bytes(b"")
    control.exportTo(QUrl.fromLocalFile(str(tmp_path / "taken" / "Kiln.wav")).toString())
    QThreadPool.globalInstance().waitForDone()
    ensure_app().processEvents()
    assert len(control.said) == 1 and not control.exporting
