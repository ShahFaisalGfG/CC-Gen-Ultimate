# voice_library.py - the voices the user saved, ready to use in any project
#
# A saved voice is a short, clean recording with what is said in it. Cloning engines build their
# own prompt from the two, so one saved voice works with every cloning engine and keeps working
# when an engine is replaced. Each voice also records that its owner agreed to it being used:
# a voice without that confirmation can't be saved.
#
# Every voice has a folder of its own: voice.json and sample.wav (48 kHz mono). A voice made with
# the guided recording also keeps everything that was read, in reading.wav, for engines that learn
# from more than a sample. A voice whose owner agreed to it being used outside the app has that sentence in
# consent.wav (consent.py); without it the voice can't be exported or spoken for other programs.
# voice_format.py says what is in the files.

import logging
import os
import shutil
import uuid
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Iterator, NamedTuple, Optional

import numpy as np
import soundfile as sf

from ccgen.core.audio import load_audio
from ccgen.core.consent import NEEDED, ConsentQuestion, new_question
from ccgen.core.voice_file import read_voice_file, unpack_sounds, write_voice_file
from ccgen.core.voice_format import (
    CONSENT_FILE,
    LIBRARY_PREFIX,
    READING_FILE,
    SAMPLE_FILE,
    SAMPLE_RATE,
    VOICE_FILE,
    VOICE_ID,
    SavedVoice,
    read_voice,
    voice_data,
)
from ccgen.engines.speech.base import ReferenceClip
from ccgen.utils.app_dirs import saved_voices_dir
from ccgen.utils.files import digest, file_stamp, read_json, replace_file, replacing, write_json

_log = logging.getLogger(__name__)

MAX_NAME_LENGTH = 60
MIN_SAMPLE_S = 3.0
# Cloning engines use at most about this much of a recording.
MAX_SAMPLE_S = 15.0
SOURCES = ("microphone", "file", "project")
_PEAK = 0.95
# The sentence a voice's owner was asked to read, until they have read it.
_QUESTION_FILE = "consent-question.json"
# A voice's folder while it is written, so a half-written one is never taken for a voice.
_UNFINISHED = ".new"
# Below this peak a recording is taken for silence.
_SILENT_PEAK = 0.01


class Reading(NamedTuple):
    """Everything a person read for a voice: the sound at SAMPLE_RATE, and each sentence in it with
    when it starts and ends."""

    audio: np.ndarray
    sentences: list[dict[str, Any]]


