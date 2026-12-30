# child_process.py - programs that run beside the app and never outlive it
#
# A speech server holds 2 GB of memory, so it must go when the process that started it does, whether that
# closed by itself, crashed, or was ended from outside. How is the system's own (start_tied).

import os
import socket
import subprocess
import sys
from typing import IO, Optional, Sequence

from ccgen.system import LIBRARY_PATH, start_tied

HOST = "127.0.0.1"


def start_beside(command: Sequence[str], output: IO[bytes], extra_env: Optional[dict[str, str]] = None) -> subprocess.Popen:
    """Start a program without a window that ends with this process. It writes what it says to `output`.

    Raises OSError when it can't start.
    """
    env = {**os.environ, **(extra_env or {})}
    bundled = getattr(sys, "_MEIPASS", "")
    if bundled:
        # The installed app brings the libraries such programs need; not every PC has them.
        env[LIBRARY_PATH] = os.pathsep.join(filter(None, (bundled, env.get(LIBRARY_PATH, ""))))
    return start_tied(command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, env=env,
                      cwd=os.path.dirname(command[0]) or None)


def free_port() -> int:
    """A port of this PC that no program is using now."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


__all__ = ["HOST", "free_port", "start_beside"]
