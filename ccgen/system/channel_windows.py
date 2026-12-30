# channel_windows.py - the Windows side of ccgen.system.channel: a named pipe of this sign-in session

from __future__ import annotations

import ctypes
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes

assert sys.platform == "win32"  # tells pyright whose code this is

from ccgen.system.windows import api, last_error

_TOKEN_QUERY = 0x0008
_TOKEN_USER = 1
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_WAIT_OBJECT_0 = 0x0
_WAIT_ABANDONED = 0x80
_ASFW_ANY = 0xFFFFFFFF

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

_GetCurrentProcess = api(_kernel32, "GetCurrentProcess", wintypes.HANDLE)
_GetCurrentProcessId = api(_kernel32, "GetCurrentProcessId", wintypes.DWORD)
_ProcessIdToSessionId = api(_kernel32, "ProcessIdToSessionId", wintypes.BOOL,
                            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
_OpenProcess = api(_kernel32, "OpenProcess", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_CloseHandle = api(_kernel32, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
_LocalFree = api(_kernel32, "LocalFree", wintypes.HLOCAL, wintypes.HLOCAL)
_GetNamedPipeServerProcessId = api(_kernel32, "GetNamedPipeServerProcessId", wintypes.BOOL,
                                   wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG))
_PeekNamedPipe = api(_kernel32, "PeekNamedPipe", wintypes.BOOL, wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                     wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID)
_CreateMutexW = api(_kernel32, "CreateMutexW", wintypes.HANDLE, wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
_WaitForSingleObject = api(_kernel32, "WaitForSingleObject", wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD)
_ReleaseMutex = api(_kernel32, "ReleaseMutex", wintypes.BOOL, wintypes.HANDLE)
_OpenProcessToken = api(_advapi32, "OpenProcessToken", wintypes.BOOL,
                        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
_GetTokenInformation = api(_advapi32, "GetTokenInformation", wintypes.BOOL, wintypes.HANDLE, ctypes.c_int,
                           wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
_ConvertSidToStringSidW = api(_advapi32, "ConvertSidToStringSidW", wintypes.BOOL,
                              wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR))
_AllowSetForegroundWindow = api(_user32, "AllowSetForegroundWindow", wintypes.BOOL, wintypes.DWORD)


def address(prefix: str) -> str:
    """The pipe of this account's window in this Windows session."""
    return f"{prefix}-{_account_name()}-{_session_id()}"


def _account_name() -> str:
    try:
        return own_account()
    except OSError:
        return os.environ.get("USERNAME", "user")


def own_account() -> str:
    """The SID of the account this process runs as; raises OSError when it can't be read."""
    return _process_sid(_GetCurrentProcess())


def _session_id() -> int:
    """This process's Windows session id (0 if it can't be read)."""
    session = wintypes.DWORD()
    return session.value if _ProcessIdToSessionId(_GetCurrentProcessId(), ctypes.byref(session)) else 0


def peer_account(handle: int) -> str:
    """The SID of the account whose process serves a pipe, or "" if unknown."""
    pid = wintypes.ULONG()
    if not _GetNamedPipeServerProcessId(handle, ctypes.byref(pid)):
        return ""
    process = _OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not process:
        return ""
    try:
        return _process_sid(process)
    except OSError:
        return ""
    finally:
        _CloseHandle(process)


def peer_waits(handle: int) -> bool:
    """True while the other end, whose data has all been read, is still connected."""
    return bool(_PeekNamedPipe(handle, None, 0, None, None, None))


def _process_sid(process: int) -> str:
    """The string SID ("S-1-5-21-...") of the account a process runs as; raises OSError on failure."""
    token = wintypes.HANDLE()
    if not _OpenProcessToken(process, _TOKEN_QUERY, ctypes.byref(token)):
        raise last_error()
    try:
        size = wintypes.DWORD()
        _GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not _GetTokenInformation(token, _TOKEN_USER, buffer, size, ctypes.byref(size)):
            raise last_error()
        sid = ctypes.cast(buffer, ctypes.POINTER(wintypes.LPVOID))[0]  # TOKEN_USER starts with the SID pointer
        text = wintypes.LPWSTR()
        if not _ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise last_error()
        try:
            return text.value or ""
        finally:
            _LocalFree(ctypes.cast(text, wintypes.HLOCAL))
    finally:
        _CloseHandle(token)


@contextmanager
def alone(name: str, timeout_ms: int) -> Iterator[bool]:
    """Hold a name nobody else of this user holds meanwhile, waiting for whoever has it; False when the wait
    was too long."""
    handle = _CreateMutexW(None, False, f"Local\\{name}-{_account_name()}")
    owned = bool(handle) and _WaitForSingleObject(handle, timeout_ms) in (_WAIT_OBJECT_0, _WAIT_ABANDONED)
    try:
        yield owned
    finally:
        if owned:
            _ReleaseMutex(handle)
        if handle:
            _CloseHandle(handle)


def clear_address(_name: str) -> None:
    """A pipe goes with the process that served it."""


def may_come_forward() -> None:
    """Let another window of the app come to the front: Windows allows it only with the leave of the one
    the user is in."""
    _AllowSetForegroundWindow(_ASFW_ANY)
