# test_takes.py - spoken lines kept on disk, and the safe file writing under them

import numpy as np
import pytest

from ccgen.core.takes import Take, TakeStore
from ccgen.utils.files import digest, file_stamp, read_json, replacing, write_json


def _clip(size=1000):
    return (0.2 * np.sin(np.arange(size) / 10)).astype(np.float32)


@pytest.fixture
def takes(tmp_path):
    return TakeStore(str(tmp_path / "takes"))


def test_a_line_spoken_at_normal_speed_fits_every_longer_slot(takes):
    takes.put("a", 1200, 1500, Take(_clip()))
    kept = takes.get("a", 5000, 6000)
    assert kept is not None and np.allclose(kept.clip, _clip(), atol=1e-3)
    assert takes.get("a", 900, 950) is None


def test_a_line_made_to_fit_is_used_for_that_slot_only(takes):
    takes.put("a", 1000, 1000, Take(_clip(), sped_up=True))
    assert takes.get("a", 1000, 1000) is not None and takes.get("a", 2000, 2000) is None


def test_a_damaged_take_is_spoken_again(takes, tmp_path):
    takes.put("a", 1200, 1500, Take(_clip()))
    (tmp_path / "takes" / "a.flac").write_bytes(b"broken")
    assert takes.get("a", 1200, 1500) is None and takes.get("missing", 1, 1) is None


def test_prune_keeps_only_what_is_used(takes, tmp_path):
    for key in "ab":
        takes.put(key, 1200, 1500, Take(_clip()))
    takes.prune({"a"})
    assert sorted(p.name for p in (tmp_path / "takes").iterdir()) == ["a.flac", "a.json"]


def test_a_failed_write_leaves_the_old_file(tmp_path):
    path = tmp_path / "data.json"
    write_json(str(path), {"name": "Amina آمنہ"})
    with pytest.raises(RuntimeError):
        with replacing(str(path)) as pending:
            open(pending, "w").close()
            raise RuntimeError("the disk is full")
    assert read_json(str(path)) == {"name": "Amina آمنہ"} and [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_fingerprints_follow_the_content(tmp_path):
    assert digest("a", {"x": 1, "y": 2}) == digest("a", {"y": 2, "x": 1}) != digest("a", {"x": 1, "y": 3})
    path = tmp_path / "a.mp4"
    path.write_bytes(b"x")
    before = file_stamp(str(path))
    path.write_bytes(b"xy")
    assert file_stamp(str(path)) != before
