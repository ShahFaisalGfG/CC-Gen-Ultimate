# test_cli_speak.py - ccgen speak: a text or the lines of a file, which voice and language, and what is refused

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from ccgen import cli, cli_tasks
from ccgen.core.voice_library import VoiceLibrary
from ccgen.utils import app_dirs
from ccgen.utils import settings as settings_module
from tests.test_task_dub import FakeCloner, FakeEngine


@pytest.fixture(autouse=True)
def private_data(tmp_path, monkeypatch):
    """Keep each test's settings and voices in its own folder."""
    monkeypatch.setattr(app_dirs, "local_data_dir", lambda: str(tmp_path / "data"))
    monkeypatch.setattr(settings_module, "get_settings_file", lambda: str(tmp_path / "settings.json"))
    monkeypatch.setattr(cli_tasks, "hold_app_marks", lambda: None)
    monkeypatch.setattr(cli_tasks, "release_app_marks", lambda: None)


@pytest.fixture
def engine(monkeypatch):
    """Speaks beeps instead of words; `voices` are the ones it was made with."""
    made = FakeEngine()
    made.voices = []
    monkeypatch.setattr("ccgen.core.tasks.dubber.create_engine", lambda voice, *_: made.voices.append(voice.key) or made)
    return made


@pytest.fixture
def speak(capsys, tmp_path):
    def run(*argv):
        code = cli.main(["speak", *map(str, argv), "--json"])
        return code, [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]

    return run


@pytest.fixture
def ali():
    """A voice saved in Urdu."""
    sound = 0.3 * np.sin(np.arange(4 * 24000) * 0.05).astype(np.float32)
    voice = VoiceLibrary().save("Ali", sound, 24000, [{"word": " Salam.", "start": 0.0, "end": 1.0}], "ur", "file", True)
    return VoiceLibrary().give_consent(voice.key, sound, "", 0.9)


def _of(events, kind):
    return [event for event in events if event["event"] == kind]


def test_a_text_becomes_a_sound_file(speak, engine, tmp_path):
    out = tmp_path / "audio" / "hello.mp3"
    code, events = speak("Good morning to you all. The library is open.", "--voice", "kokoro:af_heart", "--out", out)
    assert code == cli.EXIT_OK and engine.voices == ["kokoro:af_heart"]
    [spoken], [file] = _of(events, "speech"), _of(events, "file")
    assert [s["text"] for s in spoken["sentences"]] == ["Good morning to you all.", "The library is open."]
    assert set(spoken["sentences"][0]) == {"text", "start", "seconds", "unclear"}
    assert (file["path"], file["language"]) == (str(out), "en") and sf.info(out).format == "MP3"
    assert sf.info(out).duration == pytest.approx(spoken["seconds"], abs=0.1)


def test_every_line_of_a_file_gets_its_own(speak, engine, tmp_path):
    (tmp_path / "lines.txt").write_text("Good morning to you all.\n\nThe library is open.\n", encoding="utf-8")
    code, events = speak("--lines", tmp_path / "lines.txt", "--output-dir", tmp_path / "out")
    assert code == cli.EXIT_OK and sorted(os.listdir(tmp_path / "out")) == ["001.wav", "002.wav"]
    assert [e["input"] for e in _of(events, "speech")] == ["001.wav", "002.wav"]

    engine.calls.clear()
    code, events = speak("--lines", tmp_path / "lines.txt", "--output-dir", tmp_path / "out")
    assert code == cli.EXIT_OK and engine.calls == [] and events[-1]["skipped"] == 2
    speak("--lines", tmp_path / "lines.txt", "--output-dir", tmp_path / "out", "--existing", "keep-both")
    assert "001 (2).wav" in os.listdir(tmp_path / "out")


