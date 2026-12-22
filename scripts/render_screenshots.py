"""Render CC-Gen-Ultimate's window offscreen in each of its main states, as PNG files.

Used to check the layout at small and large sizes in both themes, and to refresh the README's
screenshots. Nothing touches your settings or files, and no model runs: the app starts on temporary
settings, with empty files standing in for videos and made-up subtitles.

    python scripts/render_screenshots.py --readme
    python scripts/render_screenshots.py --out build/renders --size 820x560 --theme light --theme dark
    python scripts/render_screenshots.py --only generate --only about

--readme renders the screenshots readme.md shows into screenshots/, under the names it uses: a name
ending in _dark is the dark theme, any other the light one.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

os.environ["QT_QPA_PLATFORM"] = "offscreen"
# The offscreen platform finds no fonts unless it is told where Windows keeps them.
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QObject  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SETTLE_S = 0.5
# The tabs and Preferences' sections, as file-name parts, in the window's order.
TABS = ("generate", "translate", "transliterate", "dub", "workflow")
PREFERENCES = ("general", "performance", "transcription", "translation", "transliteration", "dubbing", "subtitles",
               "updates", "logs")
# Every state rendered, in order; each is saved as <state><suffix>.png.
STATES = ("empty", *TABS, "results", "about", "models", *(f"preferences_{name}" for name in PREFERENCES))
README = ROOT / "readme.md"
README_SHOTS = ROOT / "screenshots"
README_SIZE = (1280, 760)
MB = 1024 * 1024
# Stand-ins for a person's videos: (name, size in bytes, status, progress, message).
FILES = (("Interview with a glassmaker.mp4", 412 * MB, "processing", 0.62, ""),
         ("Lecture 4 - Rivers.mkv", 890 * MB, "pending", 0.0, ""),
         ("Family cooking.mov", 1260 * MB, "pending", 0.0, ""),
         ("Podcast episode 12.mp3", 58 * MB, "done", 1.0, "3 min 12 s"))
# Subtitle lines, with their translations: (start, end, text, translation).
LINES = ((0.0, 2.8, "My grandfather taught me to blow glass", "Mi abuelo me enseñó a soplar vidrio"),
         (2.9, 5.4, "when I was nine years old.", "cuando tenía nueve años."),
         (5.9, 9.6, "The furnace never goes out, not even at night.", "El horno nunca se apaga, ni siquiera de noche."),
         (10.1, 13.0, "You learn to listen to the glass.", "Aprendes a escuchar el vidrio."))


def _settle(seconds: float = SETTLE_S) -> None:
    """Let Qt deliver queued signals, run timers, and lay out for a moment."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


