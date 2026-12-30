# system - everything the app asks of the operating system, with a Windows and a Linux side
#
# The rest of the code calls these names and doesn't look at the platform itself:
#   folders:   settings_folder, local_folder
#   programs:  start_tied, restore_environment, hold_app_marks, release_app_marks
#   power:     keep_awake
# windows.py and linux.py define the same names; both use the standard library only, as the command line
# does. What needs Qt is in desktop.py, and the channel between two launches in channel.py.

from __future__ import annotations

import sys

if sys.platform == "win32":
    from ccgen.system.windows import (hold_app_marks, keep_awake, local_folder, release_app_marks,
                                      restore_environment, settings_folder, start_tied)
else:
    from ccgen.system.linux import (hold_app_marks, keep_awake, local_folder, release_app_marks,
                                    restore_environment, settings_folder, start_tied)

ON_WINDOWS = sys.platform == "win32"
# How messages name the system.
SYSTEM_NAME = "Windows" if ON_WINDOWS else "Linux"
# What the name of a program ends in.
PROGRAM_ENDING = ".exe" if ON_WINDOWS else ""
# Where a program looks for libraries besides its own folder.
LIBRARY_PATH = "PATH" if ON_WINDOWS else "LD_LIBRARY_PATH"

__all__ = ["LIBRARY_PATH", "ON_WINDOWS", "PROGRAM_ENDING", "SYSTEM_NAME", "hold_app_marks", "keep_awake",
           "local_folder", "release_app_marks", "restore_environment", "settings_folder", "start_tied"]
