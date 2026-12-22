"""The PC stays awake while files are processed."""

import pytest

from ccgen.services import power


def test_the_pc_stays_awake_until_the_work_ends(monkeypatch):
    asked = []
    monkeypatch.setattr(power, "keep_awake", asked.append)
    with power.awake():
        assert asked == [True]
    assert asked == [True, False]
    with pytest.raises(ValueError), power.awake():
        raise ValueError
    assert asked == [True, False, True, False]
