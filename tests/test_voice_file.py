# test_voice_file.py - a saved voice as a file: exported, imported elsewhere, and what is refused

import io
import json
import os
import zipfile

import numpy as np
import pytest
import soundfile as sf

from ccgen.core import voice_file
from ccgen.core.errors import describe
from ccgen.core.voice_library import Reading, VoiceLibrary

_RATE = 48000
_WORDS = [{"word": " Good", "start": 0.2, "end": 0.8}, {"word": " morning.", "start": 1.0, "end": 1.6}]


@pytest.fixture
def library(tmp_path):
    return VoiceLibrary(str(tmp_path / "here"))


@pytest.fixture
def other(tmp_path):
    """The library of another PC."""
    return VoiceLibrary(str(tmp_path / "there"))


def _save(library, name="Amina", reading=False):
    sound = (0.3 * np.sin(np.arange(4 * _RATE) * 0.05)).astype(np.float32)
    read = Reading(np.tile(sound, 3), [{"text": "Good morning.", "start": 0.0, "end": 4.0}]) if reading else None
    voice = library.save(name, sound, _RATE, _WORDS, "en", "microphone", True, read)
    return library.give_consent(voice.key, sound, "Good morning.", 0.9)


@pytest.fixture
def exported(library, tmp_path):
    path = str(tmp_path / "Amina.ccvoice")
    library.export(_save(library, reading=True).key, path)
    return path


def _rewrite(path, replace=None, drop=(), **options):
    """The same file with some of its entries replaced or left out."""
    with zipfile.ZipFile(path) as pack:
        entries = {name: pack.read(name) for name in pack.namelist() if name not in drop}
    entries |= replace or {}
    with zipfile.ZipFile(path, "w", **options) as pack:
        for name, content in entries.items():
            pack.writestr(name, content)


def _changed_json(path, **change):
    with zipfile.ZipFile(path) as pack:
        return {"voice.json": json.dumps({**json.loads(pack.read("voice.json")), **change})}


def _sound(seconds=4.0, rate=_RATE, channels=1, subtype="PCM_16", kind="WAV"):
    buffer = io.BytesIO()
    sf.write(buffer, np.zeros((int(seconds * rate), channels)), rate, subtype=subtype, format=kind)
    return buffer.getvalue()


def _refusal(library, path):
    """What the user reads when a file isn't added."""
    with pytest.raises(ValueError) as refused:
        library.add_file(path)
    return describe(refused.value, path).message


def test_a_voice_arrives_whole_on_another_pc(library, other, exported):
    first, [second] = library.get("Amina"), [other.add_file(exported)]
    assert second == first == other.get(first.key) and second.permission == first.permission
    assert first.consent
    for name in ("sample.wav", "reading.wav", "consent.wav"):
        with open(os.path.join(library.folder, first.id, name), "rb") as here, \
                open(os.path.join(other.folder, second.id, name), "rb") as there:
            assert here.read() == there.read()
    assert os.listdir(other.folder) == [first.id]


def test_a_voice_without_a_reading_travels_too(library, other, tmp_path):
    voice = _save(library)
    library.export(voice.key, str(tmp_path / "a.ccvoice"))
    assert other.reading_path(other.add_file(str(tmp_path / "a.ccvoice"))) == ""


def test_the_same_voice_isnt_added_twice(library, exported):
    library.rename("Amina", "Zara")
    assert _refusal(library, exported).startswith("You already have this voice, called Zara.")
    assert len(library.voices()) == 1


def test_a_taken_name_gets_a_number(other, exported):
    _save(other, "amina")
    _save(other, "Amina (2)")
    assert other.add_file(exported).name == "Amina (3)"


def test_a_long_name_keeps_its_number(library, other, tmp_path):
    name = "a" * 60
    library.export(_save(library, name).key, str(tmp_path / "a.ccvoice"))
    _save(other, name)
    assert other.add_file(str(tmp_path / "a.ccvoice")).name == "a" * 56 + " (2)"


