# speech_server.py - a llama.cpp server that keeps a speech model loaded and speaks one text at a time
#
# llama.cpp runs ZONOS3-Mini as a program of its own. It answers on this PC only, asks for a key made
# for this run, never goes online (--offline), and ends with this process.

import base64
import http.client
import json
import logging
import re
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import weakref
from typing import Any

import numpy as np

from ccgen.engines.devices import cpu_threads, physical_cores
from ccgen.utils.child_process import HOST, free_port, start_beside

_log = logging.getLogger(__name__)

_START_TIMEOUT_S = 300.0
_LINE_TIMEOUT_S = 900.0
_POLL_S = 0.25
_ENDING_S = 5.0
_BROKEN_OFF = (OSError, http.client.HTTPException)
_REPORT_BYTES = 1500
_RATE = re.compile(r"rate=(\d+)")
# This PC is reached directly, whatever proxy Windows is set to use.
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SpeechServerError(RuntimeError):
    """The server couldn't start or speak. Its text is for the log; ccgen/core/errors.py words it for
    the user."""


class SpeechServer:
    """One running server with its model loaded."""

    def __init__(self, program: str, model: str, projector: str) -> None:
        """Start the server and wait until it answers. Raises SpeechServerError when it can't."""
        self._command = [
            program, "-m", model, "-mm", projector, "--host", HOST, "--parallel", "1", "--no-ui", "--offline",
            "--threads", str(cpu_threads(physical_cores())), "--log-verbosity", "2",
        ]
        self._start()

    def speak(self, text: str, language: str, voice_wav: bytes, max_frames: int) -> tuple[np.ndarray, int]:
        """`text` in the voice of a WAV recording, as mono samples and their rate.

        A server that went down is started again once; the text may simply have met it at a bad time.
        """
        body = {"input": text, "lang": language, "speaker_ref_b64": base64.b64encode(voice_wav).decode("ascii"),
                "n_predict": max_frames, "response_format": "pcm"}
        try:
            return self._ask(body)
        except _BROKEN_OFF as error:
            if not self._ended():
                raise SpeechServerError(f"The speech server didn't answer: {error}") from error
            _log.warning("The speech server ended (exit code %s); starting it again. %s",
                         self._process.returncode, self._report())
        self.close()
        self._start()
        try:
            return self._ask(body)
        except _BROKEN_OFF as error:
            raise SpeechServerError(f"The speech server ended while speaking. {self._report()}") from error

    def _start(self) -> None:
        """Start the program on a free port and wait for its model to load."""
        self._key = secrets.token_urlsafe(24)
        self._port = free_port()
        self._output = tempfile.TemporaryFile()
        try:
            self._process = start_beside(
                [*self._command, "--port", str(self._port)], self._output, {"LLAMA_API_KEY": self._key},
            )
        except OSError as error:
            raise SpeechServerError(f"Windows couldn't start the speech server: {error}") from error
        # Ends the program when nothing uses this server any more, so its memory comes back.
        self.close = weakref.finalize(self, _end, self._process, self._output)
        deadline = time.monotonic() + _START_TIMEOUT_S
        while not self._answers():
            if self._process.poll() is not None:
                raise SpeechServerError(f"The speech server couldn't start (exit code {self._process.returncode}). "
                                   f"{self._report()}")
            if time.monotonic() > deadline:
                self.close()
                raise SpeechServerError("The speech server took too long to start.")
            time.sleep(_POLL_S)

    def _ended(self) -> bool:
        """True when the program is gone. Its connections break off a moment before it is."""
        try:
            self._process.wait(_ENDING_S)
            return True
        except subprocess.TimeoutExpired:
            return False

    def _answers(self) -> bool:
        """True once the model is loaded."""
        try:
            with _direct.open(f"http://{HOST}:{self._port}/health", timeout=5):
                return True
        except OSError:
            return False

    def _ask(self, body: dict[str, Any]) -> tuple[np.ndarray, int]:
        """One spoken text. Raises one of _BROKEN_OFF when the server can't be reached or goes down."""
        request = urllib.request.Request(
            f"http://{HOST}:{self._port}/tts", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
        )
        try:
            with _direct.open(request, timeout=_LINE_TIMEOUT_S) as answer:
                rate = _RATE.search(answer.headers.get("Content-Type", ""))
                samples = np.frombuffer(answer.read(), dtype="<f4")
        except urllib.error.HTTPError as error:
            reason = error.read()[:_REPORT_BYTES].decode(errors="replace")
            raise SpeechServerError(f"The speech server refused a line: {reason}") from error
        if rate is None or not samples.size:
            raise SpeechServerError("The speech server sent no sound.")
        return samples.astype(np.float32), int(rate.group(1))

    def _report(self) -> str:
        """The last lines the server wrote."""
        self._output.seek(0)
        return self._output.read()[-_REPORT_BYTES:].decode(errors="replace").strip()


def _end(process: subprocess.Popen, output: Any) -> None:
    """End a server and close its output."""
    if process.poll() is None:
        process.kill()
        process.wait(5)
    output.close()