class VoiceLibrary:
    """The user's saved voices in one folder."""

    def __init__(self, folder: Optional[str] = None) -> None:
        self.folder = folder or saved_voices_dir()

    def voices(self) -> list[SavedVoice]:
        """Every saved voice by name. Folders that can't be read are left out and logged."""
        if not os.path.isdir(self.folder):
            return []
        found = []
        for name in os.listdir(self.folder):
            if VOICE_ID.fullmatch(name):
                try:
                    found.append(self._read(name))
                except (OSError, ValueError) as error:
                    _log.warning("The saved voice in %s can't be read: %r", name, error)
        return sorted(found, key=lambda v: v.name.casefold())

    def get(self, key: str) -> SavedVoice:
        """The voice named by an id, its "library:" key, or its name in any case. Raises ValueError."""
        wanted = key.removeprefix(LIBRARY_PREFIX)
        for voice in self.voices():
            if voice.id == wanted or voice.name.casefold() == wanted.casefold():
                return voice
        raise ValueError("That saved voice isn't on this PC any more. Choose another voice.")

    def sample_path(self, voice: SavedVoice) -> str:
        """The voice's recording."""
        return os.path.join(self.folder, voice.id, SAMPLE_FILE)

    def reading_path(self, voice: SavedVoice) -> str:
        """The recording of everything that was read for the voice ("" when it has none)."""
        path = os.path.join(self.folder, voice.id, READING_FILE)
        return path if voice.sentences and os.path.isfile(path) else ""

    def consent_question(self, key: str, language: str = "") -> ConsentQuestion:
        """The sentence this voice's owner has to read, in the voice's language or the one named. It stays the
        same until it was read or is asked for in another language, so a recording can be sent from elsewhere."""
        voice = self.get(key)
        path = os.path.join(self.folder, voice.id, _QUESTION_FILE)
        try:
            question = ConsentQuestion(**read_json(path))
            if language in ("", question.language):
                return question
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError) as error:
            _log.warning("The consent sentence of %s can't be read, so a new one is made: %r", voice.id, error)
        question = new_question(language or voice.language)
        write_json(path, asdict(question))
        return question

    def give_consent(self, key: str, audio: np.ndarray, heard: str, similar: float) -> SavedVoice:
        """Keep the recording (at SAMPLE_RATE) in which a voice's owner read their sentence."""
        voice, question = self.get(key), self.consent_question(key)
        folder = os.path.join(self.folder, voice.id)
        with replacing(os.path.join(folder, CONSENT_FILE)) as pending:
            sf.write(pending, audio, SAMPLE_RATE, subtype="PCM_16", format="WAV")
        voice.consent = {"text": question.text, "heard": heard, "similar": round(float(similar), 3), "given": _now()}
        self._update(voice)
        os.remove(os.path.join(folder, _QUESTION_FILE))
        return voice

    def note_engine(self, key: str, engine: str) -> None:
        """Remember that a voice engine speaks with a voice."""
        voice = self.get(key)
        if engine not in voice.engines:
            voice.engines.append(engine)
            try:
                self._update(voice)
            except OSError as error:
                _log.warning("%s couldn't be added to the voice %s: %r", engine, voice.id, error)

    def for_outside(self, key: str) -> SavedVoice:
        """The voice, for use outside the app. Raises ValueError without its owner's spoken consent."""
        voice = self.get(key)
        if not voice.consent:
            raise ValueError(NEEDED.format(name=voice.name))
        return voice

    def fingerprint(self, voice: SavedVoice) -> str:
        """Changes when the voice's recording or its text changes."""
        return digest(voice.id, voice.text, file_stamp(self.sample_path(voice))[1:])

    def reference(self, voice: SavedVoice, rate: int) -> ReferenceClip:
        """The recording and its words, as cloning engines take them."""
        return ReferenceClip(load_audio(self.sample_path(voice), rate), voice.words or None)

    def save(
        self, name: str, audio: np.ndarray, rate: int, words: list[dict[str, Any]], language: str,
        source: str, permission: bool, reading: Optional[Reading] = None, replaces: str = "",
    ) -> SavedVoice:
        """Add a voice from a mono recording and the words in it, or put it in the place of the
        voice `replaces` names, whose projects then speak with it. Raises ValueError with what to
        change when the recording, the name, or the permission isn't good enough."""
        old = self.get(replaces) if replaces else None
        name = self.checked_name(name, old.id if old else "")
        if not permission:
            raise ValueError("Confirm that you have permission to use this voice.")
        if source not in SOURCES:
            raise ValueError(f"Unknown source for a voice: {source}.")
        audio = np.asarray(audio, dtype=np.float32).ravel()
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if peak < _SILENT_PEAK:
            raise ValueError("The recording is silent. Check the microphone, or choose another recording.")
        if not words:
            raise ValueError("No clear speech was heard in the recording. Use one where only this person speaks.")
        if audio.size < MIN_SAMPLE_S * rate:
            raise ValueError(f"The recording is too short. Use at least {MIN_SAMPLE_S:g} seconds of clear speech.")
        now = _now()
        voice = SavedVoice(
            id=old.id if old else uuid.uuid4().hex[:12], name=name, language=language,
            text="".join(str(w["word"]) for w in words).strip(), seconds=round(audio.size / rate, 2),
            source=source, permission=now, created=now, words=list(words),
            sentences=list(reading.sentences) if reading else [],
        )
        with self._writing(os.path.join(self.folder, voice.id)) as unfinished:
            sf.write(os.path.join(unfinished, SAMPLE_FILE), _resample(audio * (_PEAK / peak), rate), SAMPLE_RATE,
                     subtype="PCM_16")
            if reading:
                sf.write(os.path.join(unfinished, READING_FILE), reading.audio, SAMPLE_RATE, subtype="PCM_16")
            write_json(os.path.join(unfinished, VOICE_FILE), voice_data(voice))
        return voice

    def rename(self, key: str, name: str) -> SavedVoice:
        """Give a saved voice another name."""
        voice = self.get(key)
        voice.name = self.checked_name(name, voice.id)
        self._update(voice)
        return voice

    def export(self, key: str, path: str) -> None:
        """Write a saved voice, with its recording, its words, and its owner's consent, to one file. Raises
        ValueError without that consent."""
        write_voice_file(os.path.join(self.folder, self.for_outside(key).id), path)

    def add_file(self, path: str) -> SavedVoice:
        """Add the voice in a file that export() wrote. It keeps its id, so projects that name it find
        it again. Raises ValueError when it can't be used or is here already."""
        voice, data = read_voice_file(path)
        folder = os.path.join(self.folder, voice.id)
        if os.path.isdir(folder):
            here = next((v.name for v in self.voices() if v.id == voice.id), "")
            raise ValueError(f"You already have this voice, called {here or voice.name}. Remove it first to take the file's copy.")
        voice.name = self._free_name(voice.name)
        with self._writing(folder) as unfinished:
            unpack_sounds(path, voice, unfinished)
            write_json(os.path.join(unfinished, VOICE_FILE), {**data, **voice_data(voice)})
        return voice

    def remove(self, key: str) -> None:
        """Delete a saved voice and its recording."""
        shutil.rmtree(os.path.join(self.folder, self.get(key).id))

    def checked_name(self, name: str, own_id: str = "") -> str:
        """The name without stray spaces; ValueError when it is empty, too long, or taken."""
        name = " ".join(name.split())
        if not name:
            raise ValueError("Give the voice a name.")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Use a name of at most {MAX_NAME_LENGTH} characters.")
        if any(v.name.casefold() == name.casefold() and v.id != own_id for v in self.voices()):
            raise ValueError(f"You already have a voice called {name}. Choose another name.")
        return name

    def _free_name(self, name: str) -> str:
        """The name, or "name (2)" when another voice has it."""
        name = " ".join(name.split())[:MAX_NAME_LENGTH].rstrip()
        taken = {v.name.casefold() for v in self.voices()}
        free, number = name, 2
        while free.casefold() in taken:
            ending = f" ({number})"
            free, number = name[:MAX_NAME_LENGTH - len(ending)].rstrip() + ending, number + 1
        return free

    @contextmanager
    def _writing(self, folder: str) -> Iterator[str]:
        """A new folder for a voice's files, which takes the place of `folder` once all are written."""
        unfinished = folder + _UNFINISHED
        shutil.rmtree(unfinished, ignore_errors=True)  # one that a crash left
        try:
            os.makedirs(unfinished)
            yield unfinished
            if os.path.isdir(folder):
                shutil.rmtree(folder)
            replace_file(unfinished, folder)
        except BaseException:
            shutil.rmtree(unfinished, ignore_errors=True)
            raise

    def _update(self, voice: SavedVoice) -> None:
        """Write what changed about a voice. What a newer version wrote about it stays."""
        path = os.path.join(self.folder, voice.id, VOICE_FILE)
        write_json(path, {**read_json(path), **voice_data(voice)})

    def _read(self, voice_id: str) -> SavedVoice:
        voice = read_voice(read_json(os.path.join(self.folder, voice_id, VOICE_FILE)))
        if voice.id != voice_id or not os.path.isfile(self.sample_path(voice)):
            raise ValueError("its files don't belong together")
        if voice.consent and not os.path.isfile(os.path.join(self.folder, voice_id, CONSENT_FILE)):
            voice.consent = {}  # without the recording nobody can hear that they agreed
        return voice


