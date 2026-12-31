# test_licences.py - what speech may be used for, in the words the user reads

import pytest

from ccgen.config.licences import non_commercial_note, use_note, use_of
from ccgen.config.voices import USE_PERSONAL, USE_UNCLEAR, VOICES, cloning_voice, voice_by_key


@pytest.mark.parametrize("engine, use", [("omnivoice", "non-commercial"), ("xtts", "non-commercial"), ("zonos", "any")])
def test_a_cloning_engines_licence_covers_its_speech(engine, use):
    voice = cloning_voice(engine, "en")
    assert use_of(voice) == use and bool(use_note(voice)) == (use != "any")


def test_a_stock_voice_has_its_own():
    assert use_note(voice_by_key("kokoro:af_heart")) == ""
    personal = next(v for v in VOICES if v.use == USE_PERSONAL)
    unclear = next(v for v in VOICES if v.use == USE_UNCLEAR)
    assert "personal use only" in use_note(personal) and personal.name in use_note(personal)
    assert use_of(unclear) == "unclear" and "licence doesn't say" in use_note(unclear)


def test_only_the_engines_with_limits_are_named():
    assert non_commercial_note([]) == non_commercial_note(["zonos", "gone"]) == ""
    assert non_commercial_note(["omnivoice", "zonos", "xtts"]).startswith("Speech made with OmniVoice and XTTS-v2 is for non-")
