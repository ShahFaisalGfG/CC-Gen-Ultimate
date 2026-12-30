# test_studio_ctrl.py - Home: the files waiting for a goal, and the queue of projects

import time

import pytest

from ccgen.config.defaults import get_default_settings
from ccgen.controllers import studio_ctrl
from ccgen.controllers.studio_ctrl import StudioController
from ccgen.core.projects import ProjectStore
from tests.fake_api import FakeApi, ensure_app

_ACCEPTED = {"dubbing": {"omnivoice_terms_accepted": True, "xtts_terms_accepted": True}}


@pytest.fixture
def store(tmp_path):
    return ProjectStore(str(tmp_path / "projects"))


@pytest.fixture
def studio(store, monkeypatch):
    monkeypatch.setattr(studio_ctrl, "missing_studio_models", lambda *args: [])
    return _studio(store)


def _studio(store, settings=None):
    ensure_app()
    made = StudioController("http://127.0.0.1:1", store)
    made._api = FakeApi()  # type: ignore[assignment]
    made._api.settings = _ACCEPTED if settings is None else settings  # type: ignore[attr-defined]
    made.reloadDefaults()
    made.said = []  # type: ignore[attr-defined]
    made.notice.connect(made.said.append)  # type: ignore[attr-defined]
    return made


def _file(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"x")
    return str(path)


def _wait(done, seconds=60.0):
    """Let Qt deliver what other threads sent until `done()`."""
    until = time.monotonic() + seconds
    while not done() and time.monotonic() < until:
        ensure_app().processEvents()
    assert done()


def _end(studio, number, success=True, **extra):
    studio._api.send(f"job{number}", {"event": "finished", "success": success, "error": "" if success else "boom", **extra})


def _statuses(studio):
    return {row["name"]: row["status"] for row in studio.projects}


class TestDraft:
    def test_a_subtitle_joins_its_video(self, studio, tmp_path):
        video, text = _file(tmp_path, "talk.mp4"), _file(tmp_path, "talk_es.srt")
        studio.addFiles([video, text])
        assert studio.files == [{"path": video, "name": "talk.mp4", "textName": "talk_es.srt",
                                 "subtitle": False, "language": "Spanish"}]

    def test_a_subtitles_text_tells_its_language(self, studio, tmp_path):
        path = tmp_path / "talk.srt"
        path.write_text("1\n00:00:01,000 --> 00:00:03,000\nمجھے نہیں معلوم کہ وہ آج کہاں ہے\n", encoding="utf-8")
        studio.addFiles([str(path)])
        assert studio.files[0]["language"] == "Urdu" and not studio.needsTextLanguage

    def test_a_subtitle_alone_offers_only_what_text_can_become(self, studio, tmp_path):
        studio.addFiles([_file(tmp_path, "song_ur.srt")])
        assert studio.goal == "translate"
        assert [g["code"] for g in studio.goals if g["enabled"]] == ["translate", "dub", "transliterate"]

    def test_files_it_cannot_use_are_named_as_skipped(self, studio, tmp_path):
        studio.addFiles([_file(tmp_path, "notes.txt")])
        assert studio.files == [] and studio.said == ["Skipped 1 file that can't be used."]

    def test_the_same_file_is_added_once(self, studio, tmp_path):
        video = _file(tmp_path, "talk.mp4")
        studio.addFiles([video])
        studio.addFiles([video])
        assert len(studio.files) == 1

    def test_folders_added_one_after_the_other_are_both_searched(self, studio, tmp_path):
        for name in ("one", "two"):
            (tmp_path / name).mkdir()
            _file(tmp_path / name, f"{name}.mp4")
            studio.addFolder(str(tmp_path / name))
        assert studio.scanning
        _wait(lambda: not studio.scanning)
        assert sorted(f["name"] for f in studio.files) == ["one.mp4", "two.mp4"] and studio.said == []

    def test_files_found_after_the_list_was_cleared_stay_out(self, studio, tmp_path):
        _file(tmp_path, "a.mp4")
        studio.addFolder(str(tmp_path))
        studio.clearFiles()
        _wait(lambda: not studio.scanning)
        assert studio.files == [] and studio.said == []

    def test_start_waits_for_a_file_then_for_a_language(self, studio, tmp_path):
        assert studio.blocker == "Add a video, audio, or subtitle file."
        studio.addFiles([_file(tmp_path, "talk.srt")])
        assert studio.needsTextLanguage and studio.blocker == "Choose the language talk.srt is in."
        studio.setOption("spoken_language", "es")
        assert studio.blocker == ""

    def test_cloning_waits_for_its_licence(self, store, tmp_path):
        studio = _studio(store, {})
        studio.addFiles([_file(tmp_path, "talk.mp4")])
        studio.setGoal("dub")
        assert studio.pendingLicence == "omnivoice" and "licence" in studio.blocker
        studio.setOption("voice", "stock")
        assert studio.pendingLicence == "" and studio.blocker == ""

    def test_a_new_language_drops_a_voice_that_does_not_speak_it(self, studio):
        studio.setOption("target_language", "en")
        studio.setOption("voice", "kokoro:af_heart")
        studio.setOption("target_language", "es")
        assert studio.options["voice"] == "auto"

    def test_preferences_do_not_undo_a_choice_made_here(self, studio):
        studio.setOption("target_language", "ur")
        studio._api.settings = {**_ACCEPTED, "translation": {"target_lang": "fr"}}
        studio.reloadDefaults()
        assert studio.options["target_language"] == "ur"

    def test_a_launch_chooses_the_goal_only_when_the_files_suit_it(self, studio, tmp_path):
        studio.take_launch([_file(tmp_path, "talk_es.srt")], "captions")
        assert studio.goal == "translate"
        studio.take_launch([], "dub")
        assert studio.goal == "dub"


