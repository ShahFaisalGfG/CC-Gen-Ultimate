# boot_thread.py - starts the engine process and loads the interface's modules off the GUI thread, and
# reports how far it is to the startup splash screen.
#
# The window opens as soon as its own modules are there. The engine libraries take much longer and
# load behind it; what the window asks of them meanwhile waits (see controllers/api_client.py).
#
# The imports inside run() below are a deliberate, narrow exception to the project's
# top-of-file import rule: Python fully resolves a file's top-level imports before running
# any other code in it, so they would run before the splash is visible.

import logging

from PySide6.QtCore import QThread, Signal

_log = logging.getLogger(__name__)


class BootThread(QThread):
    """Starts the engines, imports the controllers, and watches that the engines come up."""

    stage_changed = Signal(str, int)
    boot_ready = Signal(object)
    boot_failed = Signal(str)

    def run(self) -> None:
        """Start the engine process and import the interface, then report engines that can't start."""
        engines = None
        try:
            self.stage_changed.emit("Starting the engines...", 15)
            from ccgen.api.engine_process import EngineProcess

            engines = EngineProcess()
            engines.start()

            self.stage_changed.emit("Preparing the window...", 40)
            import ccgen.controllers.app_ctrl  # noqa: F401
            import ccgen.controllers.assets_ctrl  # noqa: F401
            import ccgen.controllers.performance_ctrl  # noqa: F401
            import ccgen.controllers.prefs_ctrl  # noqa: F401
            import ccgen.controllers.project_ctrl  # noqa: F401
            import ccgen.controllers.studio_ctrl  # noqa: F401
            import ccgen.controllers.update_ctrl  # noqa: F401
            import ccgen.controllers.voices_ctrl  # noqa: F401
            import ccgen.controllers.workflow_ctrl  # noqa: F401

            self.stage_changed.emit("Ready", 100)
            self.boot_ready.emit(engines)
            if not engines.wait_ready() and not engines.stopping:
                self.boot_failed.emit("The engines didn't start. Restart the PC, or install the app again.")
        except Exception as e:
            _log.critical("Startup failed: %r", e, exc_info=True)
            if engines is not None:
                engines.stop()  # no window will use them, and they would be started again as the app ends
            self.boot_failed.emit(str(e))
