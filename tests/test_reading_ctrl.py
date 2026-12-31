# test_reading_ctrl.py - the guided recording from the empty room to the clone, with a made-up microphone

import os

import numpy as np
import pytest

from ccgen.controllers import reading_ctrl
from ccgen.controllers.reading_ctrl import AGAIN, CHECKING, GOOD, ReadingController
from ccgen.controllers.voices_ctrl import VoicesController
from ccgen.core import recording_checks as checks
from ccgen.core.guided_reading import GuidedReading
from ccgen.core.voice_library import VoiceLibrary
from tests.fake_api import FakeApi, ensure_app

_RATE = 16000
_BLOCK = _RATE // 10
_SETTINGS = {"dubbing": {"mode": "auto", "omnivoice_terms_accepted": True}, "performance": {"profile": "balanced"}}


class Reader:
    """The controller with a microphone that a test speaks into."""

    def __init__(self, control, api):
        self.control, self.api, self.said = control, api, []
        control.notice.connect(self.said.append)

    def hear(self, seconds, loud):
        """Sound that lasts, in the blocks a microphone hands over."""
        for _ in range(round(seconds * 10)):
            tone = loud * np.sin(np.arange(_BLOCK) * 0.07) if loud else np.zeros(_BLOCK)
            self.control._microphone.heard.emit((tone + 0.0004).astype(np.float32))

    def read(self, seconds=3.0, loud=0.4):
        """Press Record, read, and fall silent."""
        self.control.toggleRecording()
        self.hear(0.3, 0)
        self.hear(seconds, loud)
        self.hear(2.0, 0)

    def finish(self, **event):
        """End the job that runs."""
        self.api.send(f"job{len(self.api.jobs())}", {"event": "finished", "success": True, "error": "", **event})

    def check(self, problem="", error=0.0):
        words = [{"word": " all", "start": 0.4, "end": 3.0}]
        self.finish(report={"problem": problem, "error": error, "words": words})

    @property
    def states(self):
        return [s["state"] for s in self.control.sentences]


@pytest.fixture
def reader(tmp_path, monkeypatch):
    ensure_app()
    monkeypatch.setattr(reading_ctrl, "voice_samples_dir", lambda: str(tmp_path / "samples"))
    voices = VoicesController("http://127.0.0.1:1", VoiceLibrary(str(tmp_path / "voices")))
    control = ReadingController("http://127.0.0.1:1", voices)
    api = FakeApi()
    control._runner_api = api
    microphone = control._microphone
    microphone.rate = _RATE
    monkeypatch.setattr(microphone, "start", lambda _code="": setattr(microphone, "_source", object()) or True)
    monkeypatch.setattr(microphone, "stop", lambda: setattr(microphone, "_source", None))
    yield Reader(control, api)
    control.shutdown()


@pytest.fixture
def started(reader):
    """Three sentences to read in a quiet room."""
    reader.control.begin("en", False, "", "Amina")
    reader.hear(3.0, 0)
    assert reader.control.step == "read" and reader.control.current == 0
    return reader


def test_a_loud_room_is_told_first_and_can_be_recorded_anyway(reader):
    reader.control.begin("en", True, "", "Amina")
    assert reader.control.step == "room" and len(reader.control.sentences) == 10
    reader.hear(3.0, 0.2)
    assert reader.control.step == "room" and reader.control.roomProblem == checks.LOUD_ROOM
    reader.control.startReading()
    assert reader.control.step == "read"


def test_a_sentence_ends_by_itself_and_is_checked_while_the_next_is_read(started):
    started.read()
    assert not started.control.recording and started.control.current == 1
    assert started.states == [CHECKING, "waiting", "waiting"]
    job = started.api.jobs()[0]
    assert (job["task"], job["text"], job["language"]) == ("check_reading", started.control.sentences[0]["text"], "en")
    assert os.path.isfile(job["input_path"])
    started.read()
    assert len(started.api.jobs()) == 1  # one check at a time
    started.check()
    assert started.states == [GOOD, CHECKING, "waiting"] and len(started.api.jobs()) == 2


