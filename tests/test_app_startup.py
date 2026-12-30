# test_app_startup.py - the window starts without the heavy engine libraries, and the files a launch
# brings reach the right page

import ast
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

import app
from ccgen.api import engine_process
from ccgen.ui.boot_thread import BootThread
from ccgen.utils.launch import LaunchRequest

_ROOT = Path(__file__).resolve().parents[1]
# Libraries that take seconds to import and hundreds of MB; only the engine process loads them.
_HEAVY = ("torch", "ctranslate2", "transformers", "faster_whisper", "argostranslate.package", "TTS", "onnxruntime",
          "ccgen.api.app")


def _loaded_by(imports: str) -> list[str]:
    """Which heavy libraries these imports load. A fresh interpreter, so modules other tests already
    imported can't hide a regression."""
    probe = f"import json, sys\n{imports}\nprint(json.dumps([m for m in {_HEAVY!r} if m in sys.modules]))"
    result = subprocess.run(
        [sys.executable, "-c", probe], cwd=_ROOT, capture_output=True, text=True, timeout=300, check=True,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_the_window_never_loads_the_engine_libraries():
    """Neither the entry point nor what the boot thread imports: the engines have their own process."""
    source = (_ROOT / "ccgen" / "ui" / "boot_thread.py").read_text(encoding="utf-8")
    imports = [ast.unparse(node) for node in ast.walk(ast.parse(source)) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert sum("ccgen.controllers" in line for line in imports) == 9
    assert _loaded_by("\n".join(["import app", *imports])) == []


class _Files:
    """Records the files a page is given."""

    def __init__(self) -> None:
        self.added: list[tuple] = []

    def addFiles(self, paths: list) -> None:
        self.added.append(tuple(paths))

    def take_launch(self, paths: list, goal: str) -> None:
        self.added.append((goal, *paths))


def _started_window():
    """The app after its window loaded, with stand-in pages; the files each got, and what it showed."""
    startup = app._Startup.__new__(app._Startup)
    studio, workflow = _Files(), _Files()
    startup._studio_ctrl, startup._workflow_ctrl = cast(Any, studio), cast(Any, workflow)
    shown: list[str] = []
    startup._app_ctrl = cast(Any, SimpleNamespace(openTab=SimpleNamespace(emit=shown.append),
                                                  bring_to_front=lambda: shown.append("front")))
    return startup, studio, workflow, shown


def test_explorer_files_wait_on_home():
    startup, studio, workflow, shown = _started_window()
    startup._take_launch(LaunchRequest("", ("C:\\movie.mp4", "C:\\movie_en.srt")))
    assert studio.added == [("", "C:\\movie.mp4", "C:\\movie_en.srt")] and workflow.added == []
    assert shown == [""]


@pytest.mark.parametrize("tab, goal", [("generate", "captions"), ("translate", "translate"), ("dub", "dub"),
                                       ("transliterate", "transliterate")])
def test_the_menu_entry_chooses_the_goal(tab, goal):
    startup, studio, _, _ = _started_window()
    startup._take_launch(LaunchRequest(tab, ("C:\\song.mp4",)))
    assert studio.added == [(goal, "C:\\song.mp4")]


def test_the_workflow_entry_fills_the_workflow_queue():
    startup, studio, workflow, shown = _started_window()
    startup._take_launch(LaunchRequest("workflow", ("C:\\movie.mp4",)))
    assert workflow.added == [("C:\\movie.mp4",)] and studio.added == [] and shown == ["workflow"]


def test_a_later_launch_brings_the_window_forward_before_queueing():
    startup, studio, _, shown = _started_window()
    startup._on_later_launch(LaunchRequest("translate", ("C:\\movie_en.srt",)))
    startup._on_later_launch(LaunchRequest())
    assert studio.added == [("translate", "C:\\movie_en.srt")]
    assert shown == ["front", "translate", "front"]


def test_the_updater_reads_the_update_preferences(monkeypatch):
    """Preferences > Updates reach the updater, read each time it asks; metered downloads start off."""
    saved: dict[str, Any] = {}
    monkeypatch.setattr(app, "load_settings", lambda: saved)
    monkeypatch.setattr(app, "_build_info", lambda: ("cuda", "ab" * 32))
    config = app._update_config()
    assert config.read_prefs() == (True, True) and config.allow_metered() is False
    saved["updates"] = {"auto_check": False, "auto_install": False, "allow_metered": True}
    assert config.read_prefs() == (False, False) and config.allow_metered() is True
    assert (config.edition, config.runtime_id) == ("cuda", "ab" * 32)


def test_the_window_opens_while_the_engines_still_load(monkeypatch):
    """The boot thread reports ready before the engines answer, and a failure only if they never do."""
    order: list[str] = []

    class Engines:
        stopping = False

        def start(self) -> None:
            order.append("start")

        def wait_ready(self) -> bool:
            order.append("wait")
            return False

    monkeypatch.setattr(engine_process, "EngineProcess", Engines)
    boot = BootThread()
    boot.boot_ready.connect(lambda _engines: order.append("window"))
    boot.boot_failed.connect(lambda _message: order.append("failed"))
    boot.run()
    assert order == ["start", "window", "wait", "failed"]
    Engines.stopping = True  # the user closed the app meanwhile
    order.clear()
    boot.run()
    assert order == ["start", "window", "wait"]


def test_engines_no_window_will_use_are_ended(monkeypatch):
    """A window that can't load leaves no engines behind, which would start again while the app ends."""
    order: list[str] = []

    class Engines:
        def start(self) -> None:
            order.append("start")

        def stop(self) -> None:
            order.append("stop")

    monkeypatch.setattr(engine_process, "EngineProcess", Engines)
    monkeypatch.setitem(sys.modules, "ccgen.controllers.voices_ctrl", None)  # importing it fails
    boot = BootThread()
    boot.boot_failed.connect(lambda _message: order.append("failed"))
    boot.run()
    assert order == ["start", "stop", "failed"]


def test_the_engines_end_even_when_a_page_fails_to_close():
    ended: list[str] = []

    def broken() -> None:
        raise RuntimeError("the page is gone")

    startup = app._Startup.__new__(app._Startup)
    startup._instance = cast(Any, SimpleNamespace(close=lambda: ended.append("instance")))
    startup._app_ctrl = startup._update_ctrl = startup._assets_ctrl = None
    startup._page_ctrls = cast(Any, [SimpleNamespace(shutdown=broken)])
    startup._engines = cast(Any, SimpleNamespace(stop=lambda: ended.append("engines")))
    startup._boot = cast(Any, SimpleNamespace(wait=lambda _ms: ended.append("boot")))
    startup.shutdown()
    assert ended == ["instance", "engines", "boot"]
