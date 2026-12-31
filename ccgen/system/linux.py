# linux.py - the Linux side of ccgen.system (the standard library only)

from __future__ import annotations

import errno
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

assert sys.platform != "win32"  # tells pyright whose code this is

_PRIVATE = 0o700
_RUNTIME = "CC-Gen-Ultimate"

_log = logging.getLogger(__name__)


# ── Folders ───────────────────────────────────────────────────────────

def private_folder(folder: str) -> str:
    """Make a folder closed to other accounts, or close the one that is there."""
    os.makedirs(folder, mode=_PRIVATE, exist_ok=True)
    if stat.S_IMODE(os.stat(folder).st_mode) & 0o077:
        os.chmod(folder, _PRIVATE)
    return folder


def xdg_folder(variable: str, *default: str) -> str:
    """One of the desktop's standard folders; a relative path in the variable is ignored, as its rules say."""
    value = os.environ.get(variable, "")
    return value if os.path.isabs(value) else os.path.join(os.path.expanduser("~"), *default)


def settings_folder(app: str) -> str:
    """The app's folder in ~/.config."""
    return os.path.join(xdg_folder("XDG_CONFIG_HOME", ".config"), app)


def local_folder(app: str) -> str:
    """The app's folder in ~/.local/share, for projects, voices, and models."""
    return os.path.join(xdg_folder("XDG_DATA_HOME", ".local", "share"), app)


def runtime_folder() -> str:
    """This user's folder for what lives only while the PC is on: the window's socket and locks."""
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if os.path.isabs(base) and os.path.isdir(base) and os.stat(base).st_uid == os.geteuid():
        return private_folder(os.path.join(base, _RUNTIME))
    folder = os.path.join(tempfile.gettempdir(), f"{_RUNTIME}-{os.geteuid()}")
    try:
        os.mkdir(folder, _PRIVATE)
    except FileExistsError:
        about = os.lstat(folder)
        # Anyone can make a folder of this name in /tmp.
        if not stat.S_ISDIR(about.st_mode) or about.st_uid != os.geteuid() or about.st_mode & 0o077:
            raise PermissionError(errno.EACCES, "the folder belongs to someone else", folder) from None
    return folder


# ── Programs ──────────────────────────────────────────────────────────

# What this app's packages set for its own window, and what names its AppImage.
_OWN_VARIABLES = ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "APPDIR", "APPIMAGE", "ARGV0", "OWD")
_LIBRARY_VARIABLES = ("LD_LIBRARY_PATH", "LD_PRELOAD")


def restore_environment() -> None:
    """At the start of a built program: take out where it found its own libraries, which every program it
    starts would look in too (PyInstaller keeps the user's own value beside it). The app itself, which runs
    once more for the engines, has to look there again: the last variable tells PyInstaller to set it up anew."""
    if not getattr(sys, "frozen", False):
        return
    for name in _LIBRARY_VARIABLES:
        os.environ.pop(name, None)
        original = os.environ.pop(f"{name}_ORIG", None)
        if original:
            os.environ[name] = original
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"


def program_environment() -> dict[str, str]:
    """The environment for a program of the system, without what is set for this app only."""
    built = getattr(sys, "frozen", False)
    return {name: value for name, value in os.environ.items() if not built or name not in _OWN_VARIABLES}


def start_program(command: Sequence[str]) -> None:
    """Start a program that lives on without this one."""
    program = subprocess.Popen(list(command), env=program_environment(), start_new_session=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=program.wait, name="started-program", daemon=True).start()


# Starts every tied program: Linux ends them when the thread that started them ends, and this one lives as
# long as the process does.
_starter = ThreadPoolExecutor(max_workers=1, thread_name_prefix="start-tied")
# Becomes the program, unless the process that started it ($1) went before setpriv could ask to end with it.
_IF_STILL_WANTED = '[ "$PPID" = "$1" ] || exit 1; shift; exec "$@"'


def start_tied(command: Sequence[str], **options: Any) -> subprocess.Popen:
    """Start a program that ends when this process does, however that happens.

    setpriv, a part of every distribution's util-linux, asks the kernel for that and then becomes the
    program. `options` are Popen's; raises OSError when it can't start.
    """
    helper = shutil.which("setpriv")
    if helper is None:
        _log.warning("setpriv isn't installed, so a helper program could outlive the app")
        return subprocess.Popen(list(command), **options)
    # setpriv would start and then fail; the caller hears about a missing program at once.
    if not os.access(command[0], os.X_OK):
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), command[0])
    tied = [helper, "--pdeathsig", "KILL", "--", "/bin/sh", "-c", _IF_STILL_WANTED, "sh", str(os.getpid()), *command]
    return _starter.submit(subprocess.Popen, tied, **options).result()


def hold_app_marks() -> None:
    """Nothing to hold: no installer on Linux waits for the app to close."""


def release_app_marks() -> None:
    """Nothing was held."""


# ── Power ─────────────────────────────────────────────────────────────

class _Inhibitor:
    """Holds sleep back while it is on: systemd-inhibit does so as long as the program it runs, which here
    ends with this process's end of a pipe, however this process ends."""

    _OPTIONS = ("--what=idle:sleep", "--mode=block", "--who=CC-Gen-Ultimate", "--why=Files are being processed")

    def __init__(self) -> None:
        self._program: subprocess.Popen | None = None

    def take(self) -> None:
        helper = shutil.which("systemd-inhibit")
        if self._program is None and helper is not None:
            try:
                self._program = subprocess.Popen([helper, *self._OPTIONS, "cat"], env=program_environment(),
                                                 start_new_session=True, stdin=subprocess.PIPE,
                                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as error:
                _log.warning("Sleep can't be held back: %s", error)

    def release(self) -> None:
        program, self._program = self._program, None
        if program is not None:
            if program.stdin is not None:
                program.stdin.close()
            threading.Thread(target=program.wait, name="inhibitor", daemon=True).start()


_processing = _Inhibitor()


def keep_awake(on: bool) -> None:
    """Stop the PC from sleeping, or let it again."""
    if on:
        _processing.take()
    else:
        _processing.release()
