# test_access.py - the engines' local server answers only the window that started it

import time
import urllib.error
import urllib.request

import pytest

from ccgen.api.access import with_key
from ccgen.api.embedded import EmbeddedServer
from ccgen.api.engine_process import EngineProcess
from ccgen.controllers.api_client import ApiClient
from tests.fake_api import ensure_app

KEY = "the-key-of-this-start"


@pytest.fixture(scope="module")
def server():
    started = EmbeddedServer(KEY)
    started.start()
    assert started.wait_ready(60)
    yield started
    started.stop()


def _run_until(done, seconds: float = 60.0) -> None:
    app = ensure_app()
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "timed out"
        app.processEvents()
        time.sleep(0.01)


@pytest.mark.parametrize("header", [None, "", "Bearer ", "Bearer wrong", f"Basic {KEY}", KEY])
@pytest.mark.parametrize("path", ["/health", "/settings", "/jobs/validate"])
def test_a_request_without_the_key_is_refused(server, path, header):
    request = urllib.request.Request(server.base_url + path, headers={} if header is None else {"Authorization": header})
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(request, timeout=30)
    assert refused.value.code == 401 and refused.value.read() == b""


def test_the_window_s_requests_carry_the_key(server):
    ensure_app()
    replies = []
    client = ApiClient(with_key(server.base_url, KEY))
    client.post("/jobs/validate", {"task": "nothing"}, lambda data, error: replies.append((data, error)))
    _run_until(lambda: bool(replies))
    assert replies[0][0]["errors"] and replies[0][1] == ""


@pytest.mark.parametrize("key, opens", [(KEY, True), ("wrong", False)])
def test_a_stream_needs_the_key_too(server, key, opens):
    ensure_app()
    seen = []
    client = ApiClient(with_key(server.base_url, key))
    socket = client.open_stream("/assets/stream", lambda _event: None)
    socket.connected.connect(lambda: seen.append(True))
    socket.disconnected.connect(lambda: seen.append(False))
    _run_until(lambda: bool(seen))
    assert seen[0] is opens
    socket.close()


def test_the_key_is_new_at_each_start_and_never_in_the_plain_address():
    one, other = EngineProcess(), EngineProcess()
    assert one.key != other.key and len(one.key) >= 32
    assert one.key in one.access_url and one.key not in one.base_url