def test_a_voice_without_consent_is_refused(speak, engine, ali, tmp_path):
    os.remove(os.path.join(VoiceLibrary().folder, ali.id, "consent.wav"))
    code, [refused] = speak("Salam.", "--voice", "Ali", "--out", tmp_path / "a.wav")
    assert code == cli.EXIT_INVALID and "ccgen voices consent" in refused["message"] and engine.voices == []


def test_a_json_file_names_its_sound_files(speak, engine, tmp_path):
    rows = ["Good morning to you all.", {"text": "The library is open.", "out": "intro/open.mp3"}, {"text": "See you soon, friends.", "out": "end"}]
    (tmp_path / "lines.json").write_text(json.dumps(rows), encoding="utf-8")
    code, events = speak("--lines", tmp_path / "lines.json", "--output-dir", tmp_path / "out", "--format", "mp3")
    assert code == cli.EXIT_OK
    assert [os.path.relpath(e["path"], tmp_path / "out") for e in _of(events, "file")] == [
        "001.mp3", os.path.join("intro", "open.mp3"), "end.mp3"]


def test_another_program_writes_the_lines_as_it_needs_them(speak, engine, tmp_path, monkeypatch):
    rows = ["Good morning to you all.", "", json.dumps({"text": "سلام", "out": "no"}), "{broken", '{"text": 5}',
            json.dumps({"text": "Hi there.", "out": "../a.wav"}), json.dumps({"text": ""}),
            json.dumps({"text": "The library is open.", "out": "open.wav"})]
    seen = []

    def lines():
        """Each line is asked for only once the one before it is spoken."""
        for row in rows:
            seen.append(len(engine.calls))
            yield row.encode() + b"\n"

    monkeypatch.setattr("sys.stdin", SimpleNamespace(buffer=lines()))
    code, events = speak("--lines", "-", "--to", "en", "--voice", "stock", "--output-dir", tmp_path / "out")
    assert code == cli.EXIT_FAILED and (events[-1]["done"], events[-1]["failed"]) == (3, 4) and events[0]["files"] == 0
    assert [os.path.basename(e["path"]) for e in _of(events, "file")] == ["001.wav", "no.wav", "open.wav"]
    assert [e["input"] for e in _of(events, "error")] == ["003", "004", "../a.wav", "006.wav"]
    assert seen[-1] == 2 and all(e["kind"] == "invalid" and e["message"] for e in _of(events, "error"))


