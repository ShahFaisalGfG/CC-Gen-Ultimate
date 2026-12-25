# download_progress.py - model downloads that report their bytes and continue where they stopped
#
# Byte progress of the libraries' own downloads (Hugging Face Hub, faster-whisper) goes to a single
# per-thread callback, so the UI can show a percentage instead of a generic "downloading..."
# spinner. The Hub continues an interrupted file by itself; the files the app fetches from elsewhere
# (Kokoro, the Argos translation packages) are kept as .part files and do the same here.

import hashlib
import http.client
import importlib
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional, Sequence, TypeVar

from tqdm.auto import tqdm as base_tqdm

from ccgen.utils.callbacks import JobCancelled
from ccgen.utils.files import replace_file

_log = logging.getLogger(__name__)


# Real download progress is only as granular as the byte chunks huggingface_hub's own
# http_get() reads at a time (each chunk read fires exactly one tqdm.update() call) - its
# 10 MB default means a single chunk can cover a large fraction of a small model in one
# jump, showing as "stuck" for a while then leaping close to 100%. Shrinking this while
# download_progress() is active makes every real transfer report much more often.
_HF_DOWNLOAD_CHUNK_SIZE = 1 * 1024 * 1024
# Throttled now that chunk shrinking guarantees plenty of real updates to sample from -
# unlike before, when huggingface_hub/faster-whisper reported through tqdm.update() only a
# handful of times per download and any throttle here silently dropped nearly all of them.
_REPORT_INTERVAL_S = 0.2
_FILE_CHUNK_SIZE = 1024 * 1024
_TIMEOUT_S = 60
# A connection that breaks is opened again this often, after a pause that grows each time.
_FETCH_TRIES = 4
_FETCH_PAUSE_S = 2.0
_RANGE_NOT_SATISFIABLE = 416
_HF_RETRY_COUNT = 3
_HF_RETRY_BACKOFF_S = 1.0

_T = TypeVar("_T")

_state = threading.local()


class DownloadCancelled(JobCancelled):
    """Raised from a progress callback to unwind a download the user cancelled mid-transfer."""


class _ReportingTqdm(base_tqdm):
    """Silent tqdm bar that forwards throttled byte progress to the callback active at creation."""

    def __init__(self, *args, **kwargs) -> None:
        kwargs.pop("name", None)
        # snapshot_download also drives a second, file-count bar ("Fetching N files",
        # unit="it") through this same class alongside the real byte-progress bar
        # (unit="B") - only the latter is meaningful to report as download progress.
        self._is_bytes = kwargs.get("unit") == "B"
        kwargs["disable"] = True
        self._last_report = 0.0
        # Captured now, not re-read later from update()/close() - huggingface_hub's
        # snapshot_download fans per-file downloads out onto its own internal
        # ThreadPoolExecutor (thread_map), and those worker threads never inherit this
        # thread-local state, only bar construction happens on the thread that is actually
        # inside download_progress()'s `with` block.
        self._callback: Optional[Callable[[int, int], None]] = getattr(_state, "callback", None)
        self._cancel_check: Optional[Callable[[], bool]] = getattr(_state, "cancel_check", None)
        super().__init__(*args, **kwargs)

    def update(self, n: Optional[float] = 1) -> None:
        """Advance the counter, report (done, total), then raise if cancelled mid-transfer.

        Bypasses tqdm.update()'s own counting, since it no-ops entirely when disabled
        (its very first line is `if self.disable: return`, before touching `self.n`).
        """
        self.n += n or 0
        _report_bar(self)
        _maybe_cancel(self._cancel_check)

    def close(self) -> None:
        """Report final progress, then close the bar (a no-op on tqdm's side while disabled)."""
        _report_bar(self, force=True)
        super().close()


def _report_bar(bar: "_ReportingTqdm", force: bool = False) -> None:
    """Forward a tqdm bar's (n, total) to its captured callback, throttled by time."""
    if not bar._is_bytes:
        return
    now = time.monotonic()
    if not force and now - bar._last_report < _REPORT_INTERVAL_S:
        return
    bar._last_report = now
    if bar._callback is None:
        return
    try:
        bar._callback(int(bar.n), int(bar.total or 0))
    except Exception:
        _log.debug("Download progress callback raised", exc_info=True)


def _report_bytes(done: int, total: int) -> None:
    """Forward raw (done, total) bytes to the callback registered for the current thread."""
    callback: Optional[Callable[[int, int], None]] = getattr(_state, "callback", None)
    if callback is None:
        return
    try:
        callback(done, total)
    except Exception:
        _log.debug("Download progress callback raised", exc_info=True)


def _maybe_cancel(cancel_check: Optional[Callable[[], bool]]) -> None:
    """Raise DownloadCancelled when the caller's cancel flag has been set."""
    if cancel_check is not None and cancel_check():
        raise DownloadCancelled("Download cancelled")


def download_file(url: str, destination: str, size: int, sha256: str) -> None:
    """Fetch `url` into `destination`, which appears only once its size and SHA-256 are right.

    Reports bytes to the callback of the enclosing download_progress() block and stops at the next
    chunk once the enclosing cancellable() flag is set. What arrived is kept, so the next call goes
    on from there.
    """
    def is_whole(path: str) -> bool:
        with open(path, "rb") as fh:
            return os.path.getsize(path) == size and hashlib.file_digest(fh, "sha256").hexdigest() == sha256

    _download([url], destination, is_whole)


def download_archive(urls: Sequence[str], destination: str) -> None:
    """Fetch a zip archive from the first of `urls` that has it, like download_file(). The archive's
    own checksums show whether it is whole."""
    def is_whole(path: str) -> bool:
        try:
            with zipfile.ZipFile(path) as archive:
                return archive.testzip() is None
        except zipfile.BadZipFile:
            return False

    _download([url for url in urls if url.startswith("https://")], destination, is_whole)


