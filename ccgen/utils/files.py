# files.py - safe file writing and fingerprints for the app's own data
#
# The window and the engines are two processes that read and write the same small files. Windows
# refuses to replace a file, or to open one, in the instant the other process has it, so both are
# tried again for a moment. Standard library only.

import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator, TypeVar

if os.name == "nt":
    import msvcrt
else:
    import fcntl

_T = TypeVar("_T")
# Every file or folder that is only there while something is written starts with this.
WORK_PREFIX = ".ccgen-"
# Together about half a second.
_TRIES = 25
_PAUSE_S = 0.02
_LOCK_POLL_S = 0.25


def replace_file(source: str, target: str) -> None:
    """Move `source` over `target`, waiting a moment for a process that is reading it."""
    _patiently(lambda: os.replace(source, target))


@contextmanager
def replacing(path: str) -> Iterator[str]:
    """A temporary path beside `path` that takes its place once the block finishes.

    A failed or interrupted write leaves the old file as it was and nothing half-written behind.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, pending = tempfile.mkstemp(prefix=WORK_PREFIX, suffix=os.path.splitext(path)[1], dir=directory)
    os.close(fd)
    try:
        yield pending
        replace_file(pending, path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


@contextmanager
def held(path: str, patience: float = 0.0) -> Iterator[bool]:
    """Hold a file until the block ends; yields False when someone else still holds it after
    `patience` seconds.

    The system lets go of the file when its holder ends, however that happens, so a crash never
    leaves one held. That can take it a few seconds when the holder used a lot of memory.
    """
    fd = os.open(path, os.O_RDWR | os.O_CREAT)
    try:
        deadline = time.monotonic() + patience
        while not (mine := _lock(fd)) and time.monotonic() < deadline:
            time.sleep(_LOCK_POLL_S)
        yield mine
    finally:
        os.close(fd)


def _lock(fd: int) -> bool:
    """Try to lock an open file for this process alone."""
    try:
        if os.name == "nt":
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def write_json(path: str, data: Any) -> None:
    """Write `data` as JSON, replacing the file only once it is complete."""
    with replacing(path) as pending, open(pending, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def read_json(path: str) -> Any:
    """The JSON in a file. Raises OSError or ValueError when it can't be read."""
    with _patiently(lambda: open(path, encoding="utf-8")) as fh:
        return json.load(fh)


def digest(*parts: Any) -> str:
    """A short fingerprint of plain values: the same values always give the same one."""
    text = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def file_stamp(path: str) -> list[Any]:
    """What tells one version of a file from another without reading it: path, size, and date."""
    info = os.stat(path)
    return [os.path.normcase(os.path.abspath(path)), info.st_size, info.st_mtime_ns]


def _patiently(action: Callable[[], _T]) -> _T:
    """Run a file operation, again for a moment while Windows says another process has the file."""
    for _ in range(_TRIES - 1):
        try:
            return action()
        except PermissionError:
            time.sleep(_PAUSE_S)
    return action()
