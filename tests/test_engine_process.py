# test_engine_process.py - the engines run apart from the window: a crash restarts them at the same
# address, and neither process outlives the other

import logging
import socket
import time
import urllib.request

import psutil
import pytest

from ccgen.api import engine_process
from ccgen.api.embedded import EmbeddedServer
from ccgen.api.engine_process import EngineProcess
from tests import fake_engines


@pytest.fixture
def start():
    started = []

    def begin(main) -> EngineProcess:
        engines = EngineProcess(main)
        started.append(engines)
        engines.start()
        return engines

    yield begin
    for engines in started:
        engines.stop()


def _pid(engines: EngineProcess) -> int:
    with urllib.request.urlopen(engines.base_url, timeout=5) as reply:
        return int(reply.read())


def _wait(done, seconds: float = 60.0) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def test_a_crash_starts_the_engines_again_at_the_same_address(start, caplog):
    engines = start(fake_engines.serve)
    assert engines.wait_ready(30)
    address, first = engines.base_url, _pid(engines)
    with pytest.raises(OSError):
        urllib.request.urlopen(address + "/crash", timeout=5)
    _wait(lambda: "stopped unexpectedly (exit code 3)" in caplog.text)
    assert not psutil.pid_exists(first)
    assert engines.wait_ready(30)
    assert engines.base_url == address and _pid(engines) != first


def test_stopping_ends_the_process_for_good(start, caplog):
    engines = start(fake_engines.serve)
    assert engines.wait_ready(30)
    process = psutil.Process(_pid(engines))
    engines.stop()
    process.wait(timeout=5)  # raises while it still runs
    assert "didn't end in time" not in caplog.text
    engines.start()  # a restart that was already under way when the app closed
    assert not engines._process.is_alive()


def test_engines_that_never_answer_are_given_up(start, caplog):
    engines = start(fake_engines.fail)
    assert engines.wait_ready(60) is False
    assert caplog.text.count("Fatal: a library is missing") == engine_process._MAX_FAILED_STARTS


def test_the_engines_log_lines_reach_the_windows_log(start, monkeypatch):
    written = []
    monkeypatch.setattr(engine_process, "write_forwarded", written.append)
    engines = start(fake_engines.serve)
    assert engines.wait_ready(30)
    assert written[0]["msg"] == "Started" and written[0]["levelno"] == logging.WARNING


def test_the_address_is_known_before_the_engines_answer(start):
    engines = start(fake_engines.serve)
    address = engines.base_url
    assert not address.endswith(":0")
    assert engines.wait_ready(30) and engines.base_url == address


def test_closing_while_the_engines_load_doesn_t_wait_for_them(start):
    engines = start(fake_engines.load_forever)
    began = time.monotonic()
    engines.stop()
    assert time.monotonic() - began < 30 and not engines._process.is_alive()
    assert engines.stopping and engines.wait_ready(1) is False


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_server_whose_port_is_taken_says_so_at_once():
    with socket.socket() as taken:
        taken.bind((engine_process.HOST, 0))
        taken.listen()
        server = EmbeddedServer("key", engine_process.HOST, taken.getsockname()[1])
        server.start()
        began = time.monotonic()
        assert server.wait_ready(60) is False and time.monotonic() - began < 45


def test_engines_that_keep_crashing_are_started_ever_less_often():
    assert [engine_process._pause(runs) for runs in range(9)] == [0, 0, 2, 4, 8, 16, 32, 60, 60]
