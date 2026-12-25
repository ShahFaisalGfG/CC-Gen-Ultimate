# test_project_ctrl.py - the project page: reading, editing, and running one project

import os
import time

import pytest

from ccgen.controllers.project_ctrl import ProjectController
from ccgen.core import jobs
from ccgen.core.projects import IN_USE, Line, ProjectStore, Speaker


class _Signal:
    def connect(self, _slot):
        pass


class _Studio:
    """The queue: says what is active and records what was asked to run."""

    projectUpdated = _Signal()
    lineMade = _Signal()
    settingsChanged = _Signal()

    def __init__(self):
        self.running = ""
        self.ran = []
        self.settings = {}

    def isActive(self, project_id):
        return bool(project_id) and project_id == self.running

    def run(self, project_id):
        self.ran.append(project_id)


@pytest.fixture
def store(tmp_path):
    return ProjectStore(str(tmp_path / "projects"))


@pytest.fixture
def page(store, tmp_path):
    (tmp_path / "talk.mp4").write_bytes(b"x")
    project = store.create(str(tmp_path / "talk.mp4"), "dub", {**jobs.studio_options({}), "target_language": "es"})
    project.status, project.language, project.result_language = "done", "en", "es"
    project.speakers = [Speaker(0, "Speaker 1"), Speaker(1, "Speaker 2")]
    store.save_lines(project, [Line(0, 0.0, 1.0, "One.", "Uno."), Line(1, 2.0, 3.0, "Two.", "Dos.", speaker=1)])
    store.save(project)
    made = ProjectController(_Studio(), store)  # type: ignore[arg-type]
    made.said = []  # type: ignore[attr-defined]
    made.notice.connect(made.said.append)  # type: ignore[attr-defined]
    assert made.open(project.id)
    return made


def _saved(page, store):
    return store.lines(page.projectId)


def test_the_page_shows_the_project(page):
    info = page.info
    assert (info["name"], info["language"], info["resultLanguage"]) == ("talk", "English", "Spanish")
    assert info["hasVideo"] and info["speaks"] and page.editable and not info["changed"]
    assert info["sourceUrl"].startswith("file:///") and info["newUrl"] == ""


def test_the_line_being_said_follows_the_player(page):
    assert [page.lineAt(ms) for ms in (500, 1500, 2500, 9000)] == [0, -1, 1, -1]


def test_an_edit_is_saved_at_once_and_marks_the_result_as_old(page, store):
    page.setLine(0, "One.", "  Una. ", 0)
    line = _saved(page, store)[0]
    assert (line.result, line.edited) == ("Una.", True) and store.load(page.projectId).changed


def test_an_edit_without_a_change_does_nothing(page, store):
    page.setLine(0, "One.", "Uno.", 0)
    assert not _saved(page, store)[0].edited and not page.info["changed"]


def test_a_corrected_original_is_translated_again(page, store):
    page.setLine(0, "One.", "Una.", 0)
    page.setLine(0, "Won.", "Una.", 0)
    line = _saved(page, store)[0]
    assert (line.text, line.edited) == ("Won.", False)
    page.setLine(0, "Wun.", "Un.", 0)
    line = _saved(page, store)[0]
    assert (line.text, line.result, line.edited) == ("Wun.", "Un.", True)


def test_a_line_can_be_given_to_another_speaker(page, store):
    page.setLine(0, "One.", "Uno.", 1)
    line = _saved(page, store)[0]
    assert (line.speaker, line.speaker_set, line.edited) == (1, True, False) and page.info["changed"]


def test_say_again_runs_with_a_new_take(page, store):
    page.sayAgain(1)
    assert [line.take for line in _saved(page, store)] == [0, 1]
    assert page._studio.ran == [page.projectId] and store.load(page.projectId).text_checked


def test_nothing_changes_while_it_runs(page, store):
    page._studio.running = page.projectId
    page.setLine(0, "One.", "Una.", 1)
    page.setSpeakerVoice(0, "stock")
    page.setOption("target_language", "fr")
    assert _saved(page, store)[0].result == "Uno." and store.load(page.projectId).options["target_language"] == "es"
    assert not page.editable and page.active


