# voice_format.py - how a saved voice is written: the folder in the library (docs/voice-format.md)
#
# Other programs may read these files, so what is in them only grows. FORMAT rises when an older version
# couldn't read a voice correctly any more; a new field alone doesn't raise it.

import math
import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from ccgen.config.defaults import DubbingDefaults

FORMAT = 1
VOICE_FILE = "voice.json"
SAMPLE_FILE = "sample.wav"
READING_FILE = "reading.wav"
CONSENT_FILE = "consent.wav"
SAMPLE_RATE = DubbingDefaults.TRACK_RATE
VOICE_ID = re.compile(r"[0-9a-f]{12}")

# How a saved voice is named in settings and jobs: "library:<id>".
LIBRARY_PREFIX = DubbingDefaults.VOICE_LIBRARY_PREFIX
_TEXTS = ("id", "name", "language", "text", "source", "permission", "created")


class NewerFormat(ValueError):
    """The voice was written by a newer version, in a way this one can't read."""


@dataclass
class SavedVoice:
    """One voice in the library."""

    id: str
    name: str
    language: str
    # What is said in the sample, word for word.
    text: str
    seconds: float
    source: str
    # When the user confirmed that the voice's owner agreed to it being used.
    permission: str
    created: str
    words: list[dict[str, Any]] = field(default_factory=list)
    # The sentences in reading.wav, each with its text, start, and end (none without a reading).
    sentences: list[dict[str, Any]] = field(default_factory=list)
    # The person's own words in consent.wav that the voice may be used outside the app: what they read
    # (`text`), what was `heard`, how `similar` the two recordings are, and when it was `given`.
    consent: dict[str, Any] = field(default_factory=dict)
    # The voice engines that spoke with this voice, for what their speech may be used for.
    engines: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        """How settings and jobs name this voice."""
        return f"{LIBRARY_PREFIX}{self.id}"


def voice_data(voice: SavedVoice) -> dict[str, Any]:
    """What voice.json says about a voice."""
    return {"format": FORMAT, **asdict(voice)}


def read_voice(data: Any) -> SavedVoice:
    """The voice a voice.json describes. Fields this version doesn't know are left out.

    Raises NewerFormat, or ValueError when something is missing or isn't what the format says.
    """
    if not isinstance(data, dict):
        raise ValueError("voice.json isn't an object")
    written = data.get("format", 1)  # the first voices were saved without it
    if not isinstance(written, int) or isinstance(written, bool) or written < 1:
        raise ValueError("voice.json has no valid format number")
    if written > FORMAT:
        raise NewerFormat("This voice was saved by a newer version of CC-Gen-Ultimate. Update the app to use it.")
    known = {f.name for f in fields(SavedVoice)}
    given = {key: value for key, value in data.items() if key in known}
    for name in _TEXTS:
        if not isinstance(given.get(name), str):
            raise ValueError(f"voice.json has no {name}")
    if not VOICE_ID.fullmatch(given["id"]):
        raise ValueError("voice.json has no valid id")
    if not given["name"].strip() or not given["permission"]:
        raise ValueError("voice.json has no name or no permission")
    if not _is_time(given.get("seconds")):
        raise ValueError("voice.json has no length")
    _check_timed(given.get("words", []), "word")
    _check_timed(given.get("sentences", []), "text")
    consent = given.get("consent", {})
    if not isinstance(consent, dict) or consent and not all(isinstance(consent.get(k), str) for k in ("text", "given")):
        raise ValueError("voice.json has a consent without its text or its time")
    engines = given.get("engines", [])
    if not isinstance(engines, list) or not all(isinstance(engine, str) for engine in engines):
        raise ValueError("voice.json has an engine without a name")
    return SavedVoice(**given)


def _check_timed(rows: Any, text: str) -> None:
    """Check a list of words or sentences, each with its text and when it starts and ends."""
    fine = isinstance(rows, list) and all(
        isinstance(row, dict) and isinstance(row.get(text), str) and _is_time(row.get("start"))
        and _is_time(row.get("end")) and row["start"] <= row["end"] for row in rows)
    if not fine:
        raise ValueError(f"voice.json has a {text} without its time")


def _is_time(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


__all__ = ["CONSENT_FILE", "FORMAT", "LIBRARY_PREFIX", "NewerFormat", "READING_FILE", "SAMPLE_FILE", "SAMPLE_RATE", "SavedVoice",
           "VOICE_FILE", "VOICE_ID", "read_voice", "voice_data"]
