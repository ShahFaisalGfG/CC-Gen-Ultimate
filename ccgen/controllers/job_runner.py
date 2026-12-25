# job_runner.py - run one API job at a time and follow it to its end
#
# Shared by every controller that starts jobs: the studio's queue, the Workflow page's queue, and
# the Voices page. Starting a job posts its body, follows its event stream, and works out how far it
# is. `finished` comes exactly once for every start(), also when the job can't start or its stream
# breaks off, so a queue built on it never stalls.

from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtWebSockets import QWebSocket

from ccgen.controllers.api_client import ApiClient


class JobRunner(QObject):
    """One running job: its stage, its progress, and how it ended."""

    # The stage's label or progress changed.
    changed = Signal()
    # One subtitle line as it is made: the job's "segment" event.
    segment = Signal(dict)
    # The job's "finished" event, or one made here for a job that couldn't be followed to its end.
    finished = Signal(dict)

    def __init__(self, api: Callable[[], ApiClient], parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._api = api
        self._socket: Optional[QWebSocket] = None
        self._job_id: Optional[str] = None
        self.active = False
        self.cancelling = False
        self.stage = ""
        # Progress of the current step from 0 to 1, or -1 when it can't be measured.
        self.stage_progress = -1.0
        self._step = 0
        # Where the current step starts in the whole job and its share of it, both from 0 to 1.
        self._start, self._share = 0.0, 0.0
        # How far the current step got; kept when a status message makes its progress unknown.
        self._step_done = 0.0

    @property
    def fraction(self) -> float:
        """How far the job is through all of its steps, from 0 to 1."""
        return min(1.0, self._start + self._share * self._step_done)

    def start(self, body: dict[str, Any]) -> None:
        """Start a job. The runner must be idle."""
        self.active, self.cancelling, self._job_id = True, False, None
        self._step, self._start, self._share, self._step_done = 0, 0.0, 0.0, 0.0
        self._show("Starting...", -1.0)
        self._api().post("/jobs", body, self._on_started)

    def cancel(self) -> None:
        """Stop the job at its next safe point; `finished` follows."""
        if not self.active or self.cancelling:
            return
        self.cancelling = True
        self._show("Stopping...", -1.0)
        if self._job_id is not None:
            self._api().post(f"/jobs/{self._job_id}/cancel")

    def _on_started(self, data: Any, error: str) -> None:
        """Open the job's event stream, or report that it couldn't start."""
        if error or not isinstance(data, dict) or "job_id" not in data:
            self._end({"success": False, "error": error or "The job could not be started."})
            return
        self._job_id = str(data["job_id"])
        if self.cancelling:
            self._api().post(f"/jobs/{self._job_id}/cancel")
        self._socket = self._api().open_stream(f"/jobs/{self._job_id}/stream", self._on_event)
        self._socket.errorOccurred.connect(self._on_stream_error)

    def _on_event(self, event: dict[str, Any]) -> None:
        kind = event.get("event")
        if kind == "segment":
            self.segment.emit(event)
        elif kind == "progress":
            done, total = int(event["done"]), int(event["total"])
            self._enter_step(event)
            fraction = min(1.0, done / total) if total > 0 else -1.0
            self._step_done = max(self._step_done, fraction)
            self._show(self.stage, fraction)
        elif kind == "status":
            self._enter_step(event)
            self._show(str(event.get("message", "")), -1.0)
        elif kind == "finished":
            self._end(event)

    def _on_stream_error(self, *_args: Any) -> None:
        """Treat a dropped event stream as a failed job."""
        if self._socket is None:
            return
        message = self._socket.errorString()
        # The job may still be running on the server, holding the run slot the next one needs.
        if self._job_id is not None:
            self._api().post(f"/jobs/{self._job_id}/cancel")
        self._end({
            "success": False,
            "error": "The engine stopped unexpectedly while it worked on this file. Try again to continue.",
            "error_detail": f"Event stream: {message}",
        })

    def _end(self, event: dict[str, Any]) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            socket.errorOccurred.disconnect(self._on_stream_error)
            socket.close()
            socket.deleteLater()
        if not event.get("success") and self.cancelling:
            event = {**event, "cancelled": True}
        self.active, self._job_id = False, None
        self.finished.emit(event)

    def _enter_step(self, event: dict[str, Any]) -> None:
        """Follow the step an event belongs to, starting its progress over when it changes."""
        step = int(event.get("step", self._step))
        if step != self._step:
            self._step, self._step_done = step, 0.0
        self._start = float(event.get("start", self._start))
        self._share = float(event.get("share", self._share))

    def _show(self, stage: str, progress: float) -> None:
        self.stage, self.stage_progress = stage, progress
        if self.active:
            self.changed.emit()
