# fake_engines.py - stands in for the engine process: a tiny web server that crashes when asked to
#
# Run by tests/test_engine_process.py in a process of its own. Standard library only, so it starts fast.

import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from multiprocessing.connection import Connection


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/crash":
            os._exit(3)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(str(os.getpid()).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


def serve(pipe: Connection, port: int, key: str, crash_file: str) -> None:
    """Answer each request with this process's id until told to stop."""
    server = HTTPServer(("127.0.0.1", port), _Handler)
    pipe.send(("log", {"name": "engines", "levelno": logging.WARNING, "msg": "Started"}))
    pipe.send(("ready", server.server_port))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        pipe.recv()
    except (EOFError, OSError):
        pass
    os._exit(0)


def fail(pipe: Connection, port: int, key: str, crash_file: str) -> None:
    """End before ever answering, saying why in the crash report."""
    with open(crash_file, "w", encoding="utf-8") as fh:
        fh.write("Fatal: a library is missing")
    os._exit(1)


def load_forever(pipe: Connection, port: int, key: str, crash_file: str) -> None:
    """Engines whose libraries take longer to load than the user waits."""
    time.sleep(600)
