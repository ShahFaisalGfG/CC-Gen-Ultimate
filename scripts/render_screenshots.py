"""Render CC-Gen-Ultimate's window offscreen in each of its main states, as PNG files.

Used to check the layout at small and large sizes in both themes, and to refresh the README's
screenshots. Nothing touches your settings or files, and no model runs: the app starts on temporary
settings, with a drawn clip and empty files standing in for videos, and made-up projects.

    python scripts/render_screenshots.py --readme
    python scripts/render_screenshots.py --out build/renders --size 820x560 --theme light --theme dark
    python scripts/render_screenshots.py --only dub --only about

--readme renders the screenshots readme.md shows into screenshots/, under the names it uses: a name
ending in _dark is the dark theme, any other the light one.
"""

from __future__ import annotations

import argparse
import ctypes
import dataclasses
import json
import os
import re
import secrets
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

from PySide6.QtCore import Q_ARG, QCoreApplication, QMetaObject, QObject  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SETTLE_S = 0.5
# Preferences' sections, as file-name parts, in the window's order.
PREFERENCES = ("general", "dubbing", "subtitles", "performance", "advanced", "updates", "logs")
# Every state rendered, in order; each is saved as <state><suffix>.png.
STATES = ("empty", "home", "dub", "licence", "project", "running", "voices", "recording", "consent", "speak", "workflow", "about", "models",
          *(f"preferences_{name}" for name in PREFERENCES))
README = ROOT / "readme.md"
README_SHOTS = ROOT / "screenshots"
README_SIZE = (1280, 760)
MB = 1024 * 1024
# Stand-ins for a person's videos: (name, size in bytes).
FILES = (("Interview with a glassmaker.mp4", 412 * MB), ("Lecture 4 - Rivers.mkv", 890 * MB),
         ("Family cooking.mov", 1260 * MB))
# Projects in the Home page's list: (file, goal, options, status, error).
PROJECTS = (("Podcast episode 12.mp3", "captions", {}, "done", ""),
            ("Lecture 4 - Rivers.mkv", "dub", {"target_language": "ur"}, "review", ""),
            ("Family cooking.mov", "voice", {}, "stopped", ""))
# Subtitle lines, with their translations: (start, end, text, translation).
LINES = ((0.0, 2.8, "My grandfather taught me to blow glass", "Mi abuelo me enseñó a soplar vidrio"),
         (2.9, 5.4, "when I was nine years old.", "cuando tenía nueve años."),
         (5.9, 9.6, "The furnace never goes out, not even at night.", "El horno nunca se apaga, ni siquiera de noche."),
         (10.1, 13.0, "You learn to listen to the glass.", "Aprendes a escuchar el vidrio."),
         (13.4, 15.8, "And did you ever want to stop?", "¿Y alguna vez quiso dejarlo?"),
         (16.2, 18.9, "Every summer. Then autumn comes.", "Cada verano. Luego llega el otoño."))
# Who says each line.
SPEAKERS = (0, 0, 0, 0, 1, 0)


