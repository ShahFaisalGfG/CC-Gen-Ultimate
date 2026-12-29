# api_client.py - asynchronous JSON calls from the Qt controllers to the engine process's API
#
# The window opens before the engines have loaded, and after a crash they start again at the same
# address (ccgen/api/engine_process.py). Until they answer, connections are refused, which means the
# request never arrived; it is then safe to send it again, so callers only notice a delay.

import json
import logging
import time
from typing import Any, Callable, Optional, cast

from PySide6.QtCore import QByteArray, QObject, QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWebSockets import QWebSocket

from ccgen.api.access import authorization

_log = logging.getLogger(__name__)

# Called with (parsed JSON body or None, error message or "").
ReplyHandler = Callable[[Any, str], None]
EventHandler = Callable[[dict[str, Any]], None]

_RETRY_MS = 500
# How long a request waits for the engines before its caller is told.
_START_WAIT_S = 300.0
_NO_ANSWER = "The engines aren't answering. Close the app and open it again."


class ApiClient(QObject):
    """Sends JSON requests on the GUI thread's event loop and parses replies for a callback."""

    def __init__(self, base_url: str, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        address = QUrl(base_url)
        # The key of EngineProcess.access_url goes in a header, so that no address in the log holds it.
        self._authorization = authorization(address.password()).encode("ascii") if address.password() else b""
        address.setUserInfo("")
        self._base_url = address.toString().rstrip("/")
        self._net = QNetworkAccessManager(self)

    def get(self, path: str, handler: Optional[ReplyHandler] = None) -> None:
        """GET `path` and pass the parsed body to handler."""
        self._send("GET", path, None, handler)

    def post(self, path: str, body: Any = None, handler: Optional[ReplyHandler] = None) -> None:
        """POST an optional JSON body to `path`."""
        self._send("POST", path, body, handler)

    def put(self, path: str, body: Any, handler: Optional[ReplyHandler] = None) -> None:
        """PUT a JSON body to `path`."""
        self._send("PUT", path, body, handler)

    def patch(self, path: str, body: Any, handler: Optional[ReplyHandler] = None) -> None:
        """PATCH a JSON body to `path`."""
        self._send("PATCH", path, body, handler)

    def delete(self, path: str, handler: Optional[ReplyHandler] = None) -> None:
        """DELETE `path`."""
        self._send("DELETE", path, None, handler)

    def open_stream(self, path: str, on_message: EventHandler) -> QWebSocket:
        """Open a WebSocket to `path` and deliver each JSON message to on_message."""
        socket = QWebSocket(parent=self)

        def dispatch(text: str) -> None:
            try:
                on_message(json.loads(text))
            except Exception:
                _log.error("Bad stream message from %s", path, exc_info=True)

        socket.textMessageReceived.connect(dispatch)
        ws_base = self._base_url.replace("http://", "ws://").replace("https://", "wss://")
        socket.open(self._request(f"{ws_base}{path}"))
        return socket

    def follow_stream(self, path: str, on_message: EventHandler, on_lost: Callable[[], None]) -> "LiveStream":
        """Follow an event stream for as long as the app runs; `on_lost` hears of every interruption."""
        return LiveStream(self, path, on_message, on_lost)

    def _send(self, verb: str, path: str, body: Any, handler: Optional[ReplyHandler]) -> None:
        """Start a request; an empty body goes with None."""
        request = self._request(f"{self._base_url}{path}")
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        data = QByteArray(b"" if body is None else json.dumps(body).encode("utf-8"))
        _Request(self._net, verb, request, data, handler).send()

    def _request(self, address: str) -> QNetworkRequest:
        """A request to the engines, with the key they ask for."""
        request = QNetworkRequest(QUrl(address))
        if self._authorization:
            request.setRawHeader(b"Authorization", self._authorization)
        return request


class _Request(QObject):
    """One request, sent again while the engines are starting, whose parsed reply goes to a handler.

    The network manager owns it and it holds no reference back: a reference that lived as long as the
    reply could be the last one, and dropping it would delete the manager while it deletes the reply.
    """

    def __init__(self, net: QNetworkAccessManager, verb: str, request: QNetworkRequest, data: QByteArray,
                 handler: Optional[ReplyHandler]) -> None:
        super().__init__(net)
        self._verb = QByteArray(verb.encode("ascii"))
        self._request = request
        self._data = data
        self._handler = handler
        self._give_up = time.monotonic() + _START_WAIT_S
        self._reply: Optional[QNetworkReply] = None

    def send(self) -> None:
        """Send the request; _on_finished follows."""
        net = cast(QNetworkAccessManager, self.parent())
        self._reply = net.sendCustomRequest(self._request, self._verb, self._data)
        self._reply.finished.connect(self._on_finished)

    def _on_finished(self) -> None:
        reply, self._reply = self._reply, None
        if reply is None:
            return
        reply.deleteLater()
        refused = reply.error() == QNetworkReply.NetworkError.ConnectionRefusedError
        if refused and time.monotonic() < self._give_up:
            QTimer.singleShot(_RETRY_MS, self, self.send)
            return
        data: Any = None
        error = ""
        raw = bytes(reply.readAll().data())
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
            except ValueError:
                error = "The local service returned an unreadable response."
        if reply.error() != QNetworkReply.NetworkError.NoError:
            detail = data.get("detail") if isinstance(data, dict) else None
            error = _NO_ANSWER if refused else str(detail or reply.errorString())
            _log.warning("API %s failed: %s", reply.url().path(), error)
        self.deleteLater()
        if self._handler is not None:
            try:
                self._handler(data if not error else None, error)
            except Exception:
                _log.error("API reply handler failed", exc_info=True)


class LiveStream(QObject):
    """An event stream that opens itself again whenever its connection ends."""

    def __init__(self, client: ApiClient, path: str, on_message: EventHandler, on_lost: Callable[[], None]) -> None:
        super().__init__(client)
        self._client = client
        self._path = path
        self._on_message = on_message
        self._on_lost = on_lost
        self._socket: Optional[QWebSocket] = None
        self._connected = False
        self._closed = False
        self._open()

    def close(self) -> None:
        """Stop following the stream."""
        self._closed = True
        if self._socket is not None:
            self._socket.close()

    def _open(self) -> None:
        if self._closed:
            return
        self._socket = self._client.open_stream(self._path, self._on_message)
        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)

    def _on_connected(self) -> None:
        self._connected = True

    def _on_disconnected(self) -> None:
        """Runs when a connection ends and when one couldn't be made."""
        socket, self._socket = self._socket, None
        if self._closed or socket is None:
            return
        socket.deleteLater()
        if self._connected:
            self._connected = False
            self._on_lost()
        QTimer.singleShot(_RETRY_MS, self, self._open)
