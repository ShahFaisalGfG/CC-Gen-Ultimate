# test_job_runner.py - one API job followed to its end, however it ends

import pytest

from ccgen.controllers.job_runner import JobRunner
from tests.fake_api import FakeApi, ensure_app


@pytest.fixture
def api():
    return FakeApi()


@pytest.fixture
def runner(api):
    ensure_app()
    made = JobRunner(lambda: api)
    made.ends = []  # type: ignore[attr-defined]
    made.finished.connect(made.ends.append)  # type: ignore[attr-defined]
    return made


def test_progress_covers_every_step(runner, api):
    runner.start({"task": "studio"})
    api.send("job1", {"event": "progress", "done": 1, "total": 2, "step": 0, "start": 0.0, "share": 0.2})
    assert runner.fraction == 0.1 and runner.stage_progress == 0.5
    api.send("job1", {"event": "status", "message": "Speaking...", "step": 1, "start": 0.2, "share": 0.8})
    assert runner.fraction == 0.2 and runner.stage == "Speaking..." and runner.stage_progress == -1.0


def test_a_job_that_cannot_start_ends_once(runner, api, monkeypatch):
    monkeypatch.setattr(api, "post", lambda path, body=None, handler=None: handler(None, "No connection."))
    runner.start({})
    assert runner.ends == [{"success": False, "error": "No connection."}] and not runner.active


def test_a_lost_stream_fails_the_job_and_frees_the_server(runner, api):
    runner.start({})
    runner._on_stream_error()
    runner._on_stream_error()
    assert len(runner.ends) == 1 and "stopped unexpectedly" in runner.ends[0]["error"]
    assert ("/jobs/job1/cancel", None) in api.posts


def test_cancel_is_sent_once_and_marks_the_end(runner, api):
    runner.start({})
    runner.cancel()
    runner.cancel()
    assert [path for path, _ in api.posts].count("/jobs/job1/cancel") == 1
    api.send("job1", {"event": "finished", "success": False, "error": "Cancelled"})
    assert runner.ends[0]["cancelled"] is True


def test_cancel_before_the_job_has_an_id_still_stops_it(runner, api, monkeypatch):
    waiting = []
    real_post = api.post
    monkeypatch.setattr(api, "post", lambda path, body=None, handler=None: (
        waiting.append(handler) if path == "/jobs" else real_post(path, body, handler)))
    runner.start({})
    runner.cancel()
    waiting[0]({"job_id": "job7"}, "")
    assert ("/jobs/job7/cancel", None) in api.posts