def _download(urls: Sequence[str], destination: str, is_whole: Callable[[str], bool]) -> None:
    """Fetch a file from the first address that has it and publish it once `is_whole` agrees."""
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    part = f"{destination}.part"
    error: Exception = RuntimeError(f"{os.path.basename(destination)} has no download address.")
    for url in urls:
        try:
            continued = _fetch(url, part)
            if not is_whole(part) and continued:
                # The first part came from an older or damaged copy: begin again without it.
                os.unlink(part)
                _fetch(url, part)
            if is_whole(part):
                replace_file(part, destination)
                return
            os.unlink(part)
            error = RuntimeError(f"Downloaded {os.path.basename(destination)} is damaged; please try again.")
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as e:
            error = e
    raise error


def _fetch(url: str, part: str) -> bool:
    """Download `url` into `part` after the bytes that are there already, connecting again when the
    connection breaks. True when it continued bytes from an earlier call."""
    begun = os.path.getsize(part) if os.path.exists(part) else 0
    for attempt in range(1, _FETCH_TRIES + 1):
        try:
            _fetch_rest(url, part)
            return begun > 0
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as e:
            refused = isinstance(e, urllib.error.HTTPError) and e.code < 500
            if refused or attempt == _FETCH_TRIES:
                raise
            _log.warning("The download of %s broke off (attempt %d): %r", url, attempt, e)
            time.sleep(_FETCH_PAUSE_S * attempt)
    return begun > 0


def _fetch_rest(url: str, part: str) -> None:
    """One connection's worth of _fetch()."""
    done = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"User-Agent": "CC-Gen-Ultimate"}
    if done:
        headers["Range"] = f"bytes={done}-"
    try:
        response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=_TIMEOUT_S)
    except urllib.error.HTTPError as e:
        if e.code == _RANGE_NOT_SATISFIABLE and done:
            return  # nothing is left after the bytes that are here
        raise
    with response:
        if response.status != http.client.PARTIAL_CONTENT:
            done = 0  # the server sends the whole file
        total = done + int(response.headers.get("Content-Length") or 0)
        with open(part, "ab" if done else "wb") as output:
            while chunk := response.read(_FILE_CHUNK_SIZE):
                output.write(chunk)
                done += len(chunk)
                _report_bytes(done, total)
                _maybe_cancel(getattr(_state, "cancel_check", None))
    if done < total:
        raise ConnectionError(f"{url} stopped after {done} of {total} bytes.")


def retry_hf_load(load_fn: Callable[[], _T], attempts: int = _HF_RETRY_COUNT) -> _T:
    """Retry a Hugging Face Hub load a few times, since a cold download can race and fail once."""
    last_error: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return load_fn()
        except DownloadCancelled:
            raise
        except Exception as e:
            last_error = e
            _log.warning("Hugging Face model load attempt %d/%d failed: %r", attempt, attempts, e)
            if attempt < attempts:
                time.sleep(_HF_RETRY_BACKOFF_S * attempt)
    assert last_error is not None
    raise last_error


# (module, attribute, what stands in for it while a download reports its progress)
#
# huggingface_hub._snapshot_download binds tqdm to its own name at import time and passes it on
# explicitly (snapshot_download() is what faster-whisper fetches a Whisper model with), so replacing
# only huggingface_hub.utils.tqdm.tqdm would leave those downloads without progress and the UI
# showing "queued" for the whole transfer.
_REPLACED: tuple[tuple[str, str, Any], ...] = (
    ("faster_whisper.utils", "disabled_tqdm", _ReportingTqdm),
    ("huggingface_hub.utils.tqdm", "tqdm", _ReportingTqdm),
    ("huggingface_hub._snapshot_download", "hf_tqdm", _ReportingTqdm),
    ("huggingface_hub.constants", "DOWNLOAD_CHUNK_SIZE", _HF_DOWNLOAD_CHUNK_SIZE),
)


@contextmanager
def download_progress(callback: Optional[Callable[[int, int], None]]) -> Iterator[None]:
    """Route byte-level model-download progress to `callback` for the current thread.

    Replaces faster-whisper's silent tqdm and Hugging Face Hub's default tqdm and download chunk
    size, so any nested model download reports smooth progress instead of staying silent or
    jumping in a few large steps. A library that isn't loaded can't be downloading, so it is left
    alone and not loaded for this.
    """
    if callback is None:
        yield
        return
    # snapshot_download() loads its module on first use, which may come after this.
    importlib.import_module("huggingface_hub._snapshot_download")
    previous_callback = getattr(_state, "callback", None)
    _state.callback = callback
    originals: list[tuple[Any, str, Any]] = []
    for name, attribute, stand_in in _REPLACED:
        # From sys.modules: huggingface_hub.utils exports a class named like its tqdm submodule.
        module = sys.modules.get(name)
        if module is not None and hasattr(module, attribute):
            originals.append((module, attribute, getattr(module, attribute)))
            setattr(module, attribute, stand_in)
    try:
        yield
    finally:
        _state.callback = previous_callback
        for module, attribute, original in originals:
            setattr(module, attribute, original)


@contextmanager
def cancellable(cancel_check: Optional[Callable[[], bool]]) -> Iterator[None]:
    """Make `cancel_check` visible to every nested download_progress() call on this thread.

    Lets asset_registry's blocking download calls be interrupted at the next reported
    chunk (see _maybe_cancel) instead of only before they start.
    """
    if cancel_check is None:
        yield
        return
    previous = getattr(_state, "cancel_check", None)
    _state.cancel_check = cancel_check
    try:
        yield
    finally:
        _state.cancel_check = previous
