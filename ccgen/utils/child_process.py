# child_process.py - programs that run beside the app and never outlive it
#
# Windows leaves a program running when the one that started it is gone, and a speech server holds
# 2 GB of memory. So it goes into a job object that belongs to this process: Windows ends everything in
# it once this process has ended, whether it closed by itself, crashed, or was ended from outside.

import ctypes
import logging
import os
import socket
import subprocess
import sys
from ctypes import wintypes
from typing import IO, Any, Optional, Sequence

_log = logging.getLogger(__name__)

HOST = "127.0.0.1"
_EXTENDED_LIMITS = 9
_KILL_ON_CLOSE = 0x2000
_CREATE_NO_WINDOW = 0x08000000

_job: Any = None


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def start_beside(command: Sequence[str], output: IO[bytes], extra_env: Optional[dict[str, str]] = None) -> subprocess.Popen:
    """Start a program without a window that ends with this process. It writes what it says to `output`.

    Raises OSError when Windows can't start it.
    """
    env = {**os.environ, **(extra_env or {})}
    bundled = getattr(sys, "_MEIPASS", "")
    if bundled:
        # The installed app brings the C++ runtime such programs need; not every PC has it.
        env["PATH"] = os.pathsep.join((bundled, env.get("PATH", "")))
    process = subprocess.Popen(
        list(command), stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, env=env,
        cwd=os.path.dirname(command[0]) or None, creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if os.name == "nt":
        _tie(process)
    return process


def free_port() -> int:
    """A port of this PC that no program is using now."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def _tie(process: subprocess.Popen) -> None:
    """Put a started program into this process's job object."""
    global _job
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    if _job is None:
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_CLOSE
        job = kernel32.CreateJobObjectW(None, None)
        if not job or not kernel32.SetInformationJobObject(
            job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits),
        ):
            _log.warning("No job object for helper programs (error %d)", ctypes.get_last_error())
            return
        _job = job  # never closed: Windows closes it with this process, which ends what is in it
    if not kernel32.AssignProcessToJobObject(_job, int(process._handle)):  # type: ignore[attr-defined]
        _log.warning("A helper program isn't tied to this process (error %d)", ctypes.get_last_error())


__all__ = ["HOST", "free_port", "start_beside"]