def test_speakers_take_a_name_and_a_voice(page, store):
    page.renameSpeaker(0, "  Marta  Ruiz ")
    page.renameSpeaker(1, " ")
    page.setSpeakerVoice(0, "stock")
    speakers = store.load(page.projectId).speakers
    assert [(s.name, s.voice) for s in speakers] == [("Marta Ruiz", "stock"), ("Speaker 2", "")]


def test_a_new_language_drops_voices_that_do_not_speak_it(page, store):
    page.setOption("target_language", "en")
    page.setOption("voice", "kokoro:af_heart")
    page.setSpeakerVoice(1, "kokoro:af_heart")
    page.setOption("target_language", "es")
    project = store.load(page.projectId)
    assert project.options["voice"] == "auto" and project.speakers[1].voice == ""


def test_a_first_run_is_not_taken_as_checked(page, store):
    project = store.load(page.projectId)
    project.status = "new"
    store.save(project)
    page.open(project.id)
    page.update()
    assert page._studio.ran == [project.id] and not store.load(project.id).text_checked


def test_options_that_cannot_work_are_explained_instead_of_run(page):
    page.setOption("target_language", "")
    page.update()
    assert page._studio.ran == [] and page.said == ["Choose the language to translate into."]


def test_subtitles_are_saved_beside_the_source(page, tmp_path):
    page.exportSubtitles(["srt", "vtt"], False)
    assert (tmp_path / "talk_es.srt").read_text(encoding="utf-8").count("Uno.") == 1
    assert os.path.isfile(tmp_path / "talk_es.vtt") and page.said[-1].startswith("Saved 2 files in ")


def test_lines_appear_while_they_are_made(page, store, tmp_path):
    project = store.create(str(tmp_path / "talk.mp4"), "translate", jobs.studio_options({}))
    page.open(project.id)
    page._on_line(project.id, 0, "Hello.", "transcript", 1.5, 2.0)
    page._on_line(project.id, 0, "Hola.", "translation", 1.5, 2.0)
    page._on_line(project.id, 5, "Out of place.", "transcript", 9.0, 9.5)
    page._on_line("another", 1, "Not here.", "transcript", 3.0, 3.5)
    assert [(line.text, line.result, line.start, line.end) for line in page.lines.lines] == [("Hello.", "Hola.", 1.5, 2.0)]


def _elsewhere(store, page, change):
    """Change the open project as the command line would."""
    project, lines = store.load(page.projectId), store.lines(page.projectId)
    change(project, lines)
    store.save_lines(project, lines)
    time.sleep(0.002)  # the saved time counts milliseconds
    store.save(project)


def test_an_edit_joins_what_the_command_line_changed(page, store):
    _elsewhere(store, page, lambda project, lines: lines[1].set_result("Las dos."))
    page.setLine(0, "One.", "Una.", 0)
    page.setOption("speakers", "single")
    assert [line.result for line in _saved(page, store)] == ["Una.", "Las dos."]
    assert page.lines.lines[1].result == "Las dos."


def test_an_edit_of_a_line_that_is_gone_is_reported(page, store):
    _elsewhere(store, page, lambda project, lines: setattr(lines[0], "end", 9.0))
    page.setLine(0, "One.", "Una.", 0)
    assert _saved(page, store)[0].result == "Uno." and "made again" in page.said[-1]


def test_a_project_the_command_line_runs_says_so(page, store):
    with store.claim(page.projectId):
        assert not page.editable
        page.setLine(0, "One.", "Una.", 0)
    assert _saved(page, store)[0].result == "Uno." and page.said == [IN_USE]
    _elsewhere(store, page, lambda project, lines: setattr(project, "status", "running"))
    page.open(page.projectId)
    assert page.info["elsewhere"]


def test_a_project_takes_the_current_settings_when_asked(page, store):
    assert not page.info["settingsDiffer"]
    page._studio.settings = {"dubbing": {"max_speedup": 1.7}, "model": {"name": "small"}}
    assert page.info["settingsDiffer"]
    page.useSettings()
    options = store.load(page.projectId).options
    assert options["max_speedup"] == 1.7 and options["model_name"] == "small"
    assert not page.info["settingsDiffer"] and page.info["changed"]


def test_a_removed_project_is_reported(page, store):
    store.remove(page.projectId)
    assert not page.open(page.projectId) and page.said == ["That project isn't on this PC any more."]
