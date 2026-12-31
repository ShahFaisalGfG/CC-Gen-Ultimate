# voice_file.py - one saved voice as a file to keep or to take to another PC (docs/voice-format.md)
#
# A .ccvoice file is a ZIP of the voice's folder. It can come from anywhere, so everything in it is
# checked before it joins the library, and only the files the format names are ever written.

import json
import logging
import os
import shutil
import struct
import zipfile
import zlib
from typing import Any

import soundfile as sf

from ccgen.core.voice_format import (
    CONSENT_FILE,
    READING_FILE,
    SAMPLE_FILE,
    SAMPLE_RATE,
    VOICE_FILE,
    NewerFormat,
    SavedVoice,
    read_voice,
    voice_data,
)
from ccgen.utils.files import read_json, replacing

VOICE_EXT = ".ccvoice"
_log = logging.getLogger(__name__)
_MB = 1024 * 1024
# Far more than any voice needs: 3 minutes for the sample and the consent, and half an hour for the reading.
_LIMITS = {VOICE_FILE: 4 * _MB, SAMPLE_FILE: 18 * _MB, CONSENT_FILE: 18 * _MB, READING_FILE: 180 * _MB}
# What a file that isn't a voice, or that was cut off or changed, makes the readers raise.
_DAMAGED = (zipfile.BadZipFile, zlib.error, struct.error, EOFError, KeyError, ValueError, RuntimeError)


def write_voice_file(folder: str, path: str) -> None:
    """Pack the voice in `folder` into the file `path`. Raises OSError or ValueError when it can't."""
    data = read_json(os.path.join(folder, VOICE_FILE))
    voice = read_voice(data)
    with replacing(path) as pending, zipfile.ZipFile(pending, "w", strict_timestamps=False) as pack:
        pack.writestr(VOICE_FILE, json.dumps({**data, **voice_data(voice)}, ensure_ascii=False, indent=1))
        pack.write(os.path.join(folder, SAMPLE_FILE), SAMPLE_FILE)
        for name, said in ((READING_FILE, voice.sentences), (CONSENT_FILE, voice.consent)):
            if said and os.path.isfile(os.path.join(folder, name)):
                pack.write(os.path.join(folder, name), name)


def read_voice_file(path: str) -> tuple[SavedVoice, dict[str, Any]]:
    """The voice a file holds, and everything its voice.json says. Raises ValueError or OSError."""
    try:
        with zipfile.ZipFile(path) as pack, _entry(pack, VOICE_FILE) as entry:
            data = json.loads(entry.read().decode("utf-8"))
        return read_voice(data), data
    except NewerFormat as error:
        raise ValueError(str(error)) from None
    except _DAMAGED as error:
        raise _damaged(path, error) from None


def unpack_sounds(path: str, voice: SavedVoice, folder: str) -> None:
    """Put a file's recordings into `folder`, and correct what `voice` says about them."""
    try:
        with zipfile.ZipFile(path) as pack:
            voice.seconds = round(_unpack(pack, SAMPLE_FILE, folder), 2)
            if voice.sentences and READING_FILE in pack.namelist():
                _unpack(pack, READING_FILE, folder)
            else:
                voice.sentences = []
            if voice.consent and CONSENT_FILE in pack.namelist():
                _unpack(pack, CONSENT_FILE, folder)
            else:
                voice.consent = {}
    except _DAMAGED as error:
        raise _damaged(path, error) from None


def _unpack(pack: zipfile.ZipFile, name: str, folder: str) -> float:
    """Write one recording and return its length in seconds, once it is what the format says."""
    target = os.path.join(folder, name)
    with _entry(pack, name) as entry, open(target, "wb") as fh:
        shutil.copyfileobj(entry, fh)
    sound = sf.info(target)
    if (sound.format, sound.subtype, sound.channels, sound.samplerate) != ("WAV", "PCM_16", 1, SAMPLE_RATE):
        raise ValueError(f"{name} isn't 16-bit mono sound at {SAMPLE_RATE} Hz")
    if sound.duration < 1:
        raise ValueError(f"{name} has no sound")
    return sound.duration


def _entry(pack: zipfile.ZipFile, name: str) -> Any:
    """One file in the pack, open for reading. Reading stops at the size checked here."""
    info = pack.getinfo(name)
    if info.file_size > _LIMITS[name] or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError(f"{name} is too large or packed in an unknown way")
    return pack.open(info)


def _damaged(path: str, reason: Exception) -> ValueError:
    """The message for the user; what exactly was wrong goes to the log."""
    _log.warning("%s can't be used as a voice: %r", path, reason)
    return ValueError(f"{os.path.basename(path)} isn't a voice file, or it is damaged.")


__all__ = ["VOICE_EXT", "read_voice_file", "unpack_sounds", "write_voice_file"]
