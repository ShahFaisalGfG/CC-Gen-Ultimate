# app.py - CC-Gen-Ultimate GUI entry point

import configparser
import logging
import os
import sys
from multiprocessing import freeze_support
from typing import Any, Optional, Protocol

from PySide6.QtCore import QSize, QThreadPool
from PySide6.QtGui import QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMessageBox

from ccgen.config.defaults import AppInfo
from ccgen.system import ON_WINDOWS, hold_app_marks, release_app_marks, restore_environment
from ccgen.system.desktop import QuitSignals, dialog_arguments, prepare_app
from ccgen.ui.boot_thread import BootThread
from ccgen.ui.splash_screen import SplashScreen
from ccgen.ui.window_chrome import WindowChrome, mica_available
from ccgen.utils.helpers import resource_path
from ccgen.utils.launch import TAB_GOALS, WORKFLOW_TAB, LaunchRequest, parse_arguments
from ccgen.utils.logging import configure_from_settings
from ccgen.utils.settings import load_settings
from ccgen.utils.single_instance import SingleInstance

# The controllers take seconds to import, and the self-test and the engines pull in torch, CTranslate2,
# and transformers, which take many more. They are imported where they are used: the boot thread loads
# the controllers behind the splash, and the engines load in a process of their own.

_log = logging.getLogger(__name__)
_SHUTDOWN_WAIT_MS = 2000
_SELF_TEST_FLAG = "--self-test"
# Written next to the exe by scripts\bundle.ps1 (Write-BuildInfo): the build's GPU edition and the
# fingerprint of its bundled runtime, which decide the update package (patch or full installer).
_BUILD_INFO = "build.ini"


class _Page(Protocol):
    """A page's controller with work to stop when the app closes."""

    def shutdown(self) -> None: ...


