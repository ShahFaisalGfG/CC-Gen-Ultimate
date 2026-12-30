# single_instance.py - one CC-Gen-Ultimate window per user session; later launches hand their files to it
#
# The first launch listens on a local channel (ccgen/system/channel.py: a named pipe, or a socket on
# Linux). A later launch (Explorer's menu, "Open with", a shortcut) connects, sends its request as
# one line of JSON, and exits once the window answers "OK", so its files join the open window's
# queues instead of starting a second copy that loads its own models. With no answer within
# _ANSWER_MS it opens its own window, so its files are never lost. The window answers at once but
# holds the requests until it has loaded (attach()), and drops a request whose sender stopped
# waiting, which has already opened the files itself.
# Two launches can find nobody listening at the same time, so channel.alone turns "try to send, else
# listen" into one step: simultaneous launches (several files opened with Enter) end with one window.
# The channel is this user's own, only this user may connect, and a sender writes only to one served by
# its own account, so another account can't take the name and read the paths.

from __future__ import annotations

import logging
import time
from functools import partial

import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ccgen.system import channel
from ccgen.utils.launch import LaunchRequest

APP_PREFIX = "CC-Gen-Ultimate"
_CONNECT_MS = 2000
_ANSWER_MS = 10_000      # how long a later launch waits for the window to take its request
_LOCK_MS = 30_000        # longer than one sender holds the lock: connect + _ANSWER_MS
_ACK_WRITE_MS = 1000
_ACK = b"OK\n"
# The second is what a socket gives whose window ended by force.
_NOBODY_LISTENS = (QLocalSocket.LocalSocketError.ServerNotFoundError, QLocalSocket.LocalSocketError.ConnectionRefusedError)

_log = logging.getLogger(__name__)


