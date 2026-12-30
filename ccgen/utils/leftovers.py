# leftovers.py - work files that an ended run left beside the user's own files
#
# A dub's work files can be as large as the film, and they sit beside the finished file so the last
# step is a rename. A run removes its own, but a crash or a power cut can't. So each one is noted in
# the app's data folder while it is in use, and the next start, of the window or of a command, deletes what the notes of ended
# processes name. Nothing is searched for: only a noted path with the work files' own prefix is deleted.

import logging
import os
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psutil

from ccgen.utils.app_dirs import work_notes_dir
from ccgen.utils.files import WORK_PREFIX, read_json, write_json

_log = logging.getLogger(__name__)


@contextmanager
def noted(path: str) -> Iterator[str]:
    """Remember a work file or folder until the block ends, so a later start can delete it."""
    note = os.path.join(work_notes_dir(), f"{uuid.uuid4().hex}.json")
    try:
        write_json(note, {"path": os.path.abspath(path), "process": os.getpid()})
    except OSError as error:
        _log.warning("A work file couldn't be noted; a crash would leave it behind: %r", error)
    try:
        yield path
    finally:
        _unlink(note)


def clear_leftovers() -> int:
    """Delete the work files of processes that have ended; returns how many there were."""
    folder = work_notes_dir()
    cleared = 0
    for name in os.listdir(folder) if os.path.isdir(folder) else ():
        note = os.path.join(folder, name)
        try:
            entry = read_json(note)
            path, process = str(entry["path"]), int(entry["process"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            _log.warning("A note about work files couldn't be read: %r", error)
            _unlink(note)
            continue
        if _still_runs(process, note) or not os.path.exists(Path(path).anchor):
            continue  # in use, or on a drive that isn't connected now
        if os.path.basename(path).startswith(WORK_PREFIX) and os.path.lexists(path):
            if not _delete(path):
                continue  # still open somewhere; the next start tries again
            cleared += 1
        _unlink(note)
    if cleared:
        _log.info("Deleted the work files of %d interrupted runs", cleared)
    return cleared


def _still_runs(process: int, note: str) -> bool:
    """True while the process that wrote `note` runs. A process that began later only has its number."""
    try:
        writer = psutil.Process(process)
        if writer.create_time() > os.path.getmtime(note) + 1.0:
            return False
        # Windows lists an ended process for as long as another one (here the window, whose engines
        # crashed) holds on to it. Asking what it is doing fails for one that has ended.
        return writer.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, OSError):
        return False
    except psutil.AccessDenied:
        return True


def _delete(path: str) -> bool:
    """Delete a file or folder. False when something still has it open."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)
    except OSError as error:
        _log.warning("An interrupted run's work files couldn't be deleted: %r", error)
        return False
    return True


def _unlink(note: str) -> None:
    try:
        os.unlink(note)
    except FileNotFoundError:
        pass  # it was never written
    except OSError as error:
        _log.info("A note about work files was left: %r", error)
