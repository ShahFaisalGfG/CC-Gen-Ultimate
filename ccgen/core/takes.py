# takes.py - keep every spoken line on disk, so a dub continues where it stopped
#
# A take is one line as it was spoken and fitted to its time. It is stored under a fingerprint of
# everything that shapes it: the text, the voice, the engine's quality, and how often the user
# asked for another try. Running a dub again reuses every take that still fits, so only new and
# changed lines are spoken.

import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import soundfile as sf

from ccgen.config.defaults import DubbingDefaults
from ccgen.utils.files import digest, read_json, replacing, write_json

_log = logging.getLogger(__name__)

TRACK_RATE = DubbingDefaults.TRACK_RATE


@dataclass
class Take:
    """One spoken version of a line, fitted to its slot."""

    clip: np.ndarray
    sped_up: bool = False
    trimmed: bool = False
    # The voice kept talking past the text and the extra speech was cut.
    ran_on: bool = False
    # How far the line check's transcript was from the text, and whether an earlier try was worse.
    error: float = 0.0
    retaken: bool = False


class TakeStore:
    """The takes of one dub, in one folder."""

    def __init__(self, folder: str) -> None:
        self._folder = folder

    def key(self, *parts: Any) -> str:
        """The name a line with these properties is stored under."""
        return digest(*parts)

    def audio_path(self, key: str) -> str:
        """Where a take's audio is."""
        return os.path.join(self._folder, f"{key}.flac")

    def holds(self, key: str) -> bool:
        """True when a take is stored under `key`, whether or not it still fits its line's time."""
        return os.path.isfile(self._info_path(key))

    def get(self, key: str, slot: int, room: int) -> Optional[Take]:
        """The stored take when it still fits a line's time of `slot` samples (at most `room`).

        A line spoken at normal speed fits any slot it is short enough for. One that was sped up
        or cut was made for one exact slot.
        """
        try:
            info = read_json(self._info_path(key))
            natural = not info["sped_up"] and not info["trimmed"]
            if not (natural and info["size"] <= slot) and (info["slot"], info["room"]) != (slot, room):
                return None
            clip, _ = sf.read(self.audio_path(key), dtype="float32")
            if clip.size != info["size"]:
                return None
            return Take(clip, info["sped_up"], info["trimmed"], info["ran_on"], info["error"], info["retaken"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, sf.SoundFileError) as error:
            _log.warning("A saved line couldn't be read and will be spoken again: %r", error)
            return None

    def put(self, key: str, slot: int, room: int, take: Take) -> None:
        """Save a take. The description goes last, so a half-written take is never used."""
        with replacing(self.audio_path(key)) as pending:
            sf.write(pending, np.clip(take.clip, -1.0, 1.0), TRACK_RATE, format="FLAC", subtype="PCM_16")
        write_json(self._info_path(key), {
            "size": int(take.clip.size), "slot": slot, "room": room, "sped_up": take.sped_up,
            "trimmed": take.trimmed, "ran_on": take.ran_on, "error": float(take.error), "retaken": take.retaken,
        })

    def count(self) -> int:
        """How many takes are stored."""
        return sum(name.endswith(".json") for name in os.listdir(self._folder)) if os.path.isdir(self._folder) else 0

    def prune(self, keep: set[str]) -> None:
        """Delete the takes that no line uses any more."""
        if not os.path.isdir(self._folder):
            return
        for name in os.listdir(self._folder):
            if os.path.splitext(name)[0] not in keep:
                try:
                    os.unlink(os.path.join(self._folder, name))
                except OSError as error:
                    _log.info("An old line was left on disk: %r", error)

    def _info_path(self, key: str) -> str:
        return os.path.join(self._folder, f"{key}.json")