class Renderer:
    """Builds the app's controllers and window the way app.py does, on temporary settings."""

    def __init__(self, folder: Path, theme: str) -> None:
        from ccgen.utils import settings, workflow_presets

        settings_file = str(folder / "settings.json")
        settings.get_settings_file = lambda: settings_file
        workflow_presets.get_settings_file = lambda: settings_file
        saved = settings.get_default_settings()
        saved["ui"]["theme"] = theme
        saved["performance"].update({"profile": "quality", "recommended": "quality",
                                     "hardware": "NVIDIA GeForce RTX 3060 (12 GB), 32 GB memory, 12 cores"})
        Path(settings_file).write_text(json.dumps(saved), encoding="utf-8")

        import app as app_module
        from ccgen.api.embedded import EmbeddedServer
        from ccgen.controllers.app_ctrl import AppController
        from ccgen.controllers.assets_ctrl import AssetsController
        from ccgen.controllers.performance_ctrl import PerformanceController
        from ccgen.controllers.prefs_ctrl import PrefsController
        from ccgen.controllers.task_tabs import (
            DubController,
            GenerateController,
            TranslateController,
            TransliterateController,
        )
        from ccgen.controllers.update_ctrl import UpdateController
        from ccgen.controllers.workflow_ctrl import WorkflowController
        from ccgen.ui.window_chrome import WindowChrome

        self.server = EmbeddedServer()
        self.server.start()
        if not self.server.wait_ready():
            raise RuntimeError("the embedded server didn't start")
        url = self.server.base_url
        self.tasks: dict[str, Any] = {
            "generate": GenerateController(url), "translate": TranslateController(url),
            "transliterate": TransliterateController(url), "dub": DubController(url), "workflow": WorkflowController(url),
        }
        self.prefs = PrefsController(url)
        controllers: dict[str, QObject] = {
            "appController": AppController(), "prefsController": self.prefs, "modelsController": AssetsController(url),
            "performanceController": PerformanceController(url),
            "updateController": UpdateController(app_module._update_config()), "windowChrome": WindowChrome(),
            **{f"{key}Controller": controller for key, controller in self.tasks.items()},
        }
        self._controllers = controllers  # QML's context properties hold only weak references
        self.engine = QQmlApplicationEngine()
        for name, controller in controllers.items():
            self.engine.rootContext().setContextProperty(name, controller)
        qml = ROOT / "ccgen" / "qml"
        self.engine.addImportPath(str(qml))
        self.engine.load(str(qml / "main.qml"))
        if not self.engine.rootObjects():
            raise RuntimeError("main.qml failed to load")
        self.window: QQuickWindow = self.engine.rootObjects()[0]  # type: ignore[assignment]
        self.window.show()
        self.folder = folder / "Videos"
        self.folder.mkdir()
        _settle(2.0)  # the saved settings arrive from the server

    def fill_queue(self, key: str) -> None:
        """Queue the stand-in videos in a tab, the first one under way."""
        controller = self.tasks[key]
        paths = []
        for name, size, *_rest in FILES:
            path = self.folder / name
            if not path.exists():
                with path.open("wb") as fh:
                    fh.seek(size - 1)
                    fh.write(b"\0")  # a sparse file: the size shows, the disk isn't filled
            paths.append(str(path))
        controller.add_paths(paths)
        for path, (_name, _size, status, progress, message) in zip(paths, FILES):
            controller.fileModel.set_run_state(path, status=status, progress=progress, message=message)
        _settle()

    def fill_results(self) -> None:
        """Show lines and their translations in the Translate tab's Results."""
        controller = self.tasks["translate"]
        controller.fileStarted.emit(str(self.folder / FILES[0][0]), FILES[0][0])
        for number, (start, end, text, translation) in enumerate(LINES):
            controller.segmentAdded.emit(number, start, end, text, "text", 0)
            controller.segmentAdded.emit(number, start, end, translation, "translation", 1)
        _settle()

    def run_js(self, script: str) -> Any:
        """Run JavaScript where main.qml is written, which reaches its ids."""
        expression = QQmlExpression(QQmlEngine.contextForObject(self.window), self.window, script)
        value, _undefined = expression.evaluate()  # type: ignore[misc]
        if expression.hasError():
            raise RuntimeError(expression.error().toString())
        _settle()
        return value

    def resize(self, width: int, height: int) -> None:
        """Give the window a size; a large one stands in for maximized."""
        self.window.setWidth(width)
        self.window.setHeight(height)
        _settle()

    def save(self, path: Path, window: QQuickWindow | None = None) -> None:
        """Render a window (the main one unless told otherwise) and save it."""
        _settle()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not (window or self.window).grabWindow().save(str(path)):
            raise OSError(f"couldn't save {path}")
        print(path)

    def preferences(self) -> QQuickWindow:
        """The Preferences window, opened."""
        return self._opened("mainWin.openPreferences()", "Preferences")

    def models(self) -> QQuickWindow:
        """The Manage Models window, opened."""
        return self._opened("mainWin.openModels()", "Manage Models")

    def _opened(self, script: str, title: str) -> QQuickWindow:
        self.run_js(script)
        for window in QApplication.topLevelWindows():
            if isinstance(window, QQuickWindow) and window.title() == title:
                return window
        raise RuntimeError(f"{title} didn't open")


