# test_cli_studio.py - the projects and voices commands of ccgen: making, showing, correcting, running,
# exporting, and deleting projects, and keeping saved voices.

import json
from pathlib import Path

import numpy as np
import pytest

from ccgen import cli, cli_tasks
from ccgen.core.projects import STATUS_DONE, STATUS_REVIEW, Line, ProjectStore, Speaker
from ccgen.core.tasks.base import TaskResult
from ccgen.core.voice_library import VoiceLibrary
from ccgen.utils import app_dirs
from ccgen.utils import settings as settings_module

SUBTITLE = "1\n00:00:00,000 --> 00:00:02,000\nसलाम दुनिया\n\n2\n00:00:02,000 --> 00:00:04,000\nफिर मिलेंगे\n"


@pytest.fixture(autouse=True)
def private_data(tmp_path, monkeypatch):
    """Keep each test's settings, projects, and voices in its own folder."""
    monkeypatch.setattr(app_dirs, "local_data_dir", lambda: str(tmp_path / "data"))
    monkeypatch.setattr(settings_module, "get_settings_file", lambda: str(tmp_path / "settings.json"))
    monkeypatch.setattr(cli_tasks, "hold_app_marks", lambda: None)
    monkeypatch.setattr(cli_tasks, "release_app_marks", lambda: None)


def ccgen(capsys, *argv: str) -> tuple[int, list[dict]]:
    code = cli.main([*argv, "--json"])
    return code, [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


@pytest.fixture
def subtitle(tmp_path) -> str:
    path = tmp_path / "talk_hi.srt"
    path.write_text(SUBTITLE, encoding="utf-8")
    return str(path)


@pytest.fixture
def dub(tmp_path):
    """A finished dub with two lines by two speakers."""
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"\0" * 64)
    store = ProjectStore()
    from ccgen.core import jobs
    options = {**jobs.studio_options({}), "target_language": "es", "voice": "stock"}
    project = store.create(str(video), "dub", options)
    project.language, project.result_language, project.status = "en", "es", STATUS_DONE
    project.speakers = [Speaker(0, "Speaker 1"), Speaker(1, "Speaker 2")]
    store.save_lines(project, [Line(0, 0.0, 1.0, "Hello.", "Hola."), Line(1, 1.0, 2.0, "Bye.", "Adiós.", speaker=1)])
    store.save(project)
    return project


def test_a_project_is_made_run_shown_corrected_exported_and_deleted(subtitle, tmp_path, capsys):
    code, events = ccgen(capsys, "projects", "new", subtitle, "--goal", "transliterate", "--to", "roman",
                         "--name", "Greeting")
    assert code == cli.EXIT_OK, events
    made = next(e for e in events if e["event"] == "project")
    first = Path(next(e for e in events if e["event"] == "file")["path"])
    assert first.is_file() and events[-1]["ok"] is True

    code, [shown] = ccgen(capsys, "projects", "show", made["id"])
    assert (shown["name"], shown["status"], [row["line"] for row in shown["lines"]]) == ("Greeting", "done", [1, 2])
    assert shown["lines"][0]["text"] == "सलाम दुनिया" and shown["lines"][0]["result"]

    code, [edited] = ccgen(capsys, "projects", "edit", made["id"], "--line", "2", "--text", "Phir milenge")
    assert code == cli.EXIT_OK and edited["changed"] is True
    assert ccgen(capsys, "projects", "run", made["id"])[0] == cli.EXIT_OK
    assert "Phir milenge" in first.read_text(encoding="utf-8")

    code, [exported] = ccgen(capsys, "projects", "export", made["id"], "--formats", "vtt", "--original")
    assert exported["files"][0].endswith(".vtt") and "फिर" in Path(exported["files"][0]).read_text(encoding="utf-8")

    assert ccgen(capsys, "projects", "delete", made["id"])[0] == cli.EXIT_OK
    assert ccgen(capsys, "projects", "list")[1] == [{"projects": []}]
    assert first.is_file()


def test_a_new_project_takes_the_options_it_was_given(tmp_path, capsys):
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"\0" * 64)
    code, events = ccgen(capsys, "projects", "new", str(video), "--goal", "dub", "--to", "es", "--no-run", "--review",
                         "--voice", "stock", "--background", "quieter", "--audio", "add", "--cpu", "--model", "tiny",
                         "--device", "cuda", "--spoken-language", "en", "--profile", "light")
    assert code == cli.EXIT_OK, events
    options = ProjectStore().load(events[0]["id"]).options
    assert {key: options[key] for key in ("target_language", "voice", "background", "audio", "device", "model_name",
                                          "whisper_device", "spoken_language", "profile", "review")} == {
        "target_language": "es", "voice": "stock", "background": "quieter", "audio": "track", "device": "cpu",
        "model_name": "tiny", "whisper_device": "cuda", "spoken_language": "en", "profile": "light", "review": True,
    }


