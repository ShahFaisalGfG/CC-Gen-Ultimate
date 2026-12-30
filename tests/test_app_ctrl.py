# test_app_ctrl.py - the window area the shared AppWindow component asks the app controller for,
# "Show in folder" going to the file manager, what a moved file says, the log and the clipboard,
# taskbar progress, and notifications while the app is in the background

import inspect
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, QRect, Qt

from ccgen.controllers import app_ctrl
from ccgen.controllers.app_ctrl import AppController
from ccgen.core.errors import missing_file_message
from ccgen.services.taskbar import ERROR, INDETERMINATE, NORMAL, PAUSED
from ccgen.system.desktop import show_in_folder


class _TwoScreens:
    """Stands in for QGuiApplication: two 1920x1080 screens side by side, taskbars at the bottom."""

    left = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1920, 1040))
    right = SimpleNamespace(availableGeometry=lambda: QRect(1920, 0, 1920, 1040))

    @classmethod
    def screenAt(cls, point: QPoint):
        if not 0 <= point.y() < 1080:
            return None
        if 0 <= point.x() < 1920:
            return cls.left
        if 1920 <= point.x() < 3840:
            return cls.right
        return None

    @classmethod
    def primaryScreen(cls):
        return cls.left


def _notices(controller: AppController) -> list[str]:
    """Every message the controller shows in the window's toast from now on."""
    notices: list[str] = []
    controller.notice.connect(notices.append)
    return notices


@pytest.fixture
def controller(monkeypatch):
    if QCoreApplication.instance() is None:
        QCoreApplication([])
    monkeypatch.setattr(app_ctrl, "load_settings", lambda: {})
    monkeypatch.setattr(app_ctrl, "system_theme", lambda: "light")
    monkeypatch.setattr(app_ctrl, "QGuiApplication", _TwoScreens)
    return AppController()


class TestAvailableGeometry:
    def test_the_free_area_of_the_screen_under_the_point(self, controller):
        assert controller.availableGeometry(2500, 400) == QRect(1920, 0, 1920, 1040)
        assert controller.availableGeometry(100, 100) == QRect(0, 0, 1920, 1040)

    def test_a_point_off_every_screen_uses_the_primary_one(self, controller):
        assert controller.availableGeometry(-5000, 200) == QRect(0, 0, 1920, 1040)


def test_controls_stop_moving_when_the_systems_animations_are_off(controller, monkeypatch):
    """Theme.motion follows the system's setting, read again when a window regains focus."""
    assert isinstance(app_ctrl.animations_on(), bool)  # the PC's own setting reads without error
    monkeypatch.setattr(app_ctrl, "animations_on", lambda: True)
    controller.detectTheme()
    assert controller.animations
    changes: list[bool] = []
    controller.animationsChanged.connect(lambda: changes.append(controller.animations))
    monkeypatch.setattr(app_ctrl, "animations_on", lambda: False)
    controller.detectTheme()
    controller.detectTheme()
    assert changes == [False] and not controller.animations


class TestRevealFile:
    @pytest.fixture
    def shown(self, monkeypatch):
        """The files the file manager was asked to select."""
        files: list[str] = []
        monkeypatch.setattr(app_ctrl, "show_in_folder", files.append)
        return files

    @pytest.fixture
    def opened(self, controller, monkeypatch):
        folders: list[str] = []
        monkeypatch.setattr(controller, "openFolder", folders.append)
        return folders

    def test_selects_the_file(self, controller, shown, opened, tmp_path):
        target = tmp_path / "talk, final.mp4"
        target.write_bytes(b"x")
        controller.revealFile(str(target))
        assert shown == [os.path.normpath(str(target))] and opened == []

    def test_a_moved_file_says_so(self, controller, shown, opened, tmp_path):
        notices = _notices(controller)
        controller.revealFile(str(tmp_path / "movie_ur.srt"))
        assert shown == [] and opened == []
        assert notices == [missing_file_message(str(tmp_path / "movie_ur.srt"), queued=False)]
        assert notices[0].startswith("movie_ur.srt isn't there any more.")

    def test_no_path_does_nothing(self, controller, shown, opened):
        notices = _notices(controller)
        controller.revealFile("")
        assert shown == [] and opened == [] and notices == []

    def test_a_file_manager_that_cant_opens_the_folder_instead(self, controller, opened, tmp_path, monkeypatch):
        def refuse(_path: str) -> None:
            raise OSError("not found")

        monkeypatch.setattr(app_ctrl, "show_in_folder", refuse)
        target = tmp_path / "a.srt"
        target.write_bytes(b"x")
        controller.revealFile(str(target))
        assert opened == [str(tmp_path)]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' shell")
