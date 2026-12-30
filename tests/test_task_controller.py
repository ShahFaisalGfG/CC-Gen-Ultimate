# test_task_controller.py - queue runner tests for ccgen.controllers.task_ctrl, over each task of core/jobs.py
#
# The embedded API is replaced by a fake client that records requests and lets each test
# play back job events, so the queue logic runs without a server, sockets, or models.

import os

import pytest

from ccgen.controllers.task_ctrl import TaskController
from ccgen.core import jobs
from ccgen.models.file_model import MediaFileModel
from tests.fake_api import FakeApi, ensure_app


def _make(task):
    """A queue for one task of core/jobs.py, on the fake API."""
    ensure_app()
    queue = type("_Queue", (TaskController,), {
        "task_key": task, "accepted_exts": jobs.TASK_EXTS[task], "file_noun": jobs.TASK_NOUNS[task],
    })
    ctrl = queue(base_url="http://127.0.0.1:1")
    ctrl._api = FakeApi()  # type: ignore[assignment]
    return ctrl


@pytest.fixture
def controller():
    return _make("generate")


@pytest.fixture
def media(tmp_path):
    paths = []
    for name in ("a.mp4", "b.mp3", "c.wav"):
        path = tmp_path / name
        path.write_bytes(b"data")
        paths.append(str(path))
    return paths


def _status(ctrl, row):
    return ctrl.fileModel.data(ctrl.fileModel.index(row), MediaFileModel.StatusRole)


def _finish(ctrl, job, success=True, outputs=None, **extra):
    """Play back a job's finished event."""
    ctrl._api.send(job, {"event": "finished", "success": success, "error": "" if success else "boom",
                         "output_files": outputs or [], **extra})