@pytest.mark.parametrize("arguments, reason", [
    (["--goal", "dub", "--to", "xx"], "--to takes one of"),
    (["--goal", "captions", "--to", "es"], "doesn't go with the goal"),
    (["--goal", "voice", "--no-run"], "Choose the new voice"),
    (["--goal", "dub", "--to", "es", "--voice", "Nobody"], "no voice called Nobody"),
])
def test_a_project_that_can_t_run_is_refused_before_it_is_made(arguments, reason, tmp_path, capsys):
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"\0" * 64)
    code, events = ccgen(capsys, "projects", "new", str(video), *arguments)
    assert code == cli.EXIT_INVALID and reason in events[-1]["message"]
    assert ProjectStore().projects() == []


def test_a_subtitle_has_no_sound_to_change_the_voice_of(subtitle, capsys):
    code, events = ccgen(capsys, "projects", "new", subtitle, "--goal", "voice", "--voice", "stock")
    assert code == cli.EXIT_INVALID and "has no sound" in events[-1]["message"]


def test_a_licence_is_asked_for_before_anything_runs(dub, capsys):
    ccgen(capsys, "projects", "edit", dub.id, "--voice", "original")
    code, events = ccgen(capsys, "projects", "run", dub.id)
    assert code == cli.EXIT_INVALID and "--accept-terms omnivoice" in events[-1]["message"]


def test_edits_reach_the_line_the_speaker_and_the_options(dub, capsys):
    for edit in (["--line", "1", "--heard", "Hello there."], ["--line", "2", "--speaker", "1", "--again"],
                 ["--speaker", "2", "--name", "Ana", "--voice", "kokoro:ef_dora"],
                 ["--name", "Trailer", "--background", "remove", "--audio", "only"]):
        code, [answer] = ccgen(capsys, "projects", "edit", dub.id, *edit)
        assert code == cli.EXIT_OK and answer["changed"] is True, answer
    store = ProjectStore()
    project, lines = store.load(dub.id), store.lines(dub.id)
    assert (lines[0].text, lines[0].edited, lines[1].speaker, lines[1].take) == ("Hello there.", False, 0, 1)
    assert (project.speakers[1].name, project.speakers[1].voice, project.name) == ("Ana", "kokoro:ef_dora", "Trailer")
    assert (project.options["background"], project.options["audio"]) == ("remove", "wav")


def test_a_project_takes_the_current_settings_only_when_asked(dub, capsys):
    ccgen(capsys, "settings", "set", "dubbing.max_speedup", "1.7")
    assert ProjectStore().load(dub.id).options["max_speedup"] != 1.7
    code, [answer] = ccgen(capsys, "projects", "edit", dub.id, "--current-settings")
    assert code == cli.EXIT_OK and answer["changed"] is True
    assert ProjectStore().load(dub.id).options["max_speedup"] == 1.7
    assert ccgen(capsys, "projects", "edit", dub.id, "--current-settings")[1][0]["edited"] is False


def test_the_script_a_text_is_in_can_be_named(tmp_path, capsys):
    text = tmp_path / "song_ur.srt"
    text.write_text("1\n00:00:00,000 --> 00:00:01,000\nmera naam\n", encoding="utf-8")
    code, events = ccgen(capsys, "projects", "new", str(text), "--goal", "transliterate", "--to", "ur",
                         "--from", "roman", "--no-run")
    assert code == cli.EXIT_OK, events
    assert ProjectStore().load(events[0]["id"]).options["source_script"] == "roman"


def test_a_new_language_drops_voices_that_don_t_speak_it(dub, capsys):
    ccgen(capsys, "projects", "edit", dub.id, "--speaker", "2", "--voice", "kokoro:ef_dora")
    assert ccgen(capsys, "projects", "edit", dub.id, "--to", "fr")[0] == cli.EXIT_OK
    project = ProjectStore().load(dub.id)
    assert project.options["target_language"] == "fr" and project.speakers[1].voice == ""


@pytest.mark.parametrize("edit, reason", [
    (["--line", "9", "--text", "x"], "There is no line 9"),
    (["--line", "1", "--speaker", "7"], "There is no speaker 7"),
    (["--speaker", "2", "--voice", "kokoro:af_heart"], "doesn't speak"),
    (["--text", "x"], "--line N"),
    (["--line", "1", "--text", "x", "--to", "fr"], "in another"),
    (["--line", "1", "--voice", "stock"], "in another"),
    (["--speaker", "2", "--voice", "stock", "--current-settings"], "in another"),
    (["--from", "roman"], "--from doesn't go with the goal dub"),
])
def test_an_edit_that_fits_nothing_changes_nothing(dub, edit, reason, capsys):
    before = ProjectStore().lines(dub.id)
    code, [answer] = ccgen(capsys, "projects", "edit", dub.id, *edit)
    assert code == cli.EXIT_INVALID and reason in answer["error"]
    assert ProjectStore().lines(dub.id) == before and ProjectStore().load(dub.id).changed is False


