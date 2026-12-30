# windows.py - the Windows side of ccgen.system (ctypes and the standard library only)

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from collections.abc import Sequence
from ctypes import wintypes
from typing import Any

assert sys.platform == "win32"  # tells pyright whose code this is

# Inno Setup's AppMutex (AppMutexes in installer/ccgenultimate_*_installer.iss) asks the user to close the
# app before files are replaced, and an update's silent installer waits for them to go. Every running copy
# opens the same two, so they exist while any copy is open.
APP_MUTEXES = ("CCGenUltimateAppMutex", "Global\\CCGenUltimateAppMutex")
# Everyone may wait on them (SYNCHRONIZE) and nothing more, so Setup sees them from any account and
# another copy in another session can open the Global one.
_APP_MUTEX_SDDL = "D:(A;;0x00100000;;;WD)"
_SDDL_REVISION_1 = 1
_SYNCHRONIZE = 0x00100000
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001
_EXTENDED_LIMITS = 9
_KILL_ON_CLOSE = 0x2000

_log = logging.getLogger(__name__)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)


def api(dll: ctypes.WinDLL, name: str, restype: Any, *argtypes: Any) -> Any:
    """A function of dll with its result and argument types declared."""
    function = getattr(dll, name)
    function.restype = restype
    function.argtypes = argtypes
    return function


class _SecurityAttributes(ctypes.Structure):
    """SECURITY_ATTRIBUTES for CreateMutexExW."""

    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", wintypes.LPVOID),
                ("bInheritHandle", wintypes.BOOL)]


class _BasicLimits(ctypes.Structure):
    """JOBOBJECT_BASIC_LIMIT_INFORMATION."""

    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION."""

    _fields_ = [
        ("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_CloseHandle = api(_kernel32, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
_LocalFree = api(_kernel32, "LocalFree", wintypes.HLOCAL, wintypes.HLOCAL)
_CreateMutexExW = api(_kernel32, "CreateMutexExW", wintypes.HANDLE,
                      wintypes.LPVOID, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD)
_ConvertSddl = api(_advapi32, "ConvertStringSecurityDescriptorToSecurityDescriptorW", wintypes.BOOL,
                   wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID), ctypes.POINTER(wintypes.ULONG))
_SetThreadExecutionState = api(_kernel32, "SetThreadExecutionState", ctypes.c_uint, ctypes.c_uint)
_CreateJobObjectW = api(_kernel32, "CreateJobObjectW", wintypes.HANDLE, wintypes.LPVOID, wintypes.LPCWSTR)
_SetInformationJobObject = api(_kernel32, "SetInformationJobObject", wintypes.BOOL,
                               wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
_AssignProcessToJobObject = api(_kernel32, "AssignProcessToJobObject", wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE)


def last_error() -> OSError:
    """The error of the Windows call that just failed."""
    return ctypes.WinError(ctypes.get_last_error())


# ── Folders ───────────────────────────────────────────────────────────

def settings_folder(app: str) -> str:
    """The app's folder in %APPDATA%, for small files that may roam with the profile."""
    return os.path.join(os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming"), app)


def local_folder(app: str) -> str:
    """The app's folder in %LOCALAPPDATA%, for what is large or belongs to this PC."""
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local"), app)


# ── Programs ──────────────────────────────────────────────────────────

def restore_environment() -> None:
    """Nothing to restore: starting this app changes nothing that another program minds."""


# Holds the programs of start_tied. Never closed: Windows closes it with this process, which ends them.
_job: Any = None


def start_tied(command: Sequence[str], **options: Any) -> subprocess.Popen:
    """Start a program without a window that ends when this process does, however that happens.

    Windows leaves a program running when the one that started it is gone, so it goes into a job object
    of this process, which ends everything in it. `options` are Popen's; raises OSError when it can't start.
    """
    process = subprocess.Popen(list(command), creationflags=subprocess.CREATE_NO_WINDOW, **options)
    job = _own_job()
    if job and not _AssignProcessToJobObject(job, int(process._handle)):  # type: ignore[attr-defined]
        _log.warning("A helper program isn't tied to this process: %s", last_error())
    return process


def _own_job() -> Any:
    global _job
    if _job is None:
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_CLOSE
        job = _CreateJobObjectW(None, None)
        if not job or not _SetInformationJobObject(job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)):
            _log.warning("No job object for helper programs: %s", last_error())
            return None
        _job = job
    return _job


# Handles of APP_MUTEXES, open until release_app_marks() or the process exits.
_app_mutexes: list[int] = []


def hold_app_marks() -> None:
    """Create the mutexes the installers check and keep them.

    Creating the Global one can be refused in some sessions; the installers then see the other one.
    """
    descriptor = wintypes.LPVOID()
    if not _ConvertSddl(_APP_MUTEX_SDDL, _SDDL_REVISION_1, ctypes.byref(descriptor), None):
        _log.warning("Could not build the installer mutex access rules: %s", last_error())
    attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, False)
    security = ctypes.cast(ctypes.pointer(attributes), wintypes.LPVOID) if descriptor else None
    try:
        for name in APP_MUTEXES:
            # Asking only for SYNCHRONIZE (what the access rules grant) also opens one another copy made.
            handle = _CreateMutexExW(security, name, 0, _SYNCHRONIZE)
            if handle:
                _app_mutexes.append(handle)
            else:
                _log.warning("Could not create the mutex %s: %s", name, last_error())
    finally:
        if descriptor:
            _LocalFree(descriptor)


def release_app_marks() -> None:
    """Let go of the mutexes early: an update's installer waits for them as the app exits."""
    while _app_mutexes:
        _CloseHandle(_app_mutexes.pop())


# ── Power ─────────────────────────────────────────────────────────────

def keep_awake(on: bool) -> None:
    """Stop Windows from sleeping on its own, or let it again. The thread that asks must live on."""
    _SetThreadExecutionState(_ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if on else 0))