def _now() -> str:
    """The time as voice.json writes it."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def best_part(audio: np.ndarray, rate: int, segments: list[Any]) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """The stretch of a recording that says the most within MAX_SAMPLE_S, and its words, timed from
    the stretch's start. `segments` is the recording's transcript with word times; without any words
    the whole recording comes back."""
    words = [w for segment in segments for w in segment.get("words") or []]
    best: list[Any] = []
    first = 0
    for last, word in enumerate(words):
        while word["end"] - words[first]["start"] > MAX_SAMPLE_S:
            first += 1
        if _spoken_seconds(words[first: last + 1]) > _spoken_seconds(best):
            best = words[first: last + 1]
    if not best:
        return audio, []
    start = max(0.0, best[0]["start"] - 0.1)
    end = min(audio.size / rate, best[-1]["end"] + 0.2)
    part = audio[int(start * rate): int(end * rate)]
    return part, [{"word": w["word"], "start": w["start"] - start, "end": w["end"] - start} for w in best]


def _spoken_seconds(words: list[Any]) -> float:
    """How much of a run of words is speech rather than pauses."""
    return sum(w["end"] - w["start"] for w in words)


def _resample(audio: np.ndarray, rate: int) -> np.ndarray:
    """The recording at the library's rate."""
    if rate == SAMPLE_RATE:
        return audio
    length = max(1, round(audio.size * SAMPLE_RATE / rate))
    return np.interp(np.linspace(0, audio.size - 1, length), np.arange(audio.size), audio).astype(np.float32)