class SingleInstance(QObject):
    """Routes later launches to the first CC-Gen-Ultimate window of this user session."""

    # Every later launch, with or without files, as its LaunchRequest: the window comes to the
    # front and queues the files.
    launchReceived = Signal(object)

    def __init__(self, prefix: str = APP_PREFIX, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._account = _own_account()
        self._address = channel.address(prefix)
        self._launch_name = f"{prefix}-instance"
        self._server: QLocalServer | None = None
        self._inboxes: dict[QLocalSocket, bytearray] = {}
        self._pending: list[LaunchRequest] = []
        self._attached = False

    def try_forward(self, request: LaunchRequest) -> bool:
        """Hand the launch to the open window and return True, or return False to open a window.

        With no window to hand it to, this process starts listening for later launches.
        """
        with channel.alone(self._launch_name, _LOCK_MS) as alone:
            if not alone:
                _log.warning("Another launch of CC-Gen-Ultimate takes long; going on without waiting for it")
            sock = QLocalSocket()
            sock.connectToServer(self._address)
            if not sock.waitForConnected(_CONNECT_MS):
                if sock.error() in _NOBODY_LISTENS:
                    channel.clear_address(self._address)
                    self._listen()
                else:
                    _log.warning("The open CC-Gen-Ultimate window can't be reached (%s); opening a new window",
                                 sock.errorString())
                return False
            try:
                return self._send(sock, request)
            finally:
                sock.abort()

    def attach(self) -> None:
        """Deliver the launches that arrived while the window was loading, in order, then each as it comes."""
        self._attached = True
        pending, self._pending = self._pending, []
        for request in pending:
            self.launchReceived.emit(request)

    def close(self) -> None:
        """Stop listening for later launches (on exit)."""
        if self._server is not None:
            self._server.close()
            # A sender still connected is hung up on now, and its handlers go first: they hold this object
            # and the socket, and freeing those together after the hang-up can crash the process.
            for sock in self._server.findChildren(QLocalSocket):
                sock.readyRead.disconnect()
                sock.disconnected.disconnect()
                sock.abort()
            self._inboxes.clear()
            self._server = None

    # ── Sending (a later launch) ─────────────────────────────────────────────

    def _send(self, sock: QLocalSocket, request: LaunchRequest) -> bool:
        """Write the request and wait for the window's answer; False when it doesn't come in time."""
        if not self._account or channel.peer_account(int(sock.socketDescriptor())) != self._account:
            _log.warning("The CC-Gen-Ultimate channel isn't served by this account; opening a new window")
            return False
        channel.may_come_forward()  # lets the open window come to the front
        deadline = time.monotonic() + _ANSWER_MS / 1000
        sock.write(request.encode())
        while sock.bytesToWrite() > 0:
            if not sock.waitForBytesWritten(_left_ms(deadline)):
                return _gave_up(sock)
        # The answer can arrive while the write is still being waited on; it is then already
        # buffered, and waitForReadyRead() only waits for more, so read before every wait.
        answer = bytearray(sock.readAll().data())
        while b"\n" not in answer:
            if not sock.waitForReadyRead(_left_ms(deadline)):
                return _gave_up(sock)
            answer += sock.readAll().data()
        return bytes(answer).startswith(_ACK)

    # ── Receiving (the window) ───────────────────────────────────────────────

    def _listen(self) -> None:
        """Start the server later launches connect to; only this user's processes may connect."""
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.newConnection.connect(self._accept)
        if server.listen(self._address):
            self._server = server
        else:
            _log.warning("Could not listen for later CC-Gen-Ultimate launches: %s", server.errorString())
            server.deleteLater()

    def _accept(self) -> None:
        """Take every waiting connection; each one carries a single request line."""
        server = self._server
        while server is not None and server.hasPendingConnections():
            sock = server.nextPendingConnection()
            self._inboxes[sock] = bytearray()
            sock.readyRead.connect(partial(self._read, sock))
            sock.disconnected.connect(partial(self._closed, sock))

    def _read(self, sock: QLocalSocket) -> None:
        """Collect bytes until the request line is complete, then answer and queue it."""
        inbox = self._inboxes.get(sock)
        if inbox is None:
            return
        inbox += sock.readAll().data()
        line, complete, _rest = inbox.partition(b"\n")
        if not complete:
            return
        del self._inboxes[sock]
        try:
            request = LaunchRequest.decode(bytes(line))
        except ValueError as error:
            _log.warning("Could not read a message from another CC-Gen-Ultimate launch: %s", error)
            sock.disconnectFromServer()
            return
        # Asked before answering: a sender hangs up as soon as it has the answer, and the wait below
        # then fails just as it does for one that had stopped waiting, whose request must be dropped.
        if not channel.peer_waits(int(sock.socketDescriptor())):
            _log.info("A later CC-Gen-Ultimate launch stopped waiting and opened its own window")
            return
        sock.write(_ACK)
        sock.waitForBytesWritten(_ACK_WRITE_MS)
        if self._attached:
            self.launchReceived.emit(request)
        else:
            self._pending.append(request)

    def _closed(self, sock: QLocalSocket) -> None:
        """Handle what a sender wrote just before hanging up, then free its socket."""
        if not shiboken6.isValid(sock):
            # The window is closing with this sender still connected, and the socket's own
            # destructor reported the hang-up: there is nothing left to read or to free.
            self._inboxes.pop(sock, None)
            return
        self._read(sock)
        self._inboxes.pop(sock, None)
        sock.deleteLater()


def _left_ms(deadline: float) -> int:
    """Milliseconds until deadline (0 once it has passed)."""
    return max(0, int((deadline - time.monotonic()) * 1000))


def _gave_up(sock: QLocalSocket) -> bool:
    """Log that the window didn't take the request in time and return False (open a new window)."""
    _log.warning("The open CC-Gen-Ultimate window didn't answer in %d s (%s); opening a new window",
                 _ANSWER_MS // 1000, sock.errorString())
    return False


def _own_account() -> str:
    """The account this process runs as, or "" (logged) if it can't be read."""
    try:
        return channel.own_account()
    except OSError as error:
        _log.warning("Could not read this account's name: %s", error)
        return ""