class TestQueue:
    def test_runs_files_in_order(self, controller, media):
        controller.addFiles(media)
        controller.startQueue()
        assert [b["input_path"] for b in controller._api.jobs()] == [media[0]]
        _finish(controller, "job1")
        _finish(controller, "job2")
        _finish(controller, "job3")
        assert [b["input_path"] for b in controller._api.jobs()] == media
        assert not controller.busy
        assert controller.summary == "3 of 3 files done."

    def test_failure_continues_with_next_file(self, controller, media):
        controller.addFiles(media[:2])
        controller.startQueue()
        _finish(controller, "job1", success=False)
        _finish(controller, "job2")
        assert [_status(controller, r) for r in range(2)] == ["error", "done"]
        assert controller.summary == "1 of 2 files done, 1 failed."

    def test_cancel_then_resume_skips_finished(self, controller, media):
        controller.addFiles(media)
        controller.startQueue()
        _finish(controller, "job1")
        controller.cancelQueue()
        assert ("/jobs/job2/cancel", None) in controller._api.posts
        _finish(controller, "job2", success=False, cancelled=True)
        assert [controller.fileModel.item(path)["status"] for path in media] == ["done", "cancelled", "pending"]
        # The queue shows what is still to come above what is finished.
        assert [_status(controller, r) for r in range(3)] == ["cancelled", "pending", "done"]
        controller.startQueue()
        assert controller._api.jobs()[-1]["input_path"] == media[1]

    def test_rerun_when_everything_is_done(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        _finish(controller, "job1")
        controller.startQueue()
        assert len(controller._api.jobs()) == 2

    def test_removed_file_is_skipped(self, controller, media):
        controller.addFiles(media)
        controller.startQueue()
        controller.fileModel.removeAt(1)
        _finish(controller, "job1")
        assert controller._api.jobs()[-1]["input_path"] == media[2]

    def test_progress_never_moves_backwards_between_steps(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        controller._api.send("job1", {"event": "progress", "done": 9, "total": 10, "step": 0, "start": 0.0, "share": 0.5})
        first = controller.overallProgress
        controller._api.send("job1", {"event": "progress", "done": 1, "total": 10, "step": 1, "start": 0.5, "share": 0.5})
        assert controller.overallProgress > first

    def test_status_message_keeps_the_step_progress(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        controller._api.send("job1", {"event": "progress", "done": 10, "total": 10, "step": 1, "start": 0.25, "share": 0.25})
        controller._api.send("job1", {"event": "status", "message": "Preparing...", "step": 1, "start": 0.25, "share": 0.25})
        assert controller.overallProgress == 0.5
        assert controller.stageProgress == -1.0
        assert controller.fileModel.data(controller.fileModel.index(0), MediaFileModel.ProgressRole) == 0.5
        controller._api.send("job1", {"event": "status", "message": "Speaking...", "step": 2, "start": 0.5, "share": 0.25})
        assert controller.overallProgress == 0.5

    def test_warnings_are_kept_on_the_row(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        _finish(controller, "job1", outputs=["a.srt"], warnings=["No speech was found."])
        message = controller.fileModel.data(controller.fileModel.index(0), MediaFileModel.MessageRole)
        assert message == "1 file written. Note: No speech was found."

    def test_rejects_files_the_queue_cannot_use(self, controller, tmp_path):
        sub = tmp_path / "x.srt"
        sub.write_text("")
        notices = []
        controller.notice.connect(notices.append)
        controller.addFiles([str(sub)])
        assert controller.fileModel.count == 0
        assert notices == ["Skipped 1 file that can't be used."]

    def test_file_urls_are_accepted(self, controller, media):
        controller.addFiles(["file:///" + media[0].replace("\\", "/")])
        assert controller.fileModel.count == 1


class TestOptions:
    def test_job_body_uses_options_and_input_folder(self, controller, media):
        controller.setOption("language", "ur")
        controller.setFormat("vtt", True)
        controller.addFiles(media[:1])
        controller.startQueue()
        body = controller._api.jobs()[0]
        assert body["task"] == "generate"
        assert body["language"] == "ur"
        assert body["formats"] == ["srt", "vtt"]
        assert body["output_dir"] == os.path.dirname(media[0])

    def test_unknown_option_is_ignored(self, controller):
        controller.setOption("nope", 1)
        assert "nope" not in controller.options

    def test_saved_preferences_keep_session_changes(self, controller):
        controller.setOption("model_name", "small")
        controller._api.settings = {"model": {"name": "large-v3", "device": "cpu"}}
        controller.reloadDefaults()
        assert controller.options["model_name"] == "small"
        assert controller.options["device"] == "cpu"

    def test_preferences_saved_while_running_apply_afterwards(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        controller._api.settings = {"model": {"device": "cpu"}}
        controller.reloadDefaults()
        assert controller.options["device"] == "auto"
        _finish(controller, "job1")
        assert controller.options["device"] == "cpu"

    def test_blocker_comes_from_api_validation(self, controller, media):
        controller.addFiles(media[:1])
        controller._api.errors = ["Select at least one subtitle format."]
        controller._validate()
        assert controller.blocker == "Select at least one subtitle format."
        controller.startQueue()
        assert controller._api.jobs() == []

    def test_empty_queue_blocks(self, controller):
        assert controller.blocker == "Add a video or audio file to the queue first."


def _steps(body):
    """The kinds of a workflow job's steps, in order."""
    return [step["kind"] for step in body["steps"]]


class TestTranslateQueue:
    def test_subtitle_of_unknown_language_blocks_until_chosen(self, tmp_path):
        ctrl = _make("translate")
        (tmp_path / "movie.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "movie.srt")])
        assert ctrl.needsSubtitleLanguage
        ctrl._validate()
        assert ctrl.blocker == "Choose the language of movie.srt in the queue."
        assert ctrl._api.posts == []
        ctrl.fileModel.setChosenLanguage(0, "fr")
        ctrl._validate()
        assert ctrl.blocker == ""
        ctrl.startQueue()
        assert ctrl._api.jobs()[0]["source_lang"] == "fr"

    def test_chosen_language_overrides_the_file_name(self, tmp_path):
        ctrl = _make("translate")
        ctrl.setOption("target_lang", "ur")
        (tmp_path / "movie.en.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "movie.en.srt")])
        assert ctrl.fileModel.item(str(tmp_path / "movie.en.srt"))["language"] == "en"
        ctrl.fileModel.setChosenLanguage(0, "es")
        ctrl.startQueue()
        assert ctrl._api.jobs()[0]["source_lang"] == "es"

    def test_subtitle_already_in_the_target_blocks(self, tmp_path):
        ctrl = _make("translate")
        ctrl.setOption("target_lang", "en")
        (tmp_path / "movie_en.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "movie_en.srt")])
        ctrl._validate()
        assert ctrl.blocker.startswith("movie_en.srt is already in English.")

    def test_video_is_transcribed_then_translated(self, tmp_path):
        ctrl = _make("translate")
        ctrl.setOption("target_lang", "ur")
        (tmp_path / "talk.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "talk.mp4")])
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert body["task"] == "workflow" and _steps(body) == ["generate", "translate"]
        generate, translate = body["steps"]
        assert generate["write_output"] is False and generate["language"] is None
        assert translate["input"] == "step:0" and translate["source_lang"] == "auto"
        assert translate["target_lang"] == "ur" and translate["write_output"] is True

    def test_spoken_language_is_passed_to_transcription(self, tmp_path):
        ctrl = _make("translate")
        ctrl.setOption("spoken_language", "ja")
        ctrl.setOption("target_lang", "en")
        (tmp_path / "talk.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "talk.mp4")])
        ctrl.startQueue()
        generate, translate = ctrl._api.jobs()[0]["steps"]
        assert generate["language"] == "ja" and translate["source_lang"] == "ja"

    def test_spoken_language_equal_to_the_target_blocks(self, tmp_path):
        ctrl = _make("translate")
        ctrl.setOption("spoken_language", "en")
        ctrl.setOption("target_lang", "en")
        (tmp_path / "talk.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "talk.mp4")])
        ctrl._validate()
        assert ctrl.blocker.startswith("The spoken language is English")


class TestTransliterateQueue:
    def test_video_converts_from_the_script_of_the_speech(self, tmp_path):
        ctrl = _make("transliterate")
        ctrl.setOption("target_scheme", "roman")
        (tmp_path / "talk.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "talk.mp4")])
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert _steps(body) == ["generate", "transliterate"]
        assert body["steps"][1]["source_scheme"] == "auto"

    def test_explicit_script_needs_no_language(self, tmp_path):
        ctrl = _make("transliterate")
        (tmp_path / "song.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "song.srt")])
        assert not ctrl.needsSubtitleLanguage
        ctrl.startQueue()
        assert ctrl._api.jobs()[0]["source_scheme"] == "roman"

    def test_automatic_script_follows_the_subtitle_language(self, tmp_path):
        ctrl = _make("transliterate")
        ctrl.setOption("source_scheme", "auto")
        ctrl.setOption("target_scheme", "roman")
        (tmp_path / "song.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "song.srt")])
        assert ctrl.needsSubtitleLanguage
        ctrl._validate()
        assert ctrl.blocker == "Choose the language of song.srt in the queue."
        ctrl.fileModel.setChosenLanguage(0, "ur")
        ctrl._validate()
        ctrl.startQueue()
        assert ctrl._api.jobs()[0]["source_scheme"] == "ur"

    def test_automatic_script_rejects_text_already_in_the_target(self, tmp_path):
        ctrl = _make("transliterate")
        ctrl.setOption("source_scheme", "auto")
        ctrl.setOption("target_scheme", "roman")
        (tmp_path / "song_en.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "song_en.srt")])
        ctrl._validate()
        assert ctrl.blocker.startswith("song_en.srt is already written in that script.")

    def test_automatic_script_rejects_a_language_without_one(self, tmp_path):
        ctrl = _make("transliterate")
        ctrl.setOption("source_scheme", "auto")
        (tmp_path / "song_ja.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "song_ja.srt")])
        ctrl._validate()
        assert ctrl.blocker == "Transliteration doesn't support Japanese's script (song_ja.srt)."


def _dub():
    """A dub queue whose user already accepted the voice cloning licences."""
    ctrl = _make("dub")
    ctrl._saved_settings = {"dubbing": {"omnivoice_terms_accepted": True, "xtts_terms_accepted": True}}
    return ctrl


class TestDubQueue:
    def test_voice_cloning_waits_for_the_licence(self, tmp_path):
        ctrl = _make("dub")
        (tmp_path / "movie_es.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "movie_es.srt")])
        # Automatic clones with OmniVoice on every profile, so its licence comes first, on the Light
        # profile (the default here) as on Balanced.
        assert "OmniVoice licence" in ctrl.blocker
        assert ctrl.pendingLicence == "omnivoice"
        ctrl._saved_settings["performance"] = {"profile": "balanced"}
        assert ctrl.pendingLicence == "omnivoice"
        ctrl.setOption("mode", "xtts")
        assert "XTTS-v2 licence" in ctrl.blocker
        ctrl.setOption("mode", "piper")
        assert ctrl.blocker == ""

    def test_jobs_carry_the_saved_profile(self, tmp_path):
        ctrl = _dub()
        ctrl._saved_settings["performance"] = {"profile": "balanced"}
        (tmp_path / "talk_es.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "talk_es.srt")])
        ctrl.startQueue()
        assert ctrl._api.jobs()[0]["profile"] == "balanced"

    def test_custom_profile_jobs_carry_the_recommended_profile_and_quality(self, tmp_path):
        ctrl = _dub()
        ctrl._saved_settings["performance"] = {"profile": "custom", "recommended": "balanced"}
        ctrl.setOption("quality", "full")
        (tmp_path / "talk_es.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "talk_es.srt")])
        ctrl.startQueue()
        job = ctrl._api.jobs()[0]
        assert job["profile"] == "balanced" and job["steps"][-1]["quality"] == "full"

    def test_video_alone_is_transcribed_translated_and_dubbed(self, tmp_path):
        ctrl = _dub()
        ctrl.setOption("language", "es")
        (tmp_path / "movie.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "movie.mp4")])
        ctrl._validate()
        assert not ctrl.blocker.startswith("Choose")
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert body["task"] == "workflow" and "text_path" not in body
        assert _steps(body) == ["generate", "translate", "dub"]
        assert body["steps"][1]["source_lang"] == "auto" and body["steps"][1]["target_lang"] == "es"
        assert body["steps"][2]["input"] == "step:1" and body["steps"][2]["language"] == "es"
        assert body["steps"][2]["output"] == "replace"

    def test_translation_is_skipped_when_spoken_in_the_dub_language(self, tmp_path):
        ctrl = _dub()
        ctrl.setOption("spoken_language", "es")
        ctrl.setOption("language", "es")
        (tmp_path / "movie.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "movie.mp4")])
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert _steps(body) == ["generate", "dub"] and body["steps"][1]["input"] == "step:0"

    def test_keep_the_spoken_language_never_translates(self, tmp_path):
        ctrl = _dub()
        ctrl.setOption("language", "auto")
        (tmp_path / "movie.mp4").write_bytes(b"x")
        ctrl.addFiles([str(tmp_path / "movie.mp4")])
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert _steps(body) == ["generate", "dub"] and body["steps"][1]["language"] == "auto"

    def test_lone_subtitle_becomes_a_wav(self, tmp_path):
        ctrl = _dub()
        (tmp_path / "talk_es.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "talk_es.srt")])
        ctrl.startQueue()
        body = ctrl._api.jobs()[0]
        assert body["input_path"] == str(tmp_path / "talk_es.srt")
        assert body["steps"][-1]["output"] == "wav"

    def test_subtitle_of_unknown_language_blocks_start(self, tmp_path):
        ctrl = _dub()
        (tmp_path / "talk.srt").write_text("")
        ctrl.addFiles([str(tmp_path / "talk.srt")])
        ctrl._validate()
        assert ctrl.blocker == "Choose the language of talk.srt in the queue."
        ctrl.fileModel.setChosenLanguage(0, "es")
        ctrl._validate()
        assert ctrl.blocker == ""

    def test_many_files_that_cannot_start_fail_without_overflowing_the_stack(self, tmp_path):
        ctrl = _dub()
        ctrl.setOption("mode", "piper")
        for index in range(1500):
            (tmp_path / f"clip{index}.srt").write_text("")
        ctrl.addFiles([str(p) for p in tmp_path.iterdir()])
        ctrl.startQueue()
        assert not ctrl.busy
        assert ctrl.summary == "0 of 1500 files done, 1500 failed."


class TestRunFlow:
    """No silent overwrites, plain errors with details, retries, and run times."""

    def test_existing_results_are_asked_about_once(self, controller, media):
        open(media[0][:-4] + ".srt", "w").close()
        asked = []
        controller.existingFound.connect(lambda count, name: asked.append((count, name)))
        controller.addFiles(media)
        controller.startQueue()
        assert asked == [(1, "a.mp4")] and controller._api.jobs() == []
        controller.startWith("skip")
        _finish(controller, "job1")
        _finish(controller, "job2")
        assert [b["input_path"] for b in controller._api.jobs()] == media[1:]
        assert all(b["existing"] == "skip" for b in controller._api.jobs())
        assert _status(controller, 0) == "skipped"
        assert "1 skipped" in controller.summary

    def test_without_clashes_new_files_never_replace_old_ones(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        assert controller._api.jobs()[0]["existing"] == "keep_both"

    def test_a_failed_row_reads_plainly_and_keeps_the_details(self, controller, media):
        controller.addFiles(media[:1])
        controller.startQueue()
        _finish(controller, "job1", success=False, error="CUDA failed with error out of memory",
                error_detail="RuntimeError: CUDA failed with error out of memory")
        model = controller.fileModel
        message = model.data(model.index(0), MediaFileModel.MessageRole)
        assert message.startswith("The graphics card ran out of memory.")
        assert "RuntimeError" in model.data(model.index(0), MediaFileModel.DetailRole)
        assert [f["name"] for f in controller.failedFiles] == ["a.mp4"]

    def test_try_again_failed_runs_only_those(self, controller, media):
        controller.addFiles(media[:2])
        controller.startQueue()
        _finish(controller, "job1", success=False)
        _finish(controller, "job2")
        controller.retryFailed()
        assert [b["input_path"] for b in controller._api.jobs()] == [media[0], media[1], media[0]]

    def test_run_time_is_reported(self, controller, media, monkeypatch):
        from ccgen.controllers import task_ctrl

        clock = [1000.0]
        monkeypatch.setattr(task_ctrl, "jobs_clock", lambda: clock[0])
        finished = []
        controller.runFinished.connect(lambda *args: finished.append(args))
        controller.addFiles(media[:2])
        controller.startQueue()
        clock[0] += 60
        controller._api.send("job1", {"event": "progress", "done": 1, "total": 2, "step": 0, "start": 0.0, "share": 1.0})
        assert controller.timeText == "1 min so far, about 3 min left"
        _finish(controller, "job1")
        clock[0] += 120
        _finish(controller, "job2")
        assert controller.timeText == "Took 3 min."
        assert finished[0][1:4] == (2, 0, 180.0)

    def test_the_first_download_is_named_before_start(self, controller, media, monkeypatch):
        from ccgen.controllers import task_ctrl

        monkeypatch.setattr(task_ctrl, "missing_models", lambda *args: [("Whisper small", 466_000_000)])
        controller.addFiles(media[:1])
        controller._validate()
        assert controller.downloadNote.startswith("Start downloads Whisper small (466 MB) first")