def test_piped_lines_need_a_voice_that_can_speak(speak, engine, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", None)  # refused before anything is read
    for arguments, message in [(["--voice", "stock"], "--to"), (["--to", "ja"], "No stock voice speaks Japanese"),
                               (["--voice", "nobody"], "no voice called nobody")]:
        code, events = speak("--lines", "-", "--output-dir", tmp_path, *arguments)
        assert code == cli.EXIT_INVALID and message in events[-1]["message"]
    assert speak("--lines", "-", "--to", "en")[0] == cli.EXIT_INVALID


def test_a_text_file_is_spoken_whole(speak, engine, tmp_path):
    (tmp_path / "chapter.txt").write_text("Good morning to you all.\nThe library is open.", encoding="utf-16")
    code, events = speak("--text-file", tmp_path / "chapter.txt", "--to", "en", "--out", tmp_path / "chapter.wav")
    assert code == cli.EXIT_OK and len(_of(events, "speech")[0]["sentences"]) == 2


def test_a_saved_voice_speaks_its_own_language(speak, ali, tmp_path, monkeypatch):
    cloner = FakeCloner()
    monkeypatch.setattr("ccgen.core.tasks.dubber.create_engine", lambda *_: cloner)
    monkeypatch.setattr("ccgen.core.tasks.voices.Dubber._checker", lambda self, cast: None)
    out = tmp_path / "a.wav"
    code, events = speak("آج موسم بہت اچھا ہے۔", "--voice", "ali", "--out", out)
    assert code == cli.EXIT_INVALID and "--accept-terms omnivoice" in events[-1]["message"] and not out.exists()
    code, events = speak("آج موسم بہت اچھا ہے۔", "--voice", "ali", "--voices", "zonos", "--out", out)
    assert code == cli.EXIT_OK and _of(events, "file")[0]["language"] == "ur"
    assert _of(events, "use") == [] and _of(events, "speech")[0]["use"] == "any"
    assert VoiceLibrary().get("ali").engines == ["zonos"] and VoiceLibrary().get("ali").consent


def test_speech_that_isnt_for_any_use_says_so_once(speak, ali, tmp_path, monkeypatch):
    monkeypatch.setattr("ccgen.core.tasks.dubber.create_engine", lambda *_: FakeCloner())
    monkeypatch.setattr("ccgen.core.tasks.voices.Dubber._checker", lambda self, cast: None)
    (tmp_path / "lines.txt").write_text("سلام۔\nخدا حافظ۔\n", encoding="utf-8")
    code, events = speak("--lines", tmp_path / "lines.txt", "--voice", "ali", "--voices", "omnivoice",
                         "--accept-terms", "omnivoice", "--output-dir", tmp_path / "out")
    [use] = _of(events, "use")
    assert code == cli.EXIT_OK and use["use"] == "non-commercial" and "OmniVoice" in use["message"]
    assert [e["use"] for e in _of(events, "speech")] == ["non-commercial"] * 2


def test_latin_letters_come_with_a_warning(speak, engine, tmp_path):
    code, events = speak("Aaj mausam acha hai", "--to", "ur", "--out", tmp_path / "a.wav")
    assert code == cli.EXIT_OK and "Latin letters" in _of(events, "warning")[0]["message"]


@pytest.mark.parametrize("arguments, message", [
    ([], "Give a text"), (["Hi there.", "--text-file", "x.txt"], "Give a text"), (["Hi there."], "--out"),
    (["Hi.", "--out", "a.wav"], "--to"), (["Hi.", "--to", "en", "--out", "a.ogg"], "WAV or MP3"),
    (["...", "--to", "en", "--out", "a.wav"], "Write something"), (["Hi.", "--to", "ja", "--out", "a.wav"], "No stock voice speaks Japanese"),
    (["Hi.", "--voice", "nobody", "--out", "a.wav"], "no voice called nobody"),
    (["Hi.", "--voice", "original", "--to", "en", "--out", "a.wav"], "no original speaker"),
    (["Hi.", "--voice", "kokoro:af_heart", "--to", "es", "--out", "a.wav"], "doesn't speak"),
    (["Hi.", "--out", "a.wav", "--output-dir", "x"], "--output-dir goes with --lines"),
    (["--text-file", "missing.txt", "--out", "a.wav"], "can't be read"), (["--lines", "missing.txt"], "--output-dir"),
])
def test_what_cant_be_spoken_is_refused(speak, engine, tmp_path, monkeypatch, arguments, message):
    monkeypatch.chdir(tmp_path)
    code, events = speak(*arguments)
    assert code == cli.EXIT_INVALID and message in events[-1]["message"] and engine.calls == []


@pytest.mark.parametrize("content, message", [
    ("[]", "no line to speak"), ("{}", "must hold a list"), ("[", "isn't valid JSON"), ("[1]", "item 1"), ('[{"text": "a", "out": 1}]', "item 1"),
    ('[{"text": "Hi there.", "out": "../a.wav"}]', "isn't inside"), ('[{"text": "Hi there.", "out": "a"}, {"text": "Hi.", "out": "A.wav"}]', "Two lines"),
])
def test_a_wrong_lines_file_is_explained(speak, engine, tmp_path, content, message):
    (tmp_path / "lines.json").write_text(content, encoding="utf-8")
    code, events = speak("--lines", tmp_path / "lines.json", "--output-dir", tmp_path / "out", "--to", "en")
    if message == "Two lines" and os.path.normcase("A") == "A":
        assert code == cli.EXIT_OK  # two different files on Linux
    else:
        assert code == cli.EXIT_INVALID and message in events[-1]["message"]
