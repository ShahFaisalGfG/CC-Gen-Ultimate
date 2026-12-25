# fake_api.py - stands in for the embedded API, so controllers are tested without a server or sockets

from typing import Any

from PySide6.QtCore import QCoreApplication


def ensure_app() -> QCoreApplication:
    """The test session's Qt application, which QObjects with timers need."""
    return QCoreApplication.instance() or QCoreApplication([])


class FakeSocket:
    """Stands in for QWebSocket: only the bits the controller touches."""

    class _Signal:
        def connect(self, *_):
            pass

        def disconnect(self, *_):
            pass

    errorOccurred = _Signal()

    def errorString(self):
        return "closed"

    def close(self):
        pass

    def deleteLater(self):
        pass


class FakeApi:
    """Records calls, hands job ids out in order, and answers validation with `errors`."""

    def __init__(self) -> None:
        self.posts: list[tuple[str, Any]] = []
        self.streams: dict[str, Any] = {}
        self.errors: list[str] = []
        self.settings: Any = None
        self._next_job = 0

    def get(self, path, handler=None):
        if path == "/settings" and handler is not None and self.settings is not None:
            handler(self.settings, "")

    def post(self, path, body=None, handler=None):
        self.posts.append((path, body))
        if path == "/jobs" and handler is not None:
            self._next_job += 1
            handler({"job_id": f"job{self._next_job}"}, "")
        elif path == "/jobs/validate" and handler is not None:
            handler({"errors": self.errors}, "")

    def open_stream(self, path, on_message):
        self.streams[path] = on_message
        return FakeSocket()

    def send(self, job_id: str, event: dict) -> None:
        self.streams[f"/jobs/{job_id}/stream"](event)

    def jobs(self) -> list[dict]:
        return [body for path, body in self.posts if path == "/jobs"]