def _render_states(renderer: Renderer, wanted: list[str], out: Path, suffix: str) -> None:
    """Render each wanted state."""
    if "empty" in wanted:
        renderer.save(out / f"empty{suffix}.png")
    for page, key in enumerate(TABS):
        if key not in wanted:
            continue
        renderer.run_js(f"mainWin.page = {page}")
        renderer.fill_queue(key)
        renderer.save(out / f"{key}{suffix}.png")
    if "results" in wanted:
        renderer.run_js("mainWin.page = 1")
        renderer.fill_queue("translate")
        renderer.fill_results()
        renderer.save(out / f"results{suffix}.png")
    renderer.run_js("mainWin.page = 0")
    if "about" in wanted:
        renderer.run_js("aboutDialog.open()")
        renderer.save(out / f"about{suffix}.png")
        renderer.run_js("aboutDialog.close()")
    if "models" in wanted:
        window = renderer.models()
        renderer.save(out / f"models{suffix}.png", window)
        window.close()
        _settle()
    if any(state.startswith("preferences_") for state in wanted):
        window = renderer.preferences()
        nav = next(obj for obj in window.findChildren(QObject) if obj.metaObject().className().startswith("QQuickListView")
                   and obj.property("count") == len(PREFERENCES))
        for index, name in enumerate(PREFERENCES):
            if f"preferences_{name}" in wanted:
                nav.setProperty("currentIndex", index)
                renderer.save(out / f"preferences_{name}{suffix}.png", window)
        window.close()


def render(out: Path, sizes: list[tuple[int, int]], themes: list[str], only: list[str]) -> None:
    """Render the states at every size and theme into out, as <state>_<theme>_<width>x<height>.png."""
    for theme in themes:
        for width, height in sizes:
            with tempfile.TemporaryDirectory(prefix="ccgen-render-", ignore_cleanup_errors=True) as temp:
                renderer = Renderer(Path(temp), theme)
                renderer.resize(width, height)
                _render_states(renderer, only or list(STATES), out, f"_{theme}_{width}x{height}")
                renderer.window.close()
                renderer.engine.deleteLater()
                renderer.server.stop()
                _settle()


def readme_shots(readme: Path = README) -> dict[str, tuple[str, str]]:
    """The screenshots readme shows, as {file name: (state, theme)}; a "_dark" name is the dark theme."""
    shots = {}
    for name in re.findall(r"\./screenshots/([\w-]+)\.png", readme.read_text(encoding="utf-8")):
        state = name.removesuffix("_dark")
        if state not in STATES:
            raise SystemExit(f"{readme.name} shows screenshots/{name}.png, but there is no state named {state} "
                             f"(the states: {', '.join(STATES)})")
        shots[f"{name}.png"] = (state, "dark" if name.endswith("_dark") else "light")
    return shots


def render_readme() -> None:
    """Render the screenshots readme.md shows into screenshots/, under the names it uses."""
    shots = readme_shots()
    themes = [theme for theme in ("light", "dark") if any(shot[1] == theme for shot in shots.values())]
    width, height = README_SIZE
    with tempfile.TemporaryDirectory(prefix="ccgen-readme-") as temp:
        render(Path(temp), [README_SIZE], themes, sorted({state for state, _theme in shots.values()}))
        README_SHOTS.mkdir(exist_ok=True)
        for name, (state, theme) in shots.items():
            shutil.copyfile(Path(temp) / f"{state}_{theme}_{width}x{height}.png", README_SHOTS / name)
            print(README_SHOTS / name)


def _size(text: str) -> tuple[int, int]:
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--readme", action="store_true",
                        help=f"render the screenshots readme.md shows into screenshots/ ({README_SIZE[0]}x{README_SIZE[1]})")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "renders", help="folder for the PNG files")
    parser.add_argument("--size", type=_size, action="append", help="window size, such as 820x560 (repeatable)")
    parser.add_argument("--theme", choices=("light", "dark"), action="append", help="theme (repeatable)")
    parser.add_argument("--only", choices=STATES, action="append", metavar="STATE", help="a state to render (repeatable)")
    args = parser.parse_args()
    if args.readme and (args.size or args.theme or args.only or args.out != parser.get_default("out")):
        parser.error("--readme takes its size, themes, and states from readme.md; leave out the other options")
    QQuickStyle.setStyle("CcgenStyle")  # as app.py: Material with the app's own tooltip
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    # The offscreen platform's font list names Windows' variable Segoe UI differently; its static
    # sibling looks the same at these sizes.
    QFont.insertSubstitution("Segoe UI Variable Text", "Segoe UI")
    if args.readme:
        render_readme()
    else:
        render(args.out, args.size or [README_SIZE], args.theme or ["light"], args.only or [])
    sys.stdout.flush()
    os._exit(0)  # the server's and the controllers' threads have nothing left to finish


if __name__ == "__main__":
    main()
