# file_work.py - reading or writing a user's file away from the window's thread

import logging
from typing import Any, Callable

import av
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from ccgen.core.errors import describe

_log = logging.getLogger(__name__)


class _Signals(QObject):
    # (what the work returned, what went wrong or "").
    ended = Signal(object, str)


class FileWork(QRunnable):
    """Runs one piece of work on a pool thread; `path` is the file it is about. Keep it until
    `signals.ended` came, and connect that to a controller's own method."""

    def __init__(self, work: Callable[[], Any], path: str = "") -> None:
        super().__init__()
        self.setAutoDelete(False)  # its owner deletes it
        self._work, self.path = work, path
        self.signals = _Signals()

    def start(self) -> None:
        """Run it on the app's thread pool."""
        QThreadPool.globalInstance().start(self)

    @Slot()
    def run(self) -> None:
        """Do the work and say how it went."""
        try:
            result = self._work()
        except (OSError, ValueError, av.FFmpegError) as error:
            _log.warning("Work on %s failed: %r", self.path or "a file", error)
            self.signals.ended.emit(None, describe(error, self.path).message)
        else:
            self.signals.ended.emit(result, "")


__all__ = ["FileWork"]