class TestLastChoices:
    """What was asked for last is there again at the next start of the app."""

    def _dub_into_urdu(self, studio, tmp_path):
        studio.addFiles([_file(tmp_path, "talk.mp4")])
        studio.setGoal("dub")
        studio.setOption("target_language", "ur")
        studio.setOption("voice", "original")
        studio.setOption("speakers", "single")
        studio.start()

    def test_the_goal_and_its_answers_come_back(self, studio, store, tmp_path):
        self._dub_into_urdu(studio, tmp_path)
        again = _studio(store)
        assert (again.goal, again.options["target_language"], again.options["voice"]) == ("dub", "ur", "original")
        assert again.options["speakers"] == "auto"  # an extra choice, made for those files

    def test_a_preference_changed_since_then_wins(self, studio, store, tmp_path):
        self._dub_into_urdu(studio, tmp_path)
        settings = get_default_settings()
        settings["translation"]["target_lang"] = "de"
        assert _studio(store, settings).options["target_language"] == "de"

    def test_a_removed_voice_is_not_offered(self, studio, store, tmp_path, monkeypatch):
        self._dub_into_urdu(studio, tmp_path)
        saved = store.last_choices()
        saved["answers"]["voice"][0] = "library:gone"
        store.save_last_choices(saved)
        assert _studio(store).options["voice"] == "auto"

    def test_a_damaged_file_starts_afresh(self, studio, store, tmp_path):
        self._dub_into_urdu(studio, tmp_path)
        for text in ("[]", "{", '{"goal": "fly", "answers": {"voice": 3}}'):
            (tmp_path / "projects" / "last.json").write_text(text, encoding="utf-8")
            assert _studio(store).goal == "captions"