def _settle(seconds: float = SETTLE_S) -> None:
    """Let Qt deliver queued signals, run timers, and lay out for a moment."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def _draw_clip(path: Path, seconds: int = 20) -> None:
    """A quiet clip with a drawn picture, for the player."""
    import av
    import numpy as np

    height, width = np.mgrid[0:360, 0:640]
    glow = np.exp(-(((width - 420) / 150) ** 2 + ((height - 210) / 110) ** 2))
    picture = np.stack([40 + 215 * glow, 28 + 120 * glow, 34 + 30 * glow], axis=-1).astype(np.uint8)
    with av.open(str(path), "w") as container:
        stream = container.add_stream("mpeg4", rate=5)
        stream.width, stream.height, stream.pix_fmt = 640, 360, "yuv420p"
        for _ in range(seconds * 5):
            container.mux(stream.encode(av.VideoFrame.from_ndarray(picture, format="rgb24")))
        container.mux(stream.encode())


class Renderer:
    """Builds the app's controllers and window the way app.py does, on temporary settings."""

    def __init__(self, folder: Path, theme: str) -> None:
        from ccgen.utils import settings, workflow_presets

        settings_file = str(folder / "settings.json")
        settings.get_settings_file = lambda: settings_file
        workflow_presets.get_settings_file = lambda: settings_file
        saved = settings.get_default_settings()
        saved["ui"]["theme"] = theme
        saved["dubbing"]["omnivoice_terms_accepted"] = True
        saved["performance"].update({"profile": "quality", "recommended": "quality",
                                     "hardware": "NVIDIA GeForce RTX 3060 (12 GB), 32 GB memory, 12 cores"})
        Path(settings_file).write_text(json.dumps(saved), encoding="utf-8")

        import app as app_module
        from ccgen.api.access import with_key
        from ccgen.api.embedded import EmbeddedServer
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
        from ccgen.core.voice_library import VoiceLibrary
        from ccgen.ui.window_chrome import WindowChrome

        key = secrets.token_urlsafe(32)
        self.server = EmbeddedServer(key)
        self.server.start()
        if not self.server.wait_ready():
            raise RuntimeError("the embedded server didn't start")
        url = with_key(self.server.base_url, key)
        self.store = ProjectStore(str(folder / "Projects"))
        self.studio = StudioController(url, self.store)
        self.project = ProjectController(self.studio, self.store)
        self.workflow = WorkflowController(url)
        self.library = VoiceLibrary(str(folder / "Voices"))
        self.voices = VoicesController(url, self.library)
        self.reading = ReadingController(url, self.voices)
        self.speak = SpeakController(url, self.voices, str(folder / "Speaking"))
        self.prefs = PrefsController(url)
        controllers: dict[str, QObject] = {
            "appController": AppController(), "prefsController": self.prefs, "modelsController": AssetsController(url),
            "performanceController": PerformanceController(url),
            "updateController": UpdateController(app_module._update_config()), "windowChrome": WindowChrome(),
            "studioController": self.studio, "projectController": self.project, "workflowController": self.workflow,
            "voicesController": self.voices, "readingController": self.reading, "speakController": self.speak,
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

    def video(self, name: str, size: int = 0) -> str:
        """The path of a stand-in video, made on first use: a drawn clip, or an empty file of a size."""
        path = self.folder / name
        if not path.exists():
            if size:
                with path.open("wb") as fh:
                    fh.seek(size - 1)
                    fh.write(b"\0")  # a sparse file: the size shows, the disk isn't filled
            else:
                _draw_clip(path)
        return str(path)

    def add_files(self) -> None:
        """Put the stand-in videos in Home's drop area."""
        self.studio.addFiles([self.video(name, size) for name, size in FILES])
        _settle()

    def add_projects(self) -> str:
        """Fill the project list, and return the id of a finished dub with its lines."""
        from ccgen.core.projects import Line, Speaker

        for name, goal, options, status, error in PROJECTS:
            project = self.store.create(self.video(name, MB), goal, {**self.studio._options, **options})
            self.store.save(dataclasses.replace(project, status=status, error=error))
        clip = self.video("The glassmaker.mp4")
        project = self.store.create(clip, "dub", {**self.studio._options, "target_language": "es"})
        project.status, project.language, project.result_language, project.outputs = "done", "en", "es", [clip]
        project.speakers = [Speaker(0, "Marta"), Speaker(1, "Interviewer")]
        self.store.save_lines(project, [
            Line(number, start, end, text, result, speaker=SPEAKERS[number])
            for number, (start, end, text, result) in enumerate(LINES)
        ])
        self.store.save(project)
        self.studio._refresh()
        _settle()
        return project.id

    def add_voices(self) -> None:
        """Save a stand-in voice of the user's own."""
        import numpy as np

        tone = 0.2 * np.sin(np.arange(24_000 * 9) * 0.05).astype(np.float32)
        self.library.save("My voice", tone, 24_000, [{"word": "Hello.", "start": 0.0, "end": 9.0}], "en",
                          source="microphone", permission=True)
        self.voices.reload()

    def add_reading(self) -> None:
        """Show a guided recording half way, with a microphone that hears nothing."""
        from ccgen.controllers import reading_ctrl

        self.reading._microphone.start = lambda _code="": True  # type: ignore[method-assign]
        self.reading.begin("en", True, "", "My voice")
        for number, sentence in enumerate(self.reading._sentences[:5]):
            sentence.state = reading_ctrl.CHECKING if number == 4 else reading_ctrl.GOOD
        self.reading._sentences[2].state = reading_ctrl.AGAIN
        self.reading._level = 0.6
        self.reading.startReading()

    def add_consent(self) -> None:
        """Show the sentence a voice's owner reads, after a recording that was cut short."""
        from ccgen.core.recording_checks import INCOMPLETE

        if not self.library.voices():
            self.add_voices()
        voice = self.library.voices()[0]
        self.reading._microphone.start = lambda _code="": True  # type: ignore[method-assign]
        self.reading.askConsent(voice.key, voice.name, "")
        self.reading._level = 0.6
        self.reading.startReading()
        self.reading._on_consent(INCOMPLETE)

    def add_speech(self) -> None:
        """Show a text that was spoken, with files that stand in for its sentences."""
        text = ("Welcome to the workshop. Today we make a small glass bowl, from the first gather to the last polish.\n\n"
                "The furnace is hot, so keep your distance! Can you see how the colour changes as it cools?")
        sentences = [("Welcome to the workshop.", 1.3), ("Today we make a small glass bowl, from the first gather to the last polish.", 4.2),
                     ("The furnace is hot, so keep your distance!", 2.7), ("Can you see how the colour changes as it cools?", 2.4)]
        start, rows = 0.0, []
        for words, seconds in sentences:
            rows.append({"text": words, "start": start, "seconds": seconds, "file": __file__, "unclear": False})
            start += seconds + 0.4
        self.speak.setText(text)
        self.speak._spoken_from, self.speak._sentences, self.speak._complete = self.speak._draft(), rows, True
        self.speak.draftChanged.emit()
        self.speak.spokenChanged.emit()

    def seek_player(self, ms: int) -> None:
        """Move the open project's player to a moment."""
        stage = next(o for o in self.window.findChildren(QObject) if o.metaObject().className().startswith("MediaStage"))
        QMetaObject.invokeMethod(stage, "seek", Q_ARG("QVariant", ms))
        _settle(1.0)

    def pretend_running(self, project_id: str) -> None:
        """Show a project as if its run were under way."""
        self.studio._current, self.studio._project_started = project_id, time.monotonic() - 95
        self.studio._runner.stage, self.studio._runner._step_done = "Speaking line 4 of 6", 0.62
        self.studio._set_row_status(project_id, "running")
        self.studio.busyChanged.emit()
        self.studio.runChanged.emit()
        self.studio.projectUpdated.emit(project_id)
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
        return self._opened("mainWin.openPreferences()", "Settings")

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
    if "voices" in wanted:
        renderer.add_voices()
        renderer.run_js("mainWin.page = mainWin.voicesPage")
        renderer.save(out / f"voices{suffix}.png")
        renderer.run_js("mainWin.showHome()")
    if "recording" in wanted:
        renderer.run_js("mainWin.page = mainWin.voicesPage")
        renderer.add_reading()
        renderer.save(out / f"recording{suffix}.png")
        renderer.reading.close()
        renderer.run_js("mainWin.showHome()")
    if "consent" in wanted:
        renderer.run_js("mainWin.page = mainWin.voicesPage")
        renderer.add_consent()
        renderer.save(out / f"consent{suffix}.png")
        renderer.reading.close()
        renderer.run_js("mainWin.showHome()")
    if "speak" in wanted:
        renderer.run_js("mainWin.page = mainWin.voicesPage; voicesTab.view = 'speak'")
        renderer.add_speech()
        renderer.save(out / f"speak{suffix}.png")
        renderer.speak.clear()
        renderer.run_js("voicesTab.view = 'voices'; mainWin.showHome()")
    dub = renderer.add_projects()
    if "home" in wanted:
        renderer.save(out / f"home{suffix}.png")
    # The default cloning voice has its licence accepted here; the other one still asks.
    for state, mode in (("dub", "auto"), ("licence", "xtts")):
        if state not in wanted:
            continue
        renderer.add_files()
        renderer.studio.setGoal("dub")
        renderer.studio.setOption("target_language", "es")
        renderer.studio.setOption("mode", mode)
        renderer.save(out / f"{state}{suffix}.png")
        renderer.studio.clearFiles()
    for state in ("project", "running"):
        if state not in wanted:
            continue
        renderer.studio.openRequested.emit(dub)
        _settle(1.5)  # the player loads the clip
        renderer.seek_player(6500)
        if state == "running":
            renderer.pretend_running(dub)
        renderer.save(out / f"{state}{suffix}.png")
        renderer.run_js("mainWin.showHome()")
    if "workflow" in wanted:
        renderer.run_js("mainWin.openWorkflow()")
        renderer.workflow.addFiles([renderer.video(name, size) for name, size in FILES])
        renderer.save(out / f"workflow{suffix}.png")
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
    # The server's and the controllers' threads have nothing left to finish.
    if sys.platform == "win32":  # os._exit can hang there while Windows unloads the libraries
        ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), 0)
    os._exit(0)


if __name__ == "__main__":
    main()