class TestExplorer:
    """The shell selects the file; no program is started by name, which Windows would look up in
    the app's own folder and the current folder first."""

    @pytest.fixture
    def shell(self, monkeypatch):
        from ccgen.system import desktop_windows

        fake = MagicMock()
        fake.create.return_value = 1234
        for name, call in (("_ILCreateFromPathW", fake.create), ("_SHOpenFolderAndSelectItems", fake.select),
                           ("_ILFree", fake.free)):
            monkeypatch.setattr(desktop_windows, name, call)
        return fake

    def test_selects_the_file_in_explorer(self, shell, tmp_path):
        target = str(tmp_path / "talk, final.mp4")  # a comma broke explorer's /select, argument
        show_in_folder(target)
        shell.create.assert_called_once_with(target)
        shell.select.assert_called_once_with(1234, 0, None, 0)
        shell.free.assert_called_once_with(1234)

    def test_a_failure_is_passed_on_with_the_item_freed(self, shell, tmp_path):
        shell.select.side_effect = OSError("[WinError -2147024894] not found")
        with pytest.raises(OSError):
            show_in_folder(str(tmp_path / "a.srt"))
        shell.free.assert_called_once_with(1234)

    def test_a_file_the_shell_cant_find_is_a_failure(self, shell, tmp_path):
        shell.create.return_value = None
        with pytest.raises(OSError):
            show_in_folder(str(tmp_path / "a.srt"))
        shell.select.assert_not_called()

    def test_no_program_is_started_by_name(self):
        from ccgen.system import desktop_windows

        source = inspect.getsource(desktop_windows)
        assert "subprocess" not in source and "Popen" not in source and "os.system" not in source


@pytest.fixture
def opened_urls(monkeypatch):
    """The local paths QDesktopServices is asked to open; openUrl reports success."""
    opened: list[str] = []

    def open_url(url) -> bool:
        opened.append(os.path.normpath(url.toLocalFile()))
        return True

    monkeypatch.setattr(app_ctrl, "QDesktopServices", SimpleNamespace(openUrl=open_url))
    return opened


class TestOpenFolder:
    def test_opens_an_existing_folder(self, controller, opened_urls, tmp_path):
        controller.openFolder(str(tmp_path))
        assert opened_urls == [str(tmp_path)]

    def test_a_moved_folder_says_so(self, controller, opened_urls, tmp_path):
        notices = _notices(controller)
        controller.openFolder(str(tmp_path / "subs"))
        assert opened_urls == []
        assert notices == [missing_file_message(str(tmp_path / "subs"), queued=False)]

    def test_no_path_does_nothing(self, controller, opened_urls):
        notices = _notices(controller)
        controller.openFolder("")
        assert opened_urls == [] and notices == []


class TestLogAndClipboard:
    def test_open_log_opens_the_log_file(self, controller, opened_urls, tmp_path, monkeypatch):
        log_file = tmp_path / "ccgen.log"
        log_file.write_text("started", encoding="utf-8")
        monkeypatch.setattr(app_ctrl, "get_log_file", lambda: str(log_file))
        controller.openLog()
        assert opened_urls == [str(log_file)]

    def test_without_a_log_file_the_logs_folder_opens(self, controller, opened_urls, tmp_path, monkeypatch):
        monkeypatch.setattr(app_ctrl, "get_log_file", lambda: str(tmp_path / "ccgen.log"))
        monkeypatch.setattr(app_ctrl, "get_logs_dir", lambda: str(tmp_path))
        controller.openLog()
        assert opened_urls == [str(tmp_path)]

    def test_a_log_file_no_app_opens_falls_back_to_the_folder(self, controller, tmp_path, monkeypatch):
        log_file = tmp_path / "ccgen.log"
        log_file.write_text("started", encoding="utf-8")
        tried: list[str] = []

        def open_url(url) -> bool:
            tried.append(os.path.normpath(url.toLocalFile()))
            return False

        monkeypatch.setattr(app_ctrl, "QDesktopServices", SimpleNamespace(openUrl=open_url))
        monkeypatch.setattr(app_ctrl, "get_log_file", lambda: str(log_file))
        monkeypatch.setattr(app_ctrl, "get_logs_dir", lambda: str(tmp_path))
        controller.openLog()
        assert tried == [str(log_file), str(tmp_path)]

    def test_copy_text_puts_it_on_the_clipboard(self, controller, monkeypatch):
        clipboard = MagicMock()
        monkeypatch.setattr(_TwoScreens, "clipboard", staticmethod(lambda: clipboard), raising=False)
        controller.copyText("CUDA out of memory")
        clipboard.setText.assert_called_once_with("CUDA out of memory")