class TestQueue:
    def _start(self, studio, tmp_path, *names):
        studio.addFiles([_file(tmp_path, name) for name in names])
        studio.start()

    def test_each_file_becomes_a_project_and_runs_in_turn(self, studio, tmp_path, store):
        ends = []
        studio.runFinished.connect(lambda *args: ends.append(args))
        self._start(studio, tmp_path, "a.mp4", "b.mp4")
        assert studio.files == [] and studio.busy
        assert sorted(_statuses(studio).values()) == ["queued", "running"]
        studio.refresh()  # before the engines saved that they work on it
        assert sorted(_statuses(studio).values()) == ["queued", "running"]
        assert (studio.runPosition, studio.runTotal) == (1, 2)
        job = studio._api.jobs()[0]
        assert job["task"] == "studio" and job["store"] == store.folder
        _end(studio, 1)
        assert len(studio._api.jobs()) == 2 and studio.overallProgress == 0.5
        _end(studio, 2)
        assert not studio.busy and ends[0][:3] == ("2 projects finished.", 2, 0) and ends[0][4] is False
        assert ("/jobs/release-models", None) in studio._api.posts

    def test_one_file_opens_its_project(self, studio, tmp_path):
        opened = []
        studio.openRequested.connect(opened.append)
        self._start(studio, tmp_path, "a.mp4")
        assert opened == [studio.currentId]

    def test_a_failure_is_explained_and_the_next_one_runs(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4", "b.mp4")
        _end(studio, 1, success=False, error="CUDA failed with error out of memory")
        failed = next(row for row in studio.projects if row["name"] == "a")
        assert failed["status"] == "failed" and failed["error"].startswith("The graphics card ran out of memory.")
        assert studio.busy

    def test_stopping_one_goes_on_with_the_next(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4", "b.mp4")
        studio.stop(studio.currentId)
        _end(studio, 1, success=False)
        assert _statuses(studio)["a"] == "stopped" and studio.busy

    def test_stopping_the_only_one_says_so(self, studio, tmp_path):
        ends = []
        studio.runFinished.connect(lambda *args: ends.append(args))
        self._start(studio, tmp_path, "a.mp4")
        studio.stop(studio.currentId)
        _end(studio, 1, success=False)
        assert ends[0][0] == "Stopped." and ends[0][4] is True

    def test_stop_all_empties_the_queue(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4", "b.mp4", "c.mp4")
        studio.stopAll()
        _end(studio, 1, success=False)
        assert not studio.busy and set(_statuses(studio).values()) == {"stopped"}

    def test_a_stopped_project_continues(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4")
        project = studio.currentId
        studio.stop(project)
        _end(studio, 1, success=False)
        studio.run(project)
        assert studio.currentId == project and studio._api.jobs()[1]["project"] == project

    def test_a_missing_source_is_named(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4")
        project = studio.currentId
        _end(studio, 1)
        (tmp_path / "a.mp4").unlink()
        studio.run(project)
        assert not studio.busy and studio.said[-1].startswith("a.mp4 isn't there any more.")

    def test_a_running_project_cannot_be_removed(self, studio, tmp_path):
        self._start(studio, tmp_path, "a.mp4")
        project = studio.currentId
        studio.removeProject(project)
        assert studio.said == ["Stop this project before removing it."]
        _end(studio, 1)
        studio.removeProject(project)
        assert studio.projects == [] and (tmp_path / "a.mp4").exists()


def test_projects_cut_off_by_a_crash_are_offered_again(studio, tmp_path, store):
    studio.addFiles([_file(tmp_path, "a.mp4"), _file(tmp_path, "b.mp4")])
    studio.start()
    later = _studio(store)  # the app was killed: nothing marked them as stopped
    assert later.unfinishedCount == 2 and set(_statuses(later).values()) == {"stopped"}
    later.continueUnfinished()
    assert later.unfinishedCount == 0 and later.busy and later.runTotal == 2


def test_a_crashed_run_that_is_still_ending_is_offered_a_moment_later(studio, tmp_path, store):
    studio.addFiles([_file(tmp_path, "a.mp4"), _file(tmp_path, "b.mp4")])
    studio.start()
    first = studio.currentId
    with store.claim(first):
        later = _studio(store)
        assert later.unfinishedCount == 1 and _statuses(later) == {"a": "queued", "b": "stopped"}
        assert {row["name"]: row["elsewhere"] for row in later.projects} == {"a": True, "b": False}
        later.refresh()
        assert later.unfinishedCount == 1 and later._elsewhere.isActive()
    later.refresh()
    assert later.unfinishedCount == 2 and _statuses(later)["a"] == "stopped" and not later._elsewhere.isActive()
    later.continueUnfinished()
    assert later.currentId == first


def test_what_the_command_line_did_shows_up(studio, tmp_path, store):
    project = store.create(_file(tmp_path, "a.mp4"), "captions", studio.options)
    studio.refresh()
    updated = []
    studio.projectUpdated.connect(updated.append)
    studio.refresh()
    assert updated == []
    project.status = "done"
    time.sleep(0.002)  # the saved time counts milliseconds
    store.save(project)
    studio.refresh()
    assert updated == [project.id] and _statuses(studio) == {"a": "done"}


def test_a_queue_of_many_is_shown_once_per_change(studio, tmp_path, store):
    studio.addFiles([_file(tmp_path, f"{i}.mp4") for i in range(5)])
    studio.start()
    drawn = []
    studio.projectsChanged.connect(lambda: drawn.append(1))
    studio.stopAll()
    assert len(drawn) == 1 and list(_statuses(studio).values()).count("stopped") == 4
    _end(studio, 1, success=False, cancelled=True)
    drawn.clear()
    studio._unfinished = [row["id"] for row in studio.projects]
    studio.continueUnfinished()
    assert studio.runTotal == 5 and len(drawn) <= 2


def test_running_a_checked_project_notes_that_its_text_was_read(studio, tmp_path, store):
    project = store.create(_file(tmp_path, "a.mp4"), "dub", {**studio.options, "target_language": "es", "review": True})
    project.status = "review"
    store.save(project)
    studio.run(project.id)
    assert store.load(project.id).text_checked and studio.currentId == project.id


def test_closing_in_the_middle_keeps_the_queue_in_order(studio, tmp_path, store):
    studio.addFiles([_file(tmp_path, "a.mp4"), _file(tmp_path, "b.mp4"), _file(tmp_path, "c.mp4")])
    studio.start()
    first = studio.currentId
    studio.shutdown()
    # The engines record the running project as stopped while they end.
    project = store.load(first)
    project.status = "stopped"
    store.save(project)
    later = _studio(store)
    assert later.unfinishedCount == 3
    later.continueUnfinished()
    assert later.currentId == first and later.runTotal == 3
    assert [store.load(i).name for i in later._queue] == ["b", "c"]


def test_a_stopped_queue_is_not_offered_again(studio, tmp_path, store):
    studio.addFiles([_file(tmp_path, "a.mp4"), _file(tmp_path, "b.mp4")])
    studio.start()
    studio.stopAll()
    _end(studio, 1, success=False, cancelled=True)
    assert _studio(store).unfinishedCount == 0


def test_a_project_that_needs_a_licence_asks_before_it_runs(studio, tmp_path, store):
    project = store.create(_file(tmp_path, "a.mp4"), "dub", {**studio.options, "target_language": "es"})
    asked = []
    later = _studio(store, {})
    later.licenceNeeded.connect(lambda *args: asked.append(args))
    ended = []
    later.runFinished.connect(lambda *args: ended.append(args))
    later.run(project.id)
    assert asked == [("omnivoice", project.id)] and not later.busy
    later._unfinished = [project.id]
    later.continueUnfinished()
    assert len(asked) == 2 and not later.busy and ended == []


def test_the_saved_preferences_are_used_before_the_engines_answer(tmp_path):
    settings = get_default_settings()
    settings["translation"]["target_lang"] = "ur"
    settings["dubbing"]["omnivoice_terms_accepted"] = True
    ensure_app()
    ctrl = StudioController("http://127.0.0.1:1", ProjectStore(str(tmp_path / "projects")), settings=settings)
    assert ctrl.options["target_language"] == "ur"
    ctrl.addFiles([_file(tmp_path, "talk.mp4")])
    ctrl.setGoal("dub")
    ctrl.setOption("voice", "original")
    assert ctrl.pendingLicence == "" and ctrl.blocker == ""
