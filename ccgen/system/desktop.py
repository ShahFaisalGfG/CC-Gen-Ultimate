# desktop.py - what the app's window asks of the desktop, with a Windows and a Linux side
#
#   prepare_app()          once the app object is made: what its windows need
#   show_in_folder(path)   the file manager, with the file selected; OSError when it can't
#   system_theme()         "light" or "dark"
#   animations_on()        False when the user turned animations off
#   QuitSignals(quit)      closes the app the usual way when the system asks it to end
# Unlike the rest of the package, these may use Qt: only the window needs them.

from __future__ import annotations

import sys

if sys.platform == "win32":
    from ccgen.system.desktop_windows import QuitSignals, animations_on, prepare_app, show_in_folder, system_theme
else:
    from ccgen.system.desktop_linux import QuitSignals, animations_on, prepare_app, show_in_folder, system_theme

__all__ = ["QuitSignals", "animations_on", "prepare_app", "show_in_folder", "system_theme"]
