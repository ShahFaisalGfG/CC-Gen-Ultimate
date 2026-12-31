# recording_checks.py - tell whether a recording is good enough to clone a voice from
#
# A clone copies what it hears: hiss, a fan, a clipped shout. sound_problem measures the sound
# itself, takes a few milliseconds, and answers in one plain sentence that says what to do.
# words_problem compares what speech recognition heard with the text that was to be read.

import numpy as np

from ccgen.engines.speech.line_check import character_error_rate, normalize

_FRAME_S = 0.05
_FLOOR_DB = -100.0
# A room louder than this is heard behind the voice.
_LOUD_ROOM_DB = -42.0
# Speech this quiet loses itself in the microphone's own noise once it is made louder.
_QUIET_VOICE_DB = -40.0
# How far speech has to stand out from the sound between its words; with less, the noise is heard in
# the clone too.
_MIN_CLEARANCE_DB = 22.0
# Samples at the top of the scale: a few are a loud syllable, more are heard as a crackle.
_CLIPPED = 0.985
_MAX_CLIPPED_PART = 0.001
_MIN_SPEECH_S = 1.0
# A sentence read in five seconds takes a slow reader eight; longer means they stopped on the way.
_MAX_SPEECH_S = 12.0
# Speech recognition mishears a few letters of good speech, more so in Hindi and Urdu.
_WRONG_WORDS = 0.45
# With less than this of the sentence's letters heard, a part of it is missing.
_WHOLE = 0.75
# Letters a second no one reads clearly, a quarter above the quickest sentence of a stock voice;
# languages that write more in a letter reach fewer.
_RUSHED = 26.0
_RUSHED_IN = {"ar": 17.0, "hi": 20.0, "ja": 12.0, "ko": 9.5, "ur": 18.0, "zh": 8.5}

SILENT = "Nothing was heard. Check the microphone."
CLIPPED = "Too loud. Move back a little."
QUIET = "Too quiet. Come closer to the microphone."
NOISY = "There is noise in the background. Find a quieter place."
SHORT = "That was too short. Read the whole sentence."
SLOW = "That took long. Read it in one go."
TWO_VOICES = "More than one person speaks in the recording. The one who speaks most was saved."
RUSHED = "That was fast. Read it a little slower."
INCOMPLETE = "A part of the sentence is missing. Read all of it."
OTHER_WORDS = "Something else was heard. Read the sentence as it is written."
LOUD_ROOM = "This room is loud. Switch off fans and music, or close the window."

# The same about a finished recording that somebody chose, which can't be spoken again.
FILE_NOTES = {
    CLIPPED: "The recording is too loud and crackles. The clone will sound rough too.",
    QUIET: "The recording is very quiet. A louder one makes a better clone.",
    NOISY: "There is noise behind the voice. A recording from a quiet place makes a better clone.",
}


def level_db(sound: np.ndarray) -> float:
    """How loud a piece of sound is on average, in dB below full scale."""
    return max(_FLOOR_DB, float(10 * np.log10(np.mean(np.square(sound, dtype=np.float64)) + 1e-12))) if sound.size else _FLOOR_DB


def _levels(audio: np.ndarray, rate: int) -> np.ndarray:
    """The loudness of each twentieth of a second, in dB below full scale."""
    size = max(1, int(_FRAME_S * rate))
    count = audio.size // size
    if not count:
        return np.full(1, _FLOOR_DB)
    frames = audio[: count * size].reshape(count, size).astype(np.float64)
    return np.maximum(_FLOOR_DB, 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-12))


def room_level(audio: np.ndarray, rate: int) -> float:
    """How loud a room is while nobody speaks, in dB below full scale."""
    return float(np.median(_levels(audio, rate)))


def room_problem(audio: np.ndarray, rate: int) -> str:
    """What to do about a loud room ("" for a quiet one)."""
    return LOUD_ROOM if room_level(audio, rate) > _LOUD_ROOM_DB else ""


def speech_span(audio: np.ndarray, rate: int) -> tuple[int, int]:
    """Where speech starts and ends in a recording, in samples; (0, 0) when there is none."""
    levels = _levels(audio, rate)
    voice, quiet = np.percentile(levels, 95), np.percentile(levels, 10)
    if voice <= _QUIET_VOICE_DB - 15:
        return 0, 0
    # Halfway between the room and the voice, and never so far down that a breath counts.
    loud = np.flatnonzero(levels > max(voice - 30.0, (voice + quiet) / 2))
    size = max(1, int(_FRAME_S * rate))
    return int(loud[0]) * size, min(audio.size, (int(loud[-1]) + 1) * size)


def speech_seconds(audio: np.ndarray, rate: int) -> float:
    """How long somebody speaks in a recording, from the first word to the last."""
    start, end = speech_span(audio, rate)
    return (end - start) / rate


def sound_problem(audio: np.ndarray, rate: int) -> str:
    """What is wrong with how a voice was recorded, as something to do ("" when it is good)."""
    if not audio.size or float(np.max(np.abs(audio))) < 0.003:
        return SILENT
    if float(np.mean(np.abs(audio) >= _CLIPPED)) > _MAX_CLIPPED_PART:
        return CLIPPED
    levels = _levels(audio, rate)
    voice, between = float(np.percentile(levels, 95)), float(np.percentile(levels, 10))
    if voice < _QUIET_VOICE_DB:
        return QUIET
    return NOISY if voice - between < _MIN_CLEARANCE_DB else ""


def sentence_problem(audio: np.ndarray, rate: int, longest: float = _MAX_SPEECH_S) -> str:
    """What is wrong with the sound of one sentence read aloud, before anyone listens to its words."""
    problem = sound_problem(audio, rate)
    if problem:
        return problem
    seconds = speech_seconds(audio, rate)
    if seconds < _MIN_SPEECH_S:
        return SHORT
    return SLOW if seconds > longest else ""


def words_problem(heard: str, text: str, language: str, seconds: float) -> str:
    """What is wrong with the words heard in `seconds` of speech ("" when the text was read)."""
    said, letters = (len(normalize(words, language).replace(" ", "")) for words in (heard, text))
    if not said:
        return OTHER_WORDS
    if said < _WHOLE * letters:
        return INCOMPLETE
    if character_error_rate(heard, text, language) > _WRONG_WORDS:
        return OTHER_WORDS
    return RUSHED if letters / max(seconds, 0.1) > _RUSHED_IN.get(language, _RUSHED) else ""
