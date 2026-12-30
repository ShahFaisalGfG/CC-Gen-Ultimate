# power.py - keep the PC awake while files are processed (the screen can still turn off)

from collections.abc import Iterator
from contextlib import contextmanager

from ccgen.system import keep_awake


@contextmanager
def awake() -> Iterator[None]:
    """Keep the PC awake while the block runs."""
    keep_awake(True)
    try:
        yield
    finally:
        keep_awake(False)


__all__ = ["awake", "keep_awake"]
