# test_api_client.py - requests and streams carry on when the engine process was restarted

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PySide6.QtCore import QEvent, QObject, Signal

from ccgen.controllers import api_client
from ccgen.controllers.api_client import ApiClient, LiveStream
from tests.fake_api import ensure_app


class _Handler(BaseHTTPRequestHandler):
    """Sends back what it was sent."""

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"path": self.path, "body": json.loads(body)}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _run_until(done, seconds: float = 20.0) -> None:
    app = ensure_app()
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "timed out"
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def quick(monkeypatch):
    ensure_app()
    monkeypatch.setattr(api_client, "_RETRY_MS", 20)


def test_a_request_waits_for_the_engines_to_come_back(quick):
    port, replies = _free_port(), []
    client = ApiClient(f"http://127.0.0.1:{port}")
    client.post("/jobs", {"task": "studio"}, lambda data, error: replies.append((data, error)))
    started = time.monotonic()
    _run_until(lambda: time.monotonic() - started > 0.5)
    assert replies == []
    server = HTTPServer(("127.0.0.1", port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _run_until(lambda: bool(replies))
    finally:
        server.shutdown()
        server.server_close()
    assert replies == [({"path": "/jobs", "body": {"task": "studio"}}, "")]


def test_a_client_can_go_while_its_reply_is_being_cleaned_up(quick, monkeypatch):
    """The reply is deleted on the next pass of the event loop, by when nobody may hold the client."""
    monkeypatch.setattr(api_client, "_START_WAIT_S", 0.0)
    replies = []
    for _ in range(3):
        client = ApiClient(f"http://127.0.0.1:{_free_port()}")
        client.get("/settings", lambda data, error: replies.append(error))
        _run_until(lambda: bool(replies))
        del client
        replies.clear()
        ensure_app().processEvents()
        ensure_app().sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_request_gives_up_with_plain_words(quick, monkeypatch):
    monkeypatch.setattr(api_client, "_START_WAIT_S", 0.0)
    replies = []
    client = ApiClient(f"http://127.0.0.1:{_free_port()}")
    client.get("/settings", lambda data, error: replies.append((data, error)))
    _run_until(lambda: bool(replies))
    assert replies == [(None, "The engines aren't answering. Close the app and open it again.")]


class _Socket(QObject):
    connected = Signal()
    disconnected = Signal()

    def close(self) -> None:
        self.disconnected.emit()


class _Client(QObject):
    """Hands out sockets the test drives."""

    def __init__(self) -> None:
        super().__init__()
        self.sockets: list[_Socket] = []

    def open_stream(self, path, on_message) -> _Socket:
        self.sockets.append(_Socket())
        return self.sockets[-1]


def test_a_stream_opens_again_and_tells_of_each_interruption(quick):
    client, lost = _Client(), []
    stream = LiveStream(client, "/assets/stream", lambda event: None, lambda: lost.append(True))  # type: ignore[arg-type]
    client.sockets[0].connected.emit()
    client.sockets[0].disconnected.emit()
    assert len(lost) == 1
    _run_until(lambda: len(client.sockets) == 2)
    client.sockets[1].disconnected.emit()  # the engines are still starting: nothing new was lost
    _run_until(lambda: len(client.sockets) == 3)
    assert len(lost) == 1
    client.sockets[2].connected.emit()
    stream.close()
    assert len(lost) == 1 and len(client.sockets) == 3
