# desktop_windows.py - the Windows side of ccgen.system.desktop

from __future__ import annotations

import ctypes
import os
import sys
import winreg
from collections.abc import Callable
from ctypes import wintypes

assert sys.platform == "win32"  # tells pyright whose code this is

from ccgen.system.windows import api

# SystemParametersInfoW: whether Windows animates (Settings > Accessibility > Visual effects >
# Animation effects).
_SPI_GETCLIENTAREAANIMATION = 0x1042

# "Show in folder" goes through the shell. Starting explorer.exe by name would let Windows find an
# explorer.exe in the app's folder or the current folder first, and "/select," breaks on commas.
_shell32 = ctypes.WinDLL("shell32")
_SystemParametersInfoW = api(ctypes.WinDLL("user32"), "SystemParametersInfoW", wintypes.BOOL, wintypes.UINT, wintypes.UINT,
                             ctypes.c_void_p, wintypes.UINT)
_ILCreateFromPathW = api(_shell32, "ILCreateFromPathW", ctypes.c_void_p, wintypes.LPCWSTR)
_ILFree = api(_shell32, "ILFree", None, ctypes.c_void_p)
# Raises OSError for a failure code.
_SHOpenFolderAndSelectItems = api(_shell32, "SHOpenFolderAndSelectItems", ctypes.HRESULT, ctypes.c_void_p, wintypes.UINT,
                                  ctypes.c_void_p, wintypes.DWORD)


def prepare_app() -> None:
    """Nothing: Windows' windows are ready as they are."""


def show_in_folder(path: str) -> None:
    """Open File Explorer at the file's folder with the file selected (Qt has initialised COM already)."""
    item = _ILCreateFromPathW(os.path.abspath(path))
    if not item:
        raise OSError(f"File Explorer can't find {path}")
    try:
        _SHOpenFolderAndSelectItems(item, 0, None, 0)
    finally:
        _ILFree(item)


def system_theme() -> str:
    """Windows' light or dark mode for apps; light, its default, on the editions without one."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if value == 1 else "dark"
    except OSError:
        return "light"


def animations_on() -> bool:
    """False while Windows' Animation effects setting is off; the app's controls then don't move."""
    enabled = wintypes.BOOL(True)
    return not _SystemParametersInfoW(_SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0) or bool(enabled.value)


class QuitSignals:
    """Windows tells a window that the user signs out; there is no signal to wait for."""

    def __init__(self, quit_app: Callable[[], None]) -> None:  # noqa: ARG002
        pass

    def close(self) -> None:
        pass
