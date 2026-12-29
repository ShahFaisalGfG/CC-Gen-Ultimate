# access.py - lets only the app's own window use the engines' local server
#
# The server listens on 127.0.0.1, which other computers can't reach, but every program and every
# Windows account on this PC can, and so can a web page that makes its own name point there. The jobs
# it takes read and write the user's files. So the window makes a new key at each start and hands it to
# the engine process through their pipe; a request without it is refused before it is read.

import hmac

from starlette.types import ASGIApp, Receive, Scope, Send

_POLICY_VIOLATION = 1008


def authorization(key: str) -> str:
    """The Authorization header that carries `key`."""
    return f"Bearer {key}"


def with_key(base_url: str, key: str) -> str:
    """The server's address with the key in it, for ApiClient. Never log it."""
    return base_url.replace("http://", f"http://ccgen:{key}@", 1)


class KeyGuard:
    """Passes on the requests and streams that carry the key; refuses the others."""

    def __init__(self, app: ASGIApp, key: str) -> None:
        self._app = app
        self._expected = authorization(key).encode("ascii")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one request, stream, or start and stop message, as the ASGI interface asks."""
        if scope["type"] == "lifespan" or self._has_key(scope):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await receive()
            await send({"type": "websocket.close", "code": _POLICY_VIOLATION})
        else:
            await send({"type": "http.response.start", "status": 401, "headers": [(b"content-length", b"0")]})
            await send({"type": "http.response.body", "body": b""})

    def _has_key(self, scope: Scope) -> bool:
        given = [value for name, value in scope["headers"] if name == b"authorization"]
        return len(given) == 1 and hmac.compare_digest(given[0], self._expected)
