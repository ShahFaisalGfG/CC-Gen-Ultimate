# desktop.py - what the app's window asks of the desktop, with a Windows and a Linux side
#
#   prepare_app()          once the app object is made: what its windows need
#   show_in_folder(path)   the file manager, with the file selected; OSError when it can't
#   system_theme()         "light" or "dark"
#   animations_on()        False when the user turned animations off
#   dialog_arguments()     what the app object needs on Linux to open the desktop's own file dialogs
#   desktop_notices(parent)  the desktop's own notifications; None on Windows, where the app shows its card
#   QuitSignals(quit)      closes the app the usual way when the system asks it to end
# Unlike the rest of the package, these may use Qt: only the window needs them.

from __future__ import annotations

import sys
from typing import Any

from PySide6.QtCore import QCoreApplication, QObject

from ccgen.config.defaults import AppInfo
from ccgen.utils.helpers import resource_path

if sys.platform == "win32":
    from ccgen.system.desktop_windows import QuitSignals, animations_on, prepare_app, show_in_folder, system_theme

    def dialog_arguments() -> list[str]:
        return []
else:
    from ccgen.system.desktop_linux import QuitSignals, animations_on, prepare_app, show_in_folder, system_theme
    from ccgen.system.dialogs_linux import dialog_arguments
    from ccgen.system.notices_linux import DesktopNotices

__all__ = ["QuitSignals", "animations_on", "desktop_notices", "dialog_arguments", "prepare_app", "show_in_folder",
           "system_theme"]


def desktop_notices(parent: QObject) -> Any:
    if sys.platform == "win32":
        return None
    notices = DesktopNotices(AppInfo.APP_NAME, "ccgen",
                             resource_path("ccgen/assets/icons/Square44x44Logo.targetsize-256.png"), parent)
    app = QCoreApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(notices.stop)
    return notices