def test_a_project_the_app_runs_is_left_alone(dub, capsys):
    store = ProjectStore()
    with store.claim(dub.id) as free:
        assert free
        for command in (["run", dub.id], ["delete", dub.id], ["edit", dub.id, "--name", "x"]):
            code, events = ccgen(capsys, "projects", *command)
            assert code == cli.EXIT_INVALID and "running in another window" in json.dumps(events)
        assert ccgen(capsys, "projects", "show", dub.id)[0] == cli.EXIT_OK
    assert store.load(dub.id).name == "talk"


def test_a_project_waiting_for_its_text_to_be_read_says_so(dub, monkeypatch, capsys):
    class Reviewed:
        stages, stage, step, cancelled = ["transcribe"], "transcribe", 0, False

        def __init__(self, config):
            pass

        def prepare(self, *_callbacks):
            store = ProjectStore()
            project = store.load(dub.id)
            project.status = STATUS_REVIEW
            store.save(project)

        def run(self, *_callbacks):
            return TaskResult(success=True, input_path=dub.source, output_files=[])

    monkeypatch.setattr("ccgen.core.tasks.registry.create_task", Reviewed)
    code, events = ccgen(capsys, "projects", "run", dub.id)
    review = next(e for e in events if e["event"] == "review")
    assert code == cli.EXIT_OK and review["id"] == dub.id and events[-1]["event"] == "done"


def test_an_edit_that_can_t_be_saved_says_why(dub, monkeypatch, capsys):
    def full(_store, _project, _lines):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ProjectStore, "save_lines", full)
    code, [answer] = ccgen(capsys, "projects", "edit", dub.id, "--line", "1", "--text", "Hola")
    assert code == cli.EXIT_INVALID and "couldn't be saved" in answer["error"] and "No space left" in answer["error"]


def test_an_unknown_project_is_exit_2(capsys):
    code, [answer] = ccgen(capsys, "projects", "show", "nothing")
    assert code == cli.EXIT_INVALID and "isn't a project" in answer["error"]


@pytest.fixture
def ali():
    tone = 0.3 * np.sin(np.arange(4 * 24000) * 0.05).astype(np.float32)
    return VoiceLibrary().save("Ali", tone, 24000, [{"word": " Hello.", "start": 0.0, "end": 1.0}], "en", "file", True)


def test_saved_voices_are_listed_renamed_and_deleted(ali, capsys):
    [listed] = ccgen(capsys, "voices", "list", "--language", "ur")[1]
    assert [v["name"] for v in listed["saved"]] == ["Ali"]
    assert listed["stock"] and {v["language"] for v in listed["stock"]} == {"ur"}
    assert ccgen(capsys, "voices", "rename", "ali", "Ali Khan")[1][0]["name"] == "Ali Khan"
    [sample] = ccgen(capsys, "voices", "sample", "Ali Khan")[1]
    assert Path(sample["path"]).is_file()
    code, [answer] = ccgen(capsys, "voices", "delete", "Ali Khan", "Nobody")
    assert code == cli.EXIT_INVALID and len(VoiceLibrary().voices()) == 1
    assert ccgen(capsys, "voices", "delete", "Ali Khan")[0] == cli.EXIT_OK
    assert ccgen(capsys, "voices", "list", "--saved")[1] == [{"saved": [], "stock": []}]


def test_a_saved_voice_is_named_in_a_project_and_in_a_dub(ali, dub, tmp_path, monkeypatch, capsys):
    assert ccgen(capsys, "projects", "edit", dub.id, "--voice", "ali")[0] == cli.EXIT_OK
    assert ProjectStore().load(dub.id).options["voice"] == ali.key


def test_saving_a_voice_needs_the_person_s_permission(tmp_path, capsys):
    code, events = ccgen(capsys, "voices", "save", str(tmp_path / "a.wav"), "--name", "Ali")
    assert code == cli.EXIT_INVALID and "--permission" in events[-1]["message"]


