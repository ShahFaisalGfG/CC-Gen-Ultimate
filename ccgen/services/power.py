# power.py - keep the PC awake while files are processed (the screen can still turn off)

import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager

_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


def keep_awake(on: bool) -> None:
    """Stop Windows from sleeping on its own, or let it again. The thread that asks must live on."""
    if sys.platform != "win32":
        return
    flags = _ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if on else 0)
    ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flags))


@contextmanager
def awake() -> Iterator[None]:
    """Keep the PC awake while the block runs."""
    keep_awake(True)
    try:
        yield
    finally:
        keep_awake(False)
