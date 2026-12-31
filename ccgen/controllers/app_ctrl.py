# app_ctrl.py - main window controller (theme and the system's animation setting, app info, desktop
# shell actions, logs, taskbar, notifications)

import logging
import os
from typing import Optional

from PySide6.QtCore import Property, QObject, QPoint, QRect, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QWindow

from ccgen.config.defaults import AppInfo, UpdateInfo
from ccgen.core.errors import missing_file_message
from ccgen.services.power import keep_awake
from ccgen.services.taskbar import ERROR, INDETERMINATE, NORMAL, PAUSED, TaskbarProgress
from ccgen.system.desktop import animations_on, desktop_notices, show_in_folder, system_theme
from ccgen.utils.helpers import to_local_path
from ccgen.utils.logging import clear_logs, get_log_file, get_logs_dir
from ccgen.utils.settings import load_settings, save_settings

_log = logging.getLogger(__name__)

# setTaskbarProgress's states, as the taskbar button shows them; "none" clears the button.
_TASKBAR_STATES = {"normal": NORMAL, "paused": PAUSED, "error": ERROR, "indeterminate": INDETERMINATE}


class AppController(QObject):
    """Exposes theme, app metadata, desktop shell actions, taskbar progress, and notifications to QML."""

    themeChanged = Signal(str)
    animationsChanged = Signal()
    # A one-off message for the main window's toast ("movie_ur.srt isn't there any more...").
    notice = Signal(str)
    # What a launch named: a goal shown on Home ("" for none), or "workflow" for the Workflow page.
    openTab = Signal(str)
    # A desktop notification (heading, text) for the window's NotificationCard: a long run ended
    # while the app was in the background.
    notification = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._preference = str(load_settings().get("ui", {}).get("theme", "system"))
        self._theme = self._resolve(self._preference)
        self._animations = animations_on()
        self._desktop_notices = desktop_notices(self)
        self._window: Optional[QWindow] = None
        self._taskbar: Optional[TaskbarProgress] = None

    # ── Properties ───────────────────────────────────────────────────────────

    @Property(str, notify=themeChanged)
    def currentTheme(self) -> str:
        """Resolved theme name: 'light' or 'dark'."""
        return self._theme

    @Property(bool, notify=animationsChanged)
    def animations(self) -> bool:
        """False while the system's animations are turned off (Theme.motion follows it)."""
        return self._animations

    @Property(QObject, constant=True)
    def desktopNotices(self) -> QObject | None:
        """The desktop's own notifications, which NotificationCard.qml uses on Linux; None on Windows."""
        return self._desktop_notices

    @Property(str, constant=True)
    def appName(self) -> str:
        """Application display name."""
        return AppInfo.APP_NAME

    @Property(str, constant=True)
    def appVersion(self) -> str:
        """Application version string."""
        return AppInfo.APP_VERSION

    @Property(str, constant=True)
    def appDescription(self) -> str:
        """Short application description."""
        return AppInfo.APP_DESCRIPTION

    @Property(str, constant=True)
    def appAuthor(self) -> str:
        """Application author."""
        return AppInfo.APP_AUTHOR

    @Property(str, constant=True)
    def privacyUrl(self) -> str:
        """The privacy policy on the project's site."""
        return UpdateInfo.PRIVACY_URL

    @Property(str, constant=True)
    def licensesUrl(self) -> str:
        """The licences of the app and the software it includes."""
        return UpdateInfo.LICENSES_URL

    @Property(str, constant=True)
    def issuesUrl(self) -> str:
        """Where to report a problem."""
        return UpdateInfo.ISSUES_URL

    # ── Theme ────────────────────────────────────────────────────────────────

    @Slot()
    def detectTheme(self) -> None:
        """Follow the system's light/dark switch while the theme preference is 'system', and its animation
        setting (read again when a window regains focus)."""
        self._set_theme(self._resolve(self._preference))
        animations = animations_on()
        if animations != self._animations:
            self._animations = animations
            self.animationsChanged.emit()

    @Slot(str)
    def applyTheme(self, theme: str) -> None:
        """Apply and persist a theme choice ('system', 'light', 'dark')."""
        self._preference = theme
        self._set_theme(self._resolve(theme))
        settings = load_settings()
        settings.setdefault("ui", {})["theme"] = theme
        save_settings(settings)

    # ── Windows ──────────────────────────────────────────────────────────────

    @Slot(int, int, result=QRect)
    def availableGeometry(self, x: int, y: int) -> QRect:
        """The area windows may use (without the taskbar) on the screen at (x, y), else the primary screen.

        AppWindow centres, fits, and maximizes each window within it.
        """
        screen = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def attach_window(self, window: QWindow) -> None:
        """Use this main window for taskbar progress and bring_to_front()."""
        self._window = window
        if self._taskbar is None:
            self._taskbar = TaskbarProgress()
        self._taskbar.attach(int(window.winId()))

    def bring_to_front(self) -> None:
        """Show the main window in front, restoring it when minimized (a later launch)."""
        window = self._window
        if window is None:
            return
        states = window.windowStates()
        if states & Qt.WindowState.WindowMinimized:
            window.setWindowStates(states & ~Qt.WindowState.WindowMinimized)
        window.show()
        window.raise_()
        window.requestActivate()

    def shutdown(self) -> None:
        """Clear the taskbar button (on exit)."""
        if self._taskbar is not None:
            self._taskbar.close()
            self._taskbar = None

    @Slot(float, str)
    def setTaskbarProgress(self, fraction: float, state: str) -> None:
        """Show a run's progress (0..1) on the taskbar button.

        `state` is "normal", "paused", "error", "indeterminate" (fraction ignored), or "none" to clear it.
        """
        if self._taskbar is None:
            return
        if state == "none":
            self._taskbar.update(None)
            return
        flag = _TASKBAR_STATES.get(state)
        if flag is None:
            _log.warning("Unknown taskbar progress state %r", state)
            return
        self._taskbar.update(fraction, flag)

    @Slot(bool)
    def setKeepAwake(self, on: bool) -> None:
        """Keep the PC from sleeping on its own while files are processed."""
        keep_awake(on)

    @Slot(str, str)
    def notify(self, title: str, message: str) -> None:
        """Send a desktop notification to the window's card, only while the app is in the background (none of
        its windows active)."""
        if QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive:
            return
        self.notification.emit(title, message)

    # ── Desktop shell actions ────────────────────────────────────────────────

    @Slot(str)
    def openFolder(self, path: str) -> None:
        """Open a folder in the file manager, or say (notice) that it isn't there any more."""
        if not path:
            return
        if not os.path.isdir(path):
            self.notice.emit(missing_file_message(path, queued=False))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def revealFile(self, path: str) -> None:
        """Open the file manager with the given file selected, or say (notice) that it isn't there any more."""
        if not path:
            return
        if not os.path.exists(path):
            self.notice.emit(missing_file_message(path, queued=False))
            return
        try:
            show_in_folder(os.path.normpath(path))
        except OSError:
            _log.warning("Could not show %s in its folder", path, exc_info=True)
            self.openFolder(os.path.dirname(path))

    @Slot(str, result=str)
    def localPath(self, url: str) -> str:
        """Convert a file:// URL from a QML dialog into a local path."""
        return to_local_path(url)

    @Slot(str)
    def copyText(self, text: str) -> None:
        """Put text on the clipboard (a file's error details, say)."""
        QGuiApplication.clipboard().setText(text)

    @Slot()
    def openLog(self) -> None:
        """Open the current log file in the default text editor, or the logs folder when there is none yet."""
        log_file = get_log_file()
        if os.path.isfile(log_file) and QDesktopServices.openUrl(QUrl.fromLocalFile(log_file)):
            return
        self.openLogsFolder()

    @Slot()
    def openLogsFolder(self) -> None:
        """Open the folder holding the application log files."""
        self.openFolder(get_logs_dir())

    @Slot(result=bool)
    def clearLogs(self) -> bool:
        """Empty the application log files. Returns True on success."""
        return clear_logs()

    # ── Internal helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _resolve(preference: str) -> str:
        """Map a theme preference to the concrete 'light' or 'dark' theme."""
        return system_theme() if preference not in ("light", "dark") else preference

    def _set_theme(self, theme: str) -> None:
        """Store the resolved theme and notify QML when it changed."""
        if theme != self._theme:
            self._theme = theme
            self.themeChanged.emit(theme)