class _FakeTaskbar:
    """Records what the controller shows on the taskbar button."""

    def __init__(self):
        self.hwnd = 0
        self.calls: list[tuple] = []
        self.closed = False

    def attach(self, hwnd: int) -> None:
        self.hwnd = hwnd

    def update(self, fraction, state=None) -> None:
        self.calls.append((fraction, state))

    def close(self) -> None:
        self.closed = True


class _FakeWindow:
    """The main window's state and the calls that bring it forward."""

    def __init__(self, states=Qt.WindowState.WindowNoState):
        self.states = states
        self.calls: list[str] = []

    def winId(self) -> int:
        return 0x1234

    def windowStates(self):
        return self.states

    def setWindowStates(self, states) -> None:
        self.states = states

    def show(self) -> None:
        self.calls.append("show")

    def raise_(self) -> None:
        self.calls.append("raise")

    def requestActivate(self) -> None:
        self.calls.append("activate")


class TestWindow:
    @pytest.fixture
    def taskbar(self, monkeypatch):
        fake = _FakeTaskbar()
        monkeypatch.setattr(app_ctrl, "TaskbarProgress", lambda: fake)
        return fake

    def test_progress_before_the_window_exists_is_ignored(self, controller, taskbar):
        controller.setTaskbarProgress(0.5, "normal")
        assert taskbar.calls == []

    @pytest.mark.parametrize("state, flag", [("normal", NORMAL), ("paused", PAUSED), ("error", ERROR),
                                             ("indeterminate", INDETERMINATE)])
    def test_progress_shows_on_the_windows_taskbar_button(self, controller, taskbar, state, flag):
        controller.attach_window(_FakeWindow())
        controller.setTaskbarProgress(0.25, state)
        assert taskbar.hwnd == 0x1234
        assert taskbar.calls == [(0.25, flag)]

    def test_none_clears_the_button_and_an_unknown_state_is_ignored(self, controller, taskbar):
        controller.attach_window(_FakeWindow())
        controller.setTaskbarProgress(1.0, "none")
        controller.setTaskbarProgress(0.5, "green")
        assert taskbar.calls == [(None, None)]

    def test_shutdown_clears_the_button(self, controller, taskbar):
        controller.attach_window(_FakeWindow())
        controller.shutdown()
        assert taskbar.closed

    def test_bring_to_front_restores_a_minimized_window_as_it_was(self, controller, taskbar):
        window = _FakeWindow(Qt.WindowState.WindowMinimized | Qt.WindowState.WindowMaximized)
        controller.attach_window(window)
        controller.bring_to_front()
        assert window.states == Qt.WindowState.WindowMaximized
        assert window.calls == ["show", "raise", "activate"]

    def test_bring_to_front_leaves_an_open_window_as_it_is(self, controller, taskbar):
        window = _FakeWindow(Qt.WindowState.WindowMaximized)
        controller.attach_window(window)
        controller.bring_to_front()
        assert window.states == Qt.WindowState.WindowMaximized
        assert window.calls == ["show", "raise", "activate"]

    def test_bring_to_front_without_a_window_does_nothing(self, controller):
        controller.bring_to_front()

    @pytest.mark.parametrize("state, shown", [(Qt.ApplicationState.ApplicationActive, False),
                                              (Qt.ApplicationState.ApplicationInactive, True),
                                              (Qt.ApplicationState.ApplicationHidden, True)])
    def test_notifications_only_while_the_app_is_in_the_background(self, controller, monkeypatch, state, shown):
        """The window's NotificationCard shows what notify() sends; nothing while the app is in front."""
        monkeypatch.setattr(_TwoScreens, "applicationState", staticmethod(lambda: state), raising=False)
        sent: list[tuple[str, str]] = []
        controller.notification.connect(lambda title, message: sent.append((title, message)))
        controller.notify("Translate finished", "3 files done.")
        assert sent == ([("Translate finished", "3 files done.")] if shown else [])
