# mixdown.py - lay the new voice over the media's own music and effects
#
# The background comes from the source separation step, already without the original voices. The
# new speech is brought to about the loudness the original voices had, so the balance between
# voices and music stays the one the film was mixed with. Both files are read in blocks, so a long
# film never has to fit in memory.

import math
import os
import wave
from typing import Callable, Iterator, Optional

import numpy as np
import soundfile as sf

from ccgen.config.defaults import DubbingDefaults
from ccgen.core import Segment
from ccgen.utils.callbacks import JobCancelled

TRACK_RATE = DubbingDefaults.TRACK_RATE
_BLOCK = TRACK_RATE * 10
# "Quieter" keeps the music present but clearly under the voice.
QUIETER_DB = -9.0
# Matching never changes the speech by more than this, so a wrong measurement can't ruin a dub.
_MAX_MATCH_DB = 9.0
# Samples below this level are pauses and don't count towards how loud speech is.
_SPEECH_FLOOR = 0.01
# Peaks above this are rounded off instead of clipping.
_KNEE = 0.85


def background_gain(choice: str) -> float:
    """How loud the background plays for a background choice: 1 as it was, 0 not at all."""
    if choice == DubbingDefaults.BACKGROUND_REMOVE:
        return 0.0
    return 10 ** (QUIETER_DB / 20) if choice == DubbingDefaults.BACKGROUND_QUIETER else 1.0


def voice_level(audio: np.ndarray, rate: int, cues: list[Segment]) -> float:
    """How loud the voices are (RMS) during the cues of a mono recording, 0 when there are none.

    The middle of all cues' levels is taken, so one shout or one whisper doesn't decide it.
    """
    levels = []
    for cue in cues:
        level = _active_rms(audio[max(0, int(cue["start"] * rate)): max(0, int(cue["end"] * rate))])
        if level > 0:
            levels.append(level)
    return float(np.median(levels)) if levels else 0.0


def file_voice_level(path: str) -> float:
    """How loud the speech in a WAV file is (RMS), leaving out its pauses."""
    total, count = 0.0, 0
    for block in _blocks(path):
        active = block[np.abs(block) > _SPEECH_FLOOR]
        total += float(np.sum(np.square(active, dtype=np.float64)))
        count += active.size
    return math.sqrt(total / count) if count else 0.0


def matching_gain(speech: float, original: float) -> float:
    """What to multiply the new speech by to sit where the original voices did."""
    if speech <= 0 or original <= 0:
        return 1.0
    limit = 10 ** (_MAX_MATCH_DB / 20)
    return min(max(original / speech, 1 / limit), limit)


def mix(
    speech_path: str, background_path: str, output_path: str, speech_gain: float, bed_gain: float,
    progress: Optional[Callable[[int, int], None]] = None, cancelled: Optional[Callable[[], bool]] = None,
) -> None:
    """Write the speech over the background as a stereo 16-bit WAV, as long as the longer of the two."""
    with sf.SoundFile(speech_path) as speech, sf.SoundFile(background_path) as bed, \
            wave.open(output_path, "wb") as out:
        if speech.samplerate != TRACK_RATE or bed.samplerate != TRACK_RATE:
            raise ValueError(f"Both sounds must be at {TRACK_RATE} Hz to be mixed.")
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(TRACK_RATE)
        total = max(speech.frames, bed.frames)
        done = 0
        while done < total:
            if cancelled is not None and cancelled():
                raise JobCancelled()
            count = min(_BLOCK, total - done)
            block = _stereo(bed, count) * bed_gain + _stereo(speech, count) * speech_gain
            out.writeframes((_soften(block) * 32767).astype("<i2").tobytes())
            done += count
            if progress:
                progress(done, total)


def _stereo(source: sf.SoundFile, count: int) -> np.ndarray:
    """The next `count` frames as two channels, silent past the file's end."""
    block = source.read(count, dtype="float32", always_2d=True, fill_value=0.0)
    return np.repeat(block, 2, axis=1) if block.shape[1] == 1 else block[:, :2]


def _soften(block: np.ndarray) -> np.ndarray:
    """Round off peaks above the knee, so a loud word over loud music never crackles."""
    over = np.abs(block) > _KNEE
    if over.any():
        room = 1.0 - _KNEE
        peaks = block[over]
        block[over] = np.sign(peaks) * (_KNEE + room * np.tanh((np.abs(peaks) - _KNEE) / room))
    return block


def _active_rms(samples: np.ndarray) -> float:
    """Loudness of the samples that carry sound."""
    active = samples[np.abs(samples) > _SPEECH_FLOOR]
    return float(np.sqrt(np.mean(np.square(active, dtype=np.float64)))) if active.size else 0.0


def _blocks(path: str) -> Iterator[np.ndarray]:
    """A sound file's samples, a block at a time."""
    if os.path.getsize(path) == 0:
        return
    with sf.SoundFile(path) as source:
        yield from source.blocks(blocksize=_BLOCK, dtype="float32")
