# engine_process.py - run the API, and with it every model, in a process of its own
#
# Models run in native libraries (PyTorch, CTranslate2, ONNX Runtime, llama.cpp). A crash in one of
# them, or Windows ending a process that ran out of memory, takes the whole process down. So the
# window lives in one process and the engines in another: when the engines go down, the window stays,
# the job that was running is reported as failed, and a new engine process answers at the same
# address. A project then continues from its last saved step.
#
# The window makes a new key at each start, which every request must carry (see access.py), and hands it
# over as it starts the engines; it is never on a command line, in a file, or in the log.
#
# The two processes share one pipe. The engines send their address and their log records, and the
# window sends "stop". The pipe also closes when either process ends, so neither outlives the other.

import faulthandler
import logging
import multiprocessing
import os
import secrets
import tempfile
import threading
import time
from multiprocessing.connection import Connection, wait
from typing import Any, Callable, Optional

from ccgen.api.access import with_key
from ccgen.utils.child_process import HOST, free_port
from ccgen.utils.leftovers import clear_leftovers
from ccgen.utils.logging import configure_from_settings, configure_logging, forward_logs, write_forwarded
from ccgen.utils.settings import load_settings

_log = logging.getLogger(__name__)

_READY = "ready"
_LOG = "log"
_LOG_CHOICE = "log choice"
_STOP = "stop"
# The first start after an install can take minutes while a virus scanner reads the libraries.
_START_TIMEOUT_S = 300.0
# How long running jobs get to reach a safe point when the app closes.
_STOP_WAIT_S = 4.0
# Engines that go down this often without ever answering won't start on this PC.
_MAX_FAILED_STARTS = 3
# Engines that go down again soon after they answered wait longer each time before the next start.
_SOON_S = 60.0
_MAX_PAUSE_S = 60.0
_CRASH_REPORT_CHARS = 4000

Main = Callable[[Connection, int, str, str], None]


class EngineProcess:
    """Keeps one engine process running for as long as the app does."""

    def __init__(self, main: Optional[Main] = None) -> None:
        self._main = main or run_engines
        self._context = multiprocessing.get_context("spawn")
        self._process: Any = None
        self._pipe: Any = None
        self._follower: Optional[threading.Thread] = None
        # Chosen here, so the window can open and send its first requests while the engines load.
        self._port = free_port()
        self._key = secrets.token_urlsafe(32)
        self._ready = threading.Event()
        self._failed_starts = 0
        self._ready_at = 0.0
        self._short_runs = 0
        self._stopping = threading.Event()
        # Guards starting against stopping: nothing may start once the app is closing.
        self._lock = threading.Lock()
        handle, self._crash_file = tempfile.mkstemp(prefix="ccgen-engine-", suffix=".txt")
        os.close(handle)

    def start(self) -> None:
        """Start the engines. Doesn't wait for them."""
        with self._lock:
            if self._stopping.is_set():
                return
            self._pipe, theirs = self._context.Pipe()
            self._process = self._context.Process(
                target=self._main, args=(theirs, self._port, self._key, self._crash_file), name="ccgen-engines", daemon=True,
            )
            self._process.start()
            theirs.close()  # only the engines hold their end now, so it closes when they go
            self._follower = threading.Thread(target=self._follow, args=(self._process, self._pipe),
                                              name="ccgen-engine-pipe", daemon=True)
            self._follower.start()

    def wait_ready(self, timeout: float = _START_TIMEOUT_S) -> bool:
        """Block until the engines answer. False when they didn't in time or can't start."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._ready.wait(0.1):
                return True
            if self._stopping.is_set() or self._failed_starts >= _MAX_FAILED_STARTS:
                return False
        return False

    @property
    def stopping(self) -> bool:
        """True once the app is closing."""
        return self._stopping.is_set()

    @property
    def base_url(self) -> str:
        """The engines' address. It stays the same when they are started again."""
        return f"http://{HOST}:{self._port}"

    @property
    def key(self) -> str:
        """What a request must carry to be answered."""
        return self._key

    @property
    def access_url(self) -> str:
        """The address with the key in it, for ApiClient. Never log it."""
        return with_key(self.base_url, self._key)

    def stop(self) -> None:
        """End the engines, giving running jobs a moment to save where they are."""
        with self._lock:
            self._stopping.set()
            process, pipe, follower = self._process, self._pipe, self._follower
        if process is not None and pipe is not None and follower is not None:
            # The follower ends with the process. Linux tells only one of the threads that wait for a
            # process that it ended, so this waits for the follower instead.
            if self._ready.is_set():
                try:
                    pipe.send(_STOP)
                except OSError:
                    _log.debug("The engines had already ended")
                follower.join(_STOP_WAIT_S + 1.0)
            else:
                process.kill()  # still loading, so nothing has to be saved
                follower.join(1.0)
            if follower.is_alive():
                _log.warning("The engines didn't end in time and were closed")
                process.kill()
                follower.join(1.0)
        try:
            os.unlink(self._crash_file)
        except OSError:
            _log.debug("The crash report file couldn't be removed", exc_info=True)

    def _follow(self, process: Any, pipe: Connection) -> None:
        """Take what the engines send until they end; start them again unless the app is closing."""
        try:
            # The process handle is watched too: engines that end before they have taken over their
            # side of the pipe leave it open.
            while pipe in wait([pipe, process.sentinel]):
                kind, *values = pipe.recv()
                if kind == _READY:
                    self._port, self._failed_starts, self._ready_at = values[0], 0, time.monotonic()
                    self._ready.set()
                    _log.info("The engines answer at %s", self.base_url)
                elif kind == _LOG:
                    write_forwarded(values[0])
                elif kind == _LOG_CHOICE:
                    configure_logging(*values)
        except (EOFError, OSError):
            pass  # the engines have ended
        process.join()
        if self._stopping.is_set():
            return
        answered = self._ready.is_set()
        self._ready.clear()  # first of all: whoever asks from here on waits for the next start
        _log.error("The engines stopped unexpectedly (exit code %s). %s", process.exitcode, self._crash_report())
        if answered:
            soon = time.monotonic() - self._ready_at < _SOON_S
            self._short_runs = self._short_runs + 1 if soon else 0
        else:
            self._failed_starts += 1
        if self._failed_starts < _MAX_FAILED_STARTS and not self._stopping.wait(_pause(self._short_runs)):
            self.start()

    def _crash_report(self) -> str:
        """What Python wrote about a native crash, if anything."""
        try:
            with open(self._crash_file, encoding="utf-8", errors="replace") as fh:
                return fh.read()[-_CRASH_REPORT_CHARS:].strip()
        except OSError:
            return ""