def test_what_a_newer_version_adds_is_kept(other, exported):
    _rewrite(exported, {**_changed_json(exported, mood="calm"), "extra.bin": b"1"})
    voice = other.add_file(exported)
    folder = os.path.join(other.folder, voice.id)
    with open(os.path.join(folder, "voice.json"), encoding="utf-8") as fh:
        assert json.load(fh)["mood"] == "calm"
    assert sorted(os.listdir(folder)) == ["consent.wav", "reading.wav", "sample.wav", "voice.json"]


def test_a_newer_format_says_to_update(other, exported):
    _rewrite(exported, _changed_json(exported, format=99))
    assert "newer version" in _refusal(other, exported)


def test_the_length_comes_from_the_recording(other, exported):
    _rewrite(exported, _changed_json(exported, seconds=9000), drop=["reading.wav"])
    voice = other.add_file(exported)
    assert (voice.seconds, voice.sentences) == (4.0, [])


def test_a_consent_without_its_recording_doesnt_count(other, exported):
    _rewrite(exported, drop=["consent.wav"])
    assert other.add_file(exported).consent == {}


@pytest.mark.parametrize("spoil", [
    lambda path: _rewrite(path, drop=["voice.json"]),
    lambda path: _rewrite(path, drop=["sample.wav"]),
    lambda path: _rewrite(path, {"voice.json": b"\xff\xfe"}),
    lambda path: _rewrite(path, {"voice.json": b"[" * 100_000}),
    lambda path: _rewrite(path, _changed_json(path, id="../../evil")),
    lambda path: _rewrite(path, _changed_json(path, permission="")),
    lambda path: _rewrite(path, {"sample.wav": b"not a sound"}),
    lambda path: _rewrite(path, {"sample.wav": _sound(channels=2)}),
    lambda path: _rewrite(path, {"sample.wav": _sound(rate=24000)}),
    lambda path: _rewrite(path, {"sample.wav": _sound(subtype="FLOAT")}),
    lambda path: _rewrite(path, {"sample.wav": _sound(kind="FLAC")}),
    lambda path: _rewrite(path, {"sample.wav": _sound(seconds=0)}),
    lambda path: _rewrite(path, {"reading.wav": b"not a sound"}),
    lambda path: _rewrite(path, {"consent.wav": b"not a sound"}),
    lambda path: _rewrite(path, _changed_json(path, consent={"text": 1})),
    lambda path: _rewrite(path, compression=zipfile.ZIP_LZMA),
    lambda path: open(path, "wb").close(),
    lambda path: os.truncate(path, os.path.getsize(path) // 2),
], ids=lambda _: "")
def test_a_damaged_or_changed_file_adds_nothing(other, exported, spoil):
    spoil(exported)
    assert _refusal(other, exported) == "Amina.ccvoice isn't a voice file, or it is damaged."
    assert not os.path.isdir(other.folder) or os.listdir(other.folder) == []


def test_a_flipped_byte_is_noticed(other, exported):
    with open(exported, "r+b") as fh:
        fh.seek(os.path.getsize(exported) // 2)
        byte = fh.read(1)
        fh.seek(-1, os.SEEK_CUR)
        fh.write(bytes([byte[0] ^ 0xFF]))
    with pytest.raises(ValueError, match="damaged"):
        other.add_file(exported)


def test_a_file_that_unpacks_to_too_much_is_refused(other, exported, monkeypatch):
    monkeypatch.setitem(voice_file._LIMITS, "sample.wav", 1000)
    _rewrite(exported, compression=zipfile.ZIP_DEFLATED)
    with pytest.raises(ValueError, match="damaged"):
        other.add_file(exported)


def test_a_failed_export_leaves_the_old_file(library, exported, monkeypatch):
    def full(*_args, **_kwargs):
        raise OSError("disk full")

    before = os.path.getsize(exported)
    monkeypatch.setattr(zipfile.ZipFile, "write", full)
    with pytest.raises(OSError):
        library.export("Amina", exported)
    assert os.path.getsize(exported) == before
    assert [name for name in os.listdir(os.path.dirname(exported)) if name.startswith(".ccgen")] == []
