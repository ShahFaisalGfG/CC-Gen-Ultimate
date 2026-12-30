# desktop_linux.py - the Linux side of ccgen.system.desktop: D-Bus and xdg-open

from __future__ import annotations

import errno
import logging
import os
import shutil
import signal
import socket
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QSocketNotifier, Qt, QUrl, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage
from PySide6.QtGui import QDesktopServices, QGuiApplication

assert sys.platform != "win32"  # tells pyright whose code this is

from ccgen.system.linux import start_program

_FILE_MANAGER = "org.freedesktop.FileManager1"
_PORTAL = "org.freedesktop.portal.Desktop"
_ANSWER_MS = 500
_FILE_MANAGER_MS = 10_000
# What the app's buttons and links open.
_OPENED = ("file", "https")

_log = logging.getLogger(__name__)


# ── Files and links ───────────────────────────────────────────────────

def _open_path(path: str) -> None:
    """Open a file, a folder, or a web address with its usual program."""
    opener = shutil.which("xdg-open")
    if opener is None:
        raise FileNotFoundError(errno.ENOENT, "xdg-open isn't installed")
    start_program([opener, path])


class _Opener(QObject):
    """Opens what Qt is asked to open. Qt would hand the program this app's own Qt settings, with which a
    file manager or a browser made with Qt doesn't start."""

    @Slot(QUrl)
    def open(self, url: QUrl) -> None:
        try:
            _open_path(url.toLocalFile() if url.isLocalFile() else url.toString(QUrl.ComponentFormattingOption.FullyEncoded))
        except OSError as error:
            _log.warning("Could not open a file or a link: %s", error)


_opener: _Opener | None = None


def prepare_app() -> None:
    """Let QDesktopServices and QML's Qt.openUrlExternally start programs with the user's own settings."""
    global _opener
    if _opener is None:
        _opener = _Opener()
        for scheme in _OPENED:
            QDesktopServices.setUrlHandler(scheme, _opener, "open")  # type: ignore[arg-type]  # Qt takes only a str


def show_in_folder(path: str) -> None:
    """Open the file manager with the file selected, or just its folder where the file manager can't."""
    if not QDBusConnection.sessionBus().isConnected():
        raise OSError(errno.ENOTCONN, "there is no desktop to ask")

    def ask() -> None:
        call = QDBusMessage.createMethodCall(_FILE_MANAGER, "/org/freedesktop/FileManager1", _FILE_MANAGER, "ShowItems")
        call.setArguments([[Path(path).absolute().as_uri()], ""])
        answer = QDBusConnection.sessionBus().call(call, timeout=_FILE_MANAGER_MS)
        if answer.type() == QDBusMessage.MessageType.ErrorMessage:
            try:
                _open_path(os.path.dirname(path))
            except OSError as error:
                _log.warning("Could not open the file manager: %s", error)

    # The first call starts the file manager, which can take seconds.
    threading.Thread(target=ask, name="show-in-folder", daemon=True).start()


# ── What the user set ─────────────────────────────────────────────────

def system_theme() -> str:
    """The desktop's light or dark preference; light when it has none."""
    app = QGuiApplication.instance()
    if not isinstance(app, QGuiApplication):
        return "light"
    return "dark" if app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


def animations_on() -> bool:
    """False when the user turned the desktop's animations off."""
    call = QDBusMessage.createMethodCall(_PORTAL, "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings",
                                         "ReadOne")
    call.setArguments(["org.gnome.desktop.interface", "enable-animations"])
    answer = QDBusConnection.sessionBus().call(call, timeout=_ANSWER_MS)
    values = answer.arguments() if answer.type() == QDBusMessage.MessageType.ReplyMessage else []
    return not (values and values[0] is False)


# ── The end of the session ────────────────────────────────────────────

class QuitSignals:
    """Closes the app the usual way, projects kept, when the system asks it to end (signing out, shutting
    down, Ctrl+C). Python runs a signal's handler only between its own steps, which an idle window never
    takes, so the signal also writes to a socket that Qt watches."""

    _SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)

    def __init__(self, quit_app: Callable[[], None]) -> None:
        self._quit = quit_app
        self._ours, self._theirs = socket.socketpair()
        for end in (self._ours, self._theirs):
            end.setblocking(False)
        self._before = [(number, signal.signal(number, lambda *_: None)) for number in self._SIGNALS]
        signal.set_wakeup_fd(self._theirs.fileno(), warn_on_full_buffer=False)
        self._watch = QSocketNotifier(self._ours.fileno(), QSocketNotifier.Type.Read)
        self._watch.activated.connect(self._arrived)

    def _arrived(self) -> None:
        try:
            came = self._ours.recv(64)
        except BlockingIOError:
            return
        if any(number in came for number in self._SIGNALS):
            self._quit()

    def close(self) -> None:
        self._watch.setEnabled(False)
        signal.set_wakeup_fd(-1)
        for number, handler in self._before:
            signal.signal(number, handler)
        self._ours.close()
        self._theirs.close()