class _Startup:
    """Owns the splash screen and boot thread, then builds the main window once ready."""

    def __init__(self, app: QApplication, instance: SingleInstance, launch: LaunchRequest) -> None:
        self._app = app
        self._instance = instance
        self._launch = launch
        self._engine: Optional[QQmlApplicationEngine] = None
        self._engines = None
        self._app_ctrl = None
        # The controllers behind the main window's pages that have work to stop, in that order.
        self._page_ctrls: list[_Page] = []
        self._project_ctrl: Any = None
        self._studio_ctrl: Any = None
        self._workflow_ctrl: Any = None
        self._prefs_ctrl = None
        self._assets_ctrl = None
        self._performance_ctrl = None
        self._update_ctrl = None
        self._window_chrome = None

        self._splash = SplashScreen(resource_path("ccgen/assets/icons/Square310x310Logo.scale-100.png"))
        self._splash.show()
        _log.info("Splash shown")

        self._boot = BootThread()
        self._boot.stage_changed.connect(self._splash.set_stage)
        self._boot.boot_ready.connect(self._on_ready)
        self._boot.boot_failed.connect(self._on_failed)
        self._boot.start()

    def _on_ready(self, engines) -> None:
        """Build controllers and load the QML UI once the backend is ready."""
        from ccgen.controllers.app_ctrl import AppController
        from ccgen.controllers.assets_ctrl import AssetsController
        from ccgen.controllers.performance_ctrl import PerformanceController
        from ccgen.controllers.prefs_ctrl import PrefsController
        from ccgen.controllers.project_ctrl import ProjectController
        from ccgen.controllers.reading_ctrl import ReadingController
        from ccgen.controllers.speak_ctrl import SpeakController
        from ccgen.controllers.studio_ctrl import StudioController
        from ccgen.controllers.update_ctrl import UpdateController
        from ccgen.controllers.voices_ctrl import VoicesController
        from ccgen.controllers.workflow_ctrl import WorkflowController
        from ccgen.core.projects import ProjectStore

        try:
            self._engines = engines

            icon = QIcon()
            for size in (16, 32, 48, 256):
                path = resource_path(f"ccgen/assets/icons/Square44x44Logo.targetsize-{size}.png")
                if os.path.isfile(path):
                    icon.addFile(path, QSize(size, size))
            if not icon.isNull():
                self._app.setWindowIcon(icon)

            app_ctrl   = AppController()
            projects = ProjectStore()
            saved = load_settings()  # the engines, which own the settings, may still be loading
            studio_ctrl = StudioController(engines.access_url, projects, settings=saved)
            project_ctrl = ProjectController(studio_ctrl, projects)
            voices_ctrl = VoicesController(engines.access_url)
            reading_ctrl = ReadingController(engines.access_url, voices_ctrl)
            speak_ctrl = SpeakController(engines.access_url, voices_ctrl)
            workflow_ctrl = WorkflowController(engines.access_url)
            prefs_ctrl = PrefsController(engines.access_url, settings=saved)
            assets_ctrl = AssetsController(engines.access_url)
            performance_ctrl = PerformanceController(engines.access_url)
            update_ctrl = UpdateController(_update_config())
            update_ctrl.set_busy_sources([studio_ctrl, voices_ctrl, reading_ctrl, speak_ctrl, workflow_ctrl, assets_ctrl])
            prefs_ctrl.settingsChanged.connect(update_ctrl.preferencesChanged)

            # Windows' own frame and Mica for every AppWindow; Mica shows through a window whose
            # surface has an alpha channel, which Qt Quick sets up only when asked before any window.
            chrome = WindowChrome()
            if mica_available():
                QQuickWindow.setDefaultAlphaBuffer(True)
            engine = QQmlApplicationEngine()
            ctx = engine.rootContext()
            ctx.setContextProperty("appController",    app_ctrl)
            ctx.setContextProperty("prefsController",  prefs_ctrl)
            ctx.setContextProperty("modelsController", assets_ctrl)
            ctx.setContextProperty("performanceController", performance_ctrl)
            ctx.setContextProperty("updateController", update_ctrl)
            ctx.setContextProperty("windowChrome", chrome)
            ctx.setContextProperty("studioController", studio_ctrl)
            ctx.setContextProperty("projectController", project_ctrl)
            ctx.setContextProperty("voicesController", voices_ctrl)
            ctx.setContextProperty("readingController", reading_ctrl)
            ctx.setContextProperty("speakController", speak_ctrl)
            ctx.setContextProperty("workflowController", workflow_ctrl)

            qml_dir = resource_path("ccgen/qml")
            engine.addImportPath(qml_dir)
            engine.load(os.path.join(qml_dir, "main.qml"))

            if not engine.rootObjects():
                self._on_failed("The user interface failed to load.")
                return

            # Kept alive for the app's lifetime - QML's context properties hold
            # only a weak reference, so a garbage-collected controller here
            # would leave bound QML text empty.
            self._engine = engine
            self._app_ctrl = app_ctrl
            self._page_ctrls = [studio_ctrl, voices_ctrl, reading_ctrl, speak_ctrl, workflow_ctrl]
            self._project_ctrl = project_ctrl
            self._studio_ctrl = studio_ctrl
            self._workflow_ctrl = workflow_ctrl
            self._prefs_ctrl = prefs_ctrl
            self._assets_ctrl = assets_ctrl
            self._performance_ctrl = performance_ctrl
            self._update_ctrl = update_ctrl
            self._window_chrome = chrome
            root = engine.rootObjects()[0]
            self._splash.close()
            if isinstance(root, QQuickWindow):
                root.show()
                app_ctrl.attach_window(root)
                _log.info("Window shown - %dx%d at (%d,%d)", root.width(), root.height(), root.x(), root.y())
            else:
                _log.info("Window created (non-QQuickWindow root)")
            # This launch's files, then those of launches made while the window loaded, then each
            # later launch as it comes.
            self._take_launch(self._launch)
            self._instance.launchReceived.connect(self._on_later_launch)
            self._instance.attach()
            # After the window shows: detection imports torch, and its result only refines choices.
            performance_ctrl.detect()
            update_ctrl.start()
        except Exception as e:
            _log.critical("Failed to build interface: %r", e, exc_info=True)
            self._on_failed(str(e))

    def _take_launch(self, launch: LaunchRequest) -> None:
        """Put a launch's files on Home with the goal it names, or in the workflow's queue, and show it."""
        if self._app_ctrl is None or not (launch.tab or launch.paths):
            return
        if launch.tab == WORKFLOW_TAB:
            self._workflow_ctrl.addFiles(list(launch.paths))
        else:
            self._studio_ctrl.take_launch(list(launch.paths), TAB_GOALS.get(launch.tab, ""))
        _log.info("Took %d file(s) from a launch (%s)", len(launch.paths), launch.tab or "no goal named")
        self._app_ctrl.openTab.emit(launch.tab)

    def _on_later_launch(self, launch: object) -> None:
        """Another start of the app handed over its files: bring the window forward and queue them."""
        if self._app_ctrl is not None:
            self._app_ctrl.bring_to_front()
        if isinstance(launch, LaunchRequest):
            self._take_launch(launch)

    def _on_failed(self, message: str) -> None:
        """Show a real error dialog and quit instead of hanging silently."""
        _log.critical("Startup failed: %s", message)
        self._splash.set_error(message)
        QMessageBox.critical(None, "CC-Gen-Ultimate", f"Failed to start:\n\n{message}")
        self._splash.close()
        self._app.exit(-1)

    def shutdown(self) -> None:
        """Tear down the QML scene and controllers, then end the engines and the jobs they run."""
        try:
            self._close_window()
        except Exception:
            _log.warning("Error during shutdown", exc_info=True)
        finally:
            if self._engines is not None:
                self._engines.stop()
            self._boot.wait(_SHUTDOWN_WAIT_MS)  # it watches the engines until they answer or end

    def _close_window(self) -> None:
        """Stop what the pages do and let go of them."""
        self._instance.close()
        if self._app_ctrl is not None:
            self._app_ctrl.shutdown()
        if self._update_ctrl is not None:
            self._update_ctrl.shutdown()
        for controller in self._page_ctrls:
            controller.shutdown()
        if self._page_ctrls:
            # A cancelled folder scan exits within milliseconds; wait for it so its
            # thread doesn't outlive the objects it reports to.
            QThreadPool.globalInstance().waitForDone(_SHUTDOWN_WAIT_MS)
        if self._assets_ctrl is not None:
            self._assets_ctrl.close()
        self._engine = None
        self._app_ctrl = None
        self._page_ctrls = []
        self._project_ctrl = None
        self._studio_ctrl = None
        self._workflow_ctrl = None
        self._prefs_ctrl = None
        self._assets_ctrl = None
        self._performance_ctrl = None

    def install_update(self) -> None:
        """Hand a downloaded update to its installer; the last step before the process exits."""
        if self._update_ctrl is not None:
            self._update_ctrl.install_on_exit()
            self._update_ctrl = None


