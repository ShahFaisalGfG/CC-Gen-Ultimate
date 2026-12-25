# test_leftovers.py - work files of ended runs are deleted, and nothing else is

import os
import subprocess
import sys

import pytest

from ccgen.utils import leftovers
from ccgen.utils.files import read_json, write_json


@pytest.fixture
def notes(tmp_path, monkeypatch):
    folder = tmp_path / "in-use"
    monkeypatch.setattr(leftovers, "work_notes_dir", lambda: str(folder))
    return folder


def _left(notes, path, process=0):
    """A note as a process that is gone would leave it (no process has number 0 as an own one)."""
    write_json(str(notes / f"{path.name}.json"), {"path": str(path), "process": process})


@pytest.fixture
def ended(monkeypatch):
    """Every process but this one has ended."""
    monkeypatch.setattr(leftovers, "_still_runs", lambda process, note: process == os.getpid())


def test_a_run_that_ends_leaves_no_note(tmp_path, notes):
    with pytest.raises(RuntimeError), leftovers.noted(str(tmp_path / ".ccgen-dub-1")):
        (note,) = notes.iterdir()
        assert read_json(str(note)) == {"path": str(tmp_path / ".ccgen-dub-1"), "process": os.getpid()}
        raise RuntimeError("stopped")
    assert list(notes.iterdir()) == []


def test_files_and_folders_of_ended_runs_are_deleted(tmp_path, notes, ended):
    film, folder = tmp_path / ".ccgen-dub-1.mkv", tmp_path / ".ccgen-dub-2"
    film.write_bytes(b"x")
    folder.mkdir()
    (folder / "mix.wav").write_bytes(b"x")
    _left(notes, film)
    _left(notes, folder)
    assert leftovers.clear_leftovers() == 2
    assert not film.exists() and not folder.exists() and list(notes.iterdir()) == []


def test_a_run_in_another_process_keeps_its_files(tmp_path, notes, ended):
    film = tmp_path / ".ccgen-dub-1.mkv"
    film.write_bytes(b"x")
    _left(notes, film, os.getpid())
    assert leftovers.clear_leftovers() == 0 and film.exists()


def test_a_note_never_deletes_a_file_of_the_user(tmp_path, notes, ended):
    film = tmp_path / "holiday.mkv"
    film.write_bytes(b"x")
    _left(notes, film)
    assert leftovers.clear_leftovers() == 0 and film.exists() and list(notes.iterdir()) == []


def test_a_file_that_is_still_open_is_tried_at_the_next_start(tmp_path, notes, ended, monkeypatch):
    film = tmp_path / ".ccgen-dub-1.mkv"
    film.write_bytes(b"x")
    _left(notes, film)
    with monkeypatch.context() as patched:
        patched.setattr(leftovers, "_delete", lambda path: False)
        assert leftovers.clear_leftovers() == 0
    assert leftovers.clear_leftovers() == 1 and not film.exists()


def test_a_damaged_note_is_dropped(notes, ended):
    notes.mkdir()
    (notes / "a.json").write_text("{", encoding="utf-8")
    assert leftovers.clear_leftovers() == 0 and list(notes.iterdir()) == []


def test_an_ended_process_that_windows_still_lists_has_ended(tmp_path):
    note = tmp_path / "note.json"
    with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as child:
        note.write_text("{}", encoding="utf-8")
        assert leftovers._still_runs(child.pid, str(note))
        child.kill()
        child.wait()
        assert not leftovers._still_runs(child.pid, str(note))  # `child` still holds its handle


def test_a_process_with_a_used_number_is_told_apart(tmp_path):
    note = tmp_path / "note.json"
    note.write_text("{}", encoding="utf-8")
    assert leftovers._still_runs(os.getpid(), str(note))
    os.utime(note, (1, 1))  # written long before this process began
    assert not leftovers._still_runs(os.getpid(), str(note))