def test_a_quiet_reader_isnt_cut_off_before_they_start(started):
    started.control.toggleRecording()
    started.hear(5.0, 0)
    assert started.control.recording


def test_a_sentence_that_sounds_bad_is_read_again_at_once(started):
    started.read(loud=0.01)
    assert started.control.current == 0 and started.api.jobs() == []
    assert started.control.sentence["problem"] and started.states[0] == AGAIN


def test_a_sentence_read_wrong_comes_back_after_the_others(started):
    started.read()
    started.check(problem=checks.OTHER_WORDS, error=0.9)
    assert started.control.current == 1 and started.states[0] == AGAIN
    for _ in range(2):
        started.read()
        started.check()
    assert started.control.current == 0 and started.control.sentence["doubtful"]
    started.control.keepAnyway()
    assert started.api.jobs()[-1]["task"] == "save_voice"


def _save(reader, tmp_path):
    """Read everything and save it as the job would."""
    for error in (0.0, 0.2, 0.1):
        reader.read()
        reader.check(error=error)
    job = reader.api.jobs()[-1]
    read = GuidedReading.load(job["input_path"])
    voice = VoiceLibrary(str(tmp_path / "voices")).save(
        job["name"], *read.sample()[:1], 48000, read.sample()[1], read.language, job["source"], job["permission"],
        replaces=job["replaces"])
    reader.finish(report={"voice": voice.key})
    return job, voice


def test_the_voice_is_saved_and_its_clone_speaks(started, tmp_path):
    job, voice = _save(started, tmp_path)
    assert (job["task"], job["reading"], job["name"], job["replaces"]) == ("save_voice", True, "Amina", "")
    control = started.control
    assert control.step == "compare" and control.voice == voice.key and control.canImprove
    assert not control._microphone.open
    assert control.cloneNeeds(_SETTINGS)["licence"] == ""
    control.speakClone(_SETTINGS)
    spoken = started.api.jobs()[-1]
    assert (spoken["task"], spoken["voice"], spoken["language"], spoken["mode"]) == ("speak", voice.key, "en", "auto")
    assert spoken["text"] not in [s["text"] for s in control.sentences]
    started.finish(output_files=[spoken["output_path"]], report={"unclear": True})
    assert control.cloneUrl.endswith("clone.wav") and control.cloneUnclear


def test_the_least_clear_sentences_make_the_same_voice_better(started, tmp_path):
    _, voice = _save(started, tmp_path)
    clone = tmp_path / "samples" / "clone.wav"
    clone.write_bytes(b"x")
    started.control.readWeakest()
    assert not clone.exists() and started.control.step == "read" and started.states == [AGAIN] * 3
    job, better = _save(started, tmp_path)
    assert job["replaces"] == voice.key and better.id == voice.id


def test_a_failed_check_is_said_and_tried_again(started):
    started.read()
    started.api.send("job1", {"event": "finished", "success": False, "error": "No space left on device"})
    assert started.control.failure and started.states[0] == CHECKING
    started.control.retry()
    assert started.control.failure == "" and len(started.api.jobs()) == 2


def test_leaving_the_page_closes_the_microphone_and_coming_back_opens_it(started):
    started.control.toggleRecording()
    started.control.setShown(False)
    assert not started.control._microphone.open and not started.control.recording
    started.control.setShown(True)
    assert started.control._microphone.open


def test_closing_deletes_what_was_read(started):
    started.read()
    folder = os.path.dirname(started.api.jobs()[0]["input_path"])
    started.control.close()
    assert not os.path.exists(folder) and started.control.step == "" and started.control.sentences == []


def test_a_saved_voice_from_a_file_is_compared_too(reader, tmp_path):
    voice = VoiceLibrary(str(tmp_path / "voices")).save(
        "Bilal", np.full(4 * _RATE, 0.3, np.float32), _RATE, [{"word": " a", "start": 0.0, "end": 3.9}], "ur", "file", True)
    reader.control._voices.reload()
    reader.control.compare(voice.key, "Bilal", ["A note."])
    assert reader.control.notes == ["A note."] and not reader.control.canImprove
    reader.control.speakClone({**_SETTINGS, "dubbing": {"mode": "zonos"}})
    assert (reader.api.jobs()[0]["language"], reader.api.jobs()[0]["mode"]) == ("ur", "zonos")