def _pause(short_runs: int) -> float:
    """How long to wait before starting engines whose last `short_runs` runs in a row were short."""
    return min(_MAX_PAUSE_S, 2.0 ** (short_runs - 1)) if short_runs > 1 else 0.0


def run_engines(pipe: Connection, port: int, key: str, crash_file: str) -> None:
    """The engine process: serve the API at `port`, to whoever has the key, until the app says stop or ends."""
    sending = threading.Lock()

    def send(*message: Any) -> None:
        with sending:
            try:
                pipe.send(message)
            except OSError:
                pass  # the window's process has gone; the loop below ends this one

    crash_report = open(crash_file, "w", encoding="utf-8")
    faulthandler.enable(crash_report)
    forward_logs(lambda record: send(_LOG, record), lambda enabled, level: send(_LOG_CHOICE, enabled, level))
    configure_from_settings(load_settings())
    # Deferred: FastAPI and the routes are of no use to this module's other user, the window.
    from ccgen.api.embedded import EmbeddedServer

    server = EmbeddedServer(key, HOST, port)
    server.start()
    if not server.wait_ready(_START_TIMEOUT_S):
        os._exit(1)
    send(_READY, server.port)
    threading.Thread(target=clear_leftovers, name="ccgen-leftovers", daemon=True).start()
    threading.Thread(target=_load_engines, name="ccgen-engine-imports", daemon=True).start()
    try:
        while pipe.recv() != _STOP:
            pass
    except (EOFError, OSError):
        pass  # the window's process ended without saying so
    _finish_jobs()
    # Native libraries' threads can keep a process from ending by itself.
    os._exit(0)


def _load_engines() -> None:
    """Import the engine libraries ahead of the first job, which would otherwise wait for them."""
    try:
        import ccgen.core.tasks.registry  # noqa: F401
        import ccgen.engines.translation.argos_engine  # noqa: F401
    except Exception:
        _log.error("An engine couldn't be loaded", exc_info=True)


def _finish_jobs() -> None:
    """Cancel every job and wait a moment for them to stop at a safe point."""
    from ccgen.api.routers.jobs import cancel_all_jobs, jobs_running

    cancel_all_jobs()
    deadline = time.monotonic() + _STOP_WAIT_S
    while jobs_running() and time.monotonic() < deadline:
        time.sleep(0.05)
