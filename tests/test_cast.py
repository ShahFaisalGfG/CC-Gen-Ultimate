# test_cast.py - each speaker's lines go to their own engine and voice

import pytest

from ccgen.engines.speech.cast import Cast, Role
from tests.test_task_dub import FakeEngine


def test_each_speaker_is_spoken_by_their_own_voice():
    cloned, stock = FakeEngine(), FakeEngine()
    cast = Cast({0: Role(cloned, 0, "one"), 1: Role(stock, 3, "two")})
    cast.synthesize("Hello.", 1.0, 0)
    cast.synthesize("Hi.", 1.0, 1)
    assert [call[0] for call in cloned.calls] == ["Hello."] and [call[0] for call in stock.calls] == ["Hi."]
    assert cast.fingerprint(1) == "two"


def test_a_cast_needs_a_voice():
    with pytest.raises(ValueError, match="at least one voice"):
        Cast({})
