# test_system_linux.py - the Linux side: folders, what programs inherit, opening links, and how the app ends

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

if sys.platform == "win32":
    pytest.skip("Linux only", allow_module_level=True)

from ccgen.system import desktop_linux, linux

_REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def home(monkeypatch, tmp_path) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    return folder


def _script(folder: Path, name: str, text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\n{text}\n")
    (folder / name).chmod(0o755)


def _wait_for(file: Path) -> str:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if file.exists() and file.read_text().endswith("\n"):
            return file.read_text()
        time.sleep(0.02)
    raise AssertionError(f"{file.name} was never written")


def test_the_apps_folders_are_the_desktops(home, monkeypatch) -> None:
    assert linux.settings_folder("App") == str(home / ".config" / "App")
    assert linux.local_folder("App") == str(home / ".local" / "share" / "App")
    monkeypatch.setenv("XDG_DATA_HOME", "/data")
    monkeypatch.setenv("XDG_CONFIG_HOME", "not/absolute")
    assert linux.local_folder("App") == "/data/App"
    assert linux.settings_folder("App") == str(home / ".config" / "App")


def test_programs_dont_look_in_this_apps_libraries(monkeypatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_MEI")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/local/lib")
    monkeypatch.setenv("QT_PLUGIN_PATH", "/tmp/_MEI/plugins")
    monkeypatch.setenv("APPIMAGE", "/a.AppImage")
    monkeypatch.delenv("PYINSTALLER_RESET_ENVIRONMENT", raising=False)
    linux.restore_environment()
    assert os.environ["PYINSTALLER_RESET_ENVIRONMENT"] == "1"  # the engines are this program once more
    assert os.environ["LD_LIBRARY_PATH"] == "/usr/local/lib" and "LD_LIBRARY_PATH_ORIG" not in os.environ
    assert not {"APPIMAGE", "QT_PLUGIN_PATH"} & set(linux.program_environment())


def test_a_tied_program_is_the_program_itself() -> None:
    """Its id, its exit code, and its output are its own, whatever ties it."""
    process = linux.start_tied(["/bin/sh", "-c", "echo $$; exit 7"], stdout=subprocess.PIPE)
    out, _ = process.communicate(timeout=10)
    assert int(out) == process.pid and process.returncode == 7


def test_a_missing_tied_program_is_told_at_once() -> None:
    with pytest.raises(OSError):
        linux.start_tied(["/nowhere/llama-server"])


def test_links_and_folders_open_without_the_apps_own_qt_settings(tmp_path) -> None:
    """A file manager made with Qt doesn't start with another Qt's plugins."""
    tools, note = tmp_path / "bin", tmp_path / "opened"
    _script(tools, "xdg-open", f'echo "$1 [$QT_PLUGIN_PATH]" >> "{note}"')
    code = ("import sys, time\n"
            "from PySide6.QtCore import QUrl\n"
            "from PySide6.QtGui import QDesktopServices, QGuiApplication\n"
            "from ccgen.system.desktop import prepare_app\n"
            "app = QGuiApplication([])\n"
            "sys.frozen = True\n"
            "prepare_app()\n"
            "assert QDesktopServices.openUrl(QUrl(sys.argv[1]))\n")
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "QT_PLUGIN_PATH": "/its/own", "QT_QPA_PLATFORM": "offscreen"}
    for url, path in (("https://example.com/a%20b?c=1", "https://example.com/a%20b?c=1"),
                      ((tmp_path / "my subs").as_uri(), str(tmp_path / "my subs"))):
        done = subprocess.run([sys.executable, "-c", code, url], cwd=_REPO, env=env, capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        assert _wait_for(note) == f"{path} []\n"
        note.unlink()


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_signal_closes_the_app_the_usual_way(number) -> None:
    code = ("import os\n"
            "from PySide6.QtCore import QCoreApplication, QTimer\n"
            "from ccgen.system.desktop import QuitSignals\n"
            "app = QCoreApplication([])\n"
            "watch = QuitSignals(app.quit)\n"
            f"QTimer.singleShot(50, lambda: os.kill(os.getpid(), {int(number)}))\n"
            "QTimer.singleShot(10000, lambda: app.exit(3))\n"
            "code = app.exec(); watch.close(); print('closed', code)\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=_REPO, capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "closed 0", done.stderr


def test_sleep_is_held_back_only_while_files_are_processed(tmp_path, monkeypatch) -> None:
    note = tmp_path / "held"
    _script(tmp_path / "bin", "systemd-inhibit", f'cat > /dev/null; echo ended > "{note}"')
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    linux.keep_awake(True)
    linux.keep_awake(True)
    program = linux._processing._program
    assert program is not None and program.poll() is None and not note.exists()
    linux.keep_awake(False)
    assert _wait_for(note) == "ended\n"


def test_the_theme_and_the_animations_have_an_answer() -> None:
    assert desktop_linux.system_theme() in ("light", "dark")
    assert desktop_linux.animations_on() in (True, False)