@pytest.fixture
def asked(reader, tmp_path):
    """The owner of a saved voice is to agree to its use elsewhere."""
    library = VoiceLibrary(str(tmp_path / "voices"))
    voice = library.save("Bilal", np.full(4 * _RATE, 0.3, np.float32), _RATE, [{"word": " a", "start": 0.0, "end": 3.9}],
                         "ur", "file", True)
    reader.control._voices.reload()
    reader.control.askConsent(voice.key, "Bilal", "")
    assert reader.control.step == "room"
    reader.hear(3.0, 0)
    assert reader.control.step == "consent" and not reader.control.agreed
    reader.library, reader.voice = library, voice
    return reader


def test_the_owner_agrees_to_use_outside_the_app(asked):
    control, question = asked.control, asked.library.consent_question(asked.voice.key)
    assert (control.consent["text"], control.consent["roman"]) == (question.text, question.roman)
    asked.read(seconds=8.0)
    job = asked.api.jobs()[-1]
    assert (job["task"], job["voice"]) == ("check_consent", asked.voice.key) and os.path.isfile(job["input_path"])
    asked.finish(report={"problem": "Another voice."})
    assert control.consent["problem"] == "Another voice." and not control.agreed and control._microphone.open
    asked.read(seconds=8.0)
    assert control.consent["problem"] == ""
    asked.library.give_consent(asked.voice.key, np.zeros(48000, np.float32), "", 0.9)
    asked.finish(report={"problem": ""})
    assert control.agreed and not control._microphone.open and not os.path.exists(job["input_path"])
    control.toggleRecording()
    assert not control.recording
    assert not control.leaveConsent()


def test_the_consent_can_be_read_in_another_language(asked):
    asked.control.setConsentLanguage("en")
    assert asked.control.consent["language"] == "en" and asked.control.consent["text"].startswith("I agree")


def test_a_consent_that_sounds_bad_or_fails_can_be_read_again(asked):
    asked.read(loud=0.01)
    assert asked.control.consent["problem"] and asked.api.jobs() == []
    asked.read()
    asked.api.send("job1", {"event": "finished", "success": False, "error": "No space left on device"})
    assert asked.said and asked.control.step == "consent"
    asked.read()
    assert len(asked.api.jobs()) == 2


def test_the_consent_can_come_as_a_file(asked, tmp_path):
    asked.control.consentFromFile((tmp_path / "missing.wav").as_uri())
    assert asked.said == ["Choose a video or audio file."] and asked.api.jobs() == []
    (tmp_path / "sent.m4a").write_bytes(b"x")
    asked.control.consentFromFile((tmp_path / "sent.m4a").as_uri())
    assert os.path.samefile(asked.api.jobs()[0]["input_path"], tmp_path / "sent.m4a")
    asked.finish(report={"problem": "Another voice."})
    assert (tmp_path / "sent.m4a").exists()


def test_the_comparison_comes_back_after_the_consent(started, tmp_path):
    _, voice = _save(started, tmp_path)
    control = started.control
    control.askConsent(voice.key, "Amina", "")
    started.hear(3.0, 0)
    assert control.step == "consent"
    assert control.leaveConsent() and control.step == "compare" and control.canImprove and control.consent == {}
    assert not control._microphone.open


def test_the_licence_is_asked_for_before_the_clone_speaks(reader, tmp_path):
    test_a_saved_voice_from_a_file_is_compared_too(reader, tmp_path)
    needs = reader.control.cloneNeeds({"dubbing": {"mode": "omnivoice"}, "performance": {"profile": "balanced"}})
    assert needs["licence"] == "omnivoice"
    assert reader.control.cloneNeeds({"dubbing": {"mode": "xtts"}, "performance": {}})["silent"]