def _build_info() -> tuple[str, str]:
    """(GPU edition, runtime fingerprint) from build.ini next to the exe; ("", "") from source."""
    parser = configparser.ConfigParser()
    try:
        parser.read(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), _BUILD_INFO), encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError) as error:
        _log.warning("Could not read %s: %s", _BUILD_INFO, error)
        return "", ""
    return parser.get("build", "edition", fallback=""), parser.get("build", "runtime_id", fallback="")


def _update_config():
    """The updater's settings for this copy: feed and keys, edition, state, preferences, and log.

    The update modules were imported by the boot thread. A local staging build (scripts\\bundle.ps1
    -UpdateFeed) adds ccgen\\config\\update_staging.py, which points the feed at a test server with
    a test key; release builds never contain it.
    """
    from ccgen.config.defaults import UpdateDefaults, UpdateInfo
    from ccgen.controllers.update_ctrl import UpdaterConfig
    from ccgen.services.update_feed import UpdateSource
    from ccgen.services.update_install import STATE_FILE, SYSTEM
    from ccgen.utils.settings import get_settings_file, get_updates_dir

    try:
        from ccgen.config import update_staging  # type: ignore[attr-defined]
    except ImportError:
        update_staging = None

    def read_prefs() -> tuple[bool, bool]:
        updates = load_settings().get("updates", {})
        return (bool(updates.get("auto_check", UpdateDefaults.AUTO_CHECK)),
                bool(updates.get("auto_install", UpdateDefaults.AUTO_INSTALL)))

    def allow_metered() -> bool:
        return bool(load_settings().get("updates", {}).get("allow_metered", UpdateDefaults.ALLOW_METERED))

    def log(message: str, error: bool) -> None:
        _log.log(logging.WARNING if error else logging.INFO, message)

    def extra_args(kind: str, package) -> list[str]:
        # The patch installer serves both install kinds: it takes the kind and folder of this copy.
        if package.kind != "patch":
            return []
        folder = os.path.dirname(os.path.abspath(sys.executable))
        return ["/ALLUSERS" if kind == SYSTEM else "/CURRENTUSER", f'/DIR="{folder}"']

    edition, runtime_id = _build_info()
    source = UpdateSource(
        app=AppInfo.APP_NAME,
        version=AppInfo.APP_VERSION,
        base_url=getattr(update_staging, "BASE_URL", UpdateInfo.REPO_URL),
        public_keys=tuple(getattr(update_staging, "PUBLIC_KEYS", UpdateInfo.PUBLIC_KEYS)),
        allow_local_http=update_staging is not None,
    )
    return UpdaterConfig(
        source=source,
        state_path=os.path.join(os.path.dirname(get_settings_file()), STATE_FILE),
        downloads_dir=get_updates_dir(),
        read_prefs=read_prefs,
        log=log,
        release_locks=release_app_marks,
        edition=edition,
        runtime_id=runtime_id,
        extra_args=extra_args,
        allow_metered=allow_metered,
    )


