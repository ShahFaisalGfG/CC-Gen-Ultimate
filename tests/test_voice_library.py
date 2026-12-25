# test_voice_library.py - unit tests for the user's saved voices

import numpy as np
import pytest

from ccgen.core.voice_library import MAX_SAMPLE_S, VoiceLibrary, best_part

_RATE = 24000
_WORDS = [{"word": " hello", "start": 0.2, "end": 0.8}, {"word": " there", "start": 1.0, "end": 1.6}]


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(str(tmp_path / "voices"))


def _save(library, name="Amina", seconds=4.0, words=None, permission=True, level=0.3):
    audio = np.sin(np.arange(int(seconds * _RATE)) * 0.05) * level
    return library.save(name, audio, _RATE, _WORDS if words is None else words, "ur", "file", permission)


class TestSave:
    def test_a_saved_voice_is_there_the_next_time(self, library):
        voice = _save(library)
        again = VoiceLibrary(library.folder).get(voice.key)
        assert (again.name, again.text, again.language) == ("Amina", "hello there", "ur")
        assert again.permission

    def test_the_recording_comes_back_with_its_words(self, library):
        clip = library.reference(_save(library), _RATE)
        assert abs(clip.audio.size / _RATE - 4.0) < 0.01
        assert [w["word"] for w in clip.words] == [" hello", " there"]

    @pytest.mark.parametrize("change, message", [
        ({"permission": False}, "permission"), ({"name": "  "}, "name"), ({"seconds": 1.0}, "too short"),
        ({"level": 0.0}, "silent"), ({"words": []}, "No clear speech"), ({"name": "x" * 61}, "at most"),
    ])
    def test_what_is_missing_is_said_and_nothing_is_saved(self, library, change, message):
        with pytest.raises(ValueError, match=message):
            _save(library, **change)
        assert library.voices() == []

    def test_two_voices_cannot_share_a_name(self, library):
        _save(library)
        with pytest.raises(ValueError, match="already have"):
            _save(library, name="amina")


class TestManage:
    def test_rename_keeps_the_key(self, library):
        voice = _save(library)
        assert library.rename(voice.key, "Zara").key == voice.key
        assert library.get("zara").name == "Zara"

    def test_remove(self, library):
        voice = _save(library)
        library.remove(voice.key)
        with pytest.raises(ValueError, match="isn't on this PC"):
            library.get(voice.key)

    def test_a_damaged_voice_is_left_out(self, library, tmp_path):
        voice = _save(library)
        (tmp_path / "voices" / voice.id / "voice.json").write_text("{", encoding="utf-8")
        assert library.voices() == []


def test_best_part_takes_the_stretch_with_the_most_speech():
    words = [{"word": f" w{i}", "start": 30.0 + i, "end": 30.9 + i} for i in range(20)]
    words.insert(0, {"word": " early", "start": 1.0, "end": 1.4})
    part, timed = best_part(np.ones(60 * 100, dtype=np.float32), 100, [{"words": words}])
    assert timed[0]["word"] == " w0" and timed[0]["start"] == pytest.approx(0.1)
    assert part.size / 100 <= MAX_SAMPLE_S + 0.31