def test_a_voice_is_saved_from_a_recording_or_a_project_s_speaker(dub, monkeypatch, capsys):
    made = []

    class Saving:
        stages, stage, step, cancelled = ["transcribe"], "transcribe", 0, False

        def __init__(self, config):
            made.append(config)

        def prepare(self, *_callbacks):
            pass

        def run(self, *_callbacks):
            tone = 0.3 * np.sin(np.arange(4 * 24000) * 0.05).astype(np.float32)
            VoiceLibrary().save("Ana", tone, 24000, [{"word": " Hi.", "start": 0.0, "end": 1.0}], "en", "project", True)
            return TaskResult(success=True, input_path=dub.source)

    monkeypatch.setattr("ccgen.core.tasks.registry.create_task", Saving)
    code, events = ccgen(capsys, "voices", "save", "--project", dub.id, "--speaker", "2", "--name", "Ana", "--permission")
    assert code == cli.EXIT_OK and next(e for e in events if e["event"] == "voice")["name"] == "Ana"
    assert (made[0].project, made[0].speaker, made[0].source) == (dub.id, 1, "project")


def test_the_consent_is_shown_then_checked(ali, tmp_path, monkeypatch, capsys):
    code, [shown] = ccgen(capsys, "voices", "consent", "ali")
    assert code == cli.EXIT_OK and (shown["consent"], shown["language"]) == (False, "en")
    assert shown["text"] == VoiceLibrary().consent_question(ali.key).text
    problem = ["Another voice."]

    class Checking:
        stages, stage, step, cancelled = ["transcribe"], "transcribe", 0, False

        def __init__(self, config):
            assert (config.task, config.voice) == ("check_consent", ali.key)

        def prepare(self, *_callbacks):
            pass

        def run(self, *_callbacks):
            if not problem[0]:
                VoiceLibrary().give_consent(ali.key, np.zeros(48000, np.float32), "", 0.9)
            return TaskResult(success=True, input_path="said.wav", report={"problem": problem[0], "heard": "Hello."})

    monkeypatch.setattr("ccgen.core.tasks.registry.create_task", Checking)
    code, events = ccgen(capsys, "voices", "consent", "Ali", "--recording", str(tmp_path / "said.wav"))
    failed = next(e for e in events if e["event"] == "error")
    assert code == cli.EXIT_FAILED and (failed["message"], failed["detail"]) == ("Another voice.", "Hello.")
    assert not any(e["event"] == "consent" for e in events)
    problem[0] = ""
    code, events = ccgen(capsys, "voices", "consent", "Ali", "--recording", str(tmp_path / "said.wav"))
    assert code == cli.EXIT_OK and next(e for e in events if e["event"] == "consent")["key"] == ali.key


def test_a_voice_goes_to_a_file_and_back(tmp_path, capsys):
    sound = 0.3 * np.sin(np.arange(4 * 24000) * 0.05).astype(np.float32)
    voice = VoiceLibrary().save("Ali", sound, 24000, [{"word": " Hi.", "start": 0.0, "end": 1.0}], "en", "file", True)
    assert ccgen(capsys, "voices", "list", "--saved")[1][0]["saved"][0]["consent"] is False
    code, [refused] = ccgen(capsys, "voices", "export", "ali", "--out", str(tmp_path / "ali"))
    assert code == cli.EXIT_INVALID and "ccgen voices consent" in refused["error"]
    VoiceLibrary().give_consent(voice.key, sound, "", 0.9)
    file = tmp_path / "ali.ccvoice"
    code, [made] = ccgen(capsys, "voices", "export", "ali", "--out", str(tmp_path / "ali"))
    assert code == cli.EXIT_OK and made == {"ok": True, "key": voice.key, "name": "Ali", "path": str(file),
                                            "engines": [], "note": ""}
    VoiceLibrary().note_engine(voice.key, "zonos")
    assert ccgen(capsys, "voices", "export", "ali", "--out", str(file), "--replace")[1][0]["note"] == ""
    VoiceLibrary().note_engine(voice.key, "omnivoice")
    [noted] = ccgen(capsys, "voices", "export", "ali", "--out", str(file), "--replace")[1]
    assert noted["engines"] == ["zonos", "omnivoice"] and noted["note"].startswith("Speech made with OmniVoice is for non-")
    assert ccgen(capsys, "voices", "export", "Ali", "--out", str(file))[0] == cli.EXIT_INVALID
    assert ccgen(capsys, "voices", "export", "Ali", "--out", str(file), "--replace")[0] == cli.EXIT_OK

    [listed] = ccgen(capsys, "voices", "list", "--saved")[1][0]["saved"]
    assert listed["fingerprint"] == VoiceLibrary().fingerprint(voice) and listed["consent"] is True

    code, [again] = ccgen(capsys, "voices", "import", str(file))
    assert code == cli.EXIT_FAILED and "You already have this voice" in again["failed"][0]["error"]
    ccgen(capsys, "voices", "delete", "Ali")
    code, [added] = ccgen(capsys, "voices", "import", str(file), str(tmp_path / "missing.ccvoice"))
    assert code == cli.EXIT_FAILED and len(added["failed"]) == 1
    assert added["added"] == [{"key": voice.key, "name": "Ali", "language": "en", "path": str(file)}]