def main() -> None:
    """Hand a later launch's files to the open window, or show the splash and boot the app.

    `[--tab KEY] [PATH ...]` adds files (Explorer's menu names the goal). `--self-test
    [REPORT_PATH]` instead verifies the build can load everything it needs and exits with 0 or 1
    (used by the release workflow on the frozen bundle).
    """
    restore_environment()
    freeze_support()
    if _SELF_TEST_FLAG in sys.argv:
        from ccgen.utils.self_test import run_self_test

        index = sys.argv.index(_SELF_TEST_FLAG)
        sys.exit(run_self_test(sys.argv[index + 1] if index + 1 < len(sys.argv) else None))
    configure_from_settings(load_settings())

    if ON_WINDOWS:
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

    # Material, with the app's own tooltip (ccgen/qml/CcgenStyle); found through the engine's import path.
    QQuickStyle.setStyle("CcgenStyle")
    _log.debug("QML style set to CcgenStyle")

    app = QApplication(sys.argv + dialog_arguments())
    app.setApplicationName(AppInfo.APP_NAME)
    app.setDesktopFileName(AppInfo.CLI_NAME)  # the menu entry the window belongs to on Linux
    prepare_app()
    launch = parse_arguments(sys.argv[1:])
    instance = SingleInstance()
    if instance.try_forward(launch):
        _log.info("Handed %d file(s) to the open CC-Gen-Ultimate window", len(launch.paths))
        sys.exit(0)
    _log.info("Starting CC-Gen-Ultimate")
    hold_app_marks()  # the installers wait while CC-Gen-Ultimate runs
    # Qt's automatic quit-on-last-window-closed can misfire the instant the
    # splash (a QWidget) closes while a QML window is the only one left open -
    # main.qml's root window quits explicitly on close instead (see main.qml).
    app.setQuitOnLastWindowClosed(False)
    startup = _Startup(app, instance, launch)
    ending = QuitSignals(app.quit)
    code = app.exec()
    ending.close()
    startup.shutdown()
    startup.install_update()
    sys.exit(code)


if __name__ == "__main__":
    main()
