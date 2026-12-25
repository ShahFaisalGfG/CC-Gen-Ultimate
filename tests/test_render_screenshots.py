"""scripts/render_screenshots.py --readme makes every screenshot readme.md shows."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def script(monkeypatch) -> ModuleType:
    """The render script as a module (it sits outside the package)."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QPA_FONTDIR", "")
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location("render_screenshots", ROOT / "scripts" / "render_screenshots.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_readme_screenshot_is_a_state_the_script_renders(script) -> None:
    shots = script.readme_shots()
    assert shots["home.png"] == ("home", "light") and shots["project_dark.png"] == ("project", "dark")
    for name in shots:
        assert (ROOT / "screenshots" / name).is_file(), name


def test_a_readme_screenshot_with_no_state_stops_the_run(script, tmp_path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("![Nothing](./screenshots/nothing_dark.png)", encoding="utf-8")
    with pytest.raises(SystemExit, match="no state named nothing"):
        script.readme_shots(readme)


def test_the_preferences_sections_are_the_windows(script) -> None:
    """A section added to Preferences gets a screenshot state of its own."""
    qml = (ROOT / "ccgen" / "qml" / "PreferencesWindow.qml").read_text(encoding="utf-8")
    sections = qml[qml.index("readonly property var sections"):qml.index("    ]\n", qml.index("readonly property var sections"))]
    assert sections.count("name: ") == len(script.PREFERENCES)


def test_the_windows_it_waits_for_have_those_titles() -> None:
    script = (ROOT / "scripts" / "render_screenshots.py").read_text(encoding="utf-8")
    windows = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "ccgen" / "qml").glob("*Window.qml"))
    titles = re.findall(r'self\._opened\("[^"]+", "([^"]+)"\)', script)
    assert len(titles) == 2
    for title in titles:
        assert f'\n    title: "{title}"' in windows, title
