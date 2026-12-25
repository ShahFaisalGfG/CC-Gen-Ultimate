# test_files.py - the app's own small files: written whole or not at all, by two processes at once

import json
import os

import pytest

from ccgen.utils import files


def test_a_failed_write_keeps_the_old_file(tmp_path):
    path = tmp_path / "project.json"
    files.write_json(str(path), {"name": "old"})
    with pytest.raises(RuntimeError), files.replacing(str(path)) as pending:
        with open(pending, "w", encoding="utf-8") as fh:
            fh.write('{"name": ')
        raise RuntimeError("disk full")
    assert json.loads(path.read_text(encoding="utf-8")) == {"name": "old"}
    assert os.listdir(tmp_path) == ["project.json"]


@pytest.mark.parametrize("refusals, written", [(3, True), (files._TRIES, False)])
def test_a_file_the_other_process_has_open_is_tried_again(tmp_path, monkeypatch, refusals, written):
    path = tmp_path / "lines.json"
    files.write_json(str(path), [1])
    replace, calls = os.replace, []

    def busy(source, target):
        calls.append(target)
        if len(calls) <= refusals:
            raise PermissionError("in use")
        replace(source, target)

    monkeypatch.setattr(files.os, "replace", busy)
    monkeypatch.setattr(files.time, "sleep", lambda seconds: None)
    if written:
        files.write_json(str(path), [2])
    else:
        with pytest.raises(PermissionError):
            files.write_json(str(path), [2])
    assert files.read_json(str(path)) == ([2] if written else [1])
    assert os.listdir(tmp_path) == ["lines.json"]
