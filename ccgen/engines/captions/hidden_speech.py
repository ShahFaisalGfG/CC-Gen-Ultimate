# hidden_speech.py - finds the parts of a recording where loud sound hides speech from the voice detector
#
# Silero marks what it is sure is speech, and Whisper hears only that. Under a film's music or effects it is
# seldom sure, and those lines were lost: 91 of the 335 words in a 12-minute film. It still gives a weak sign
# near a voice, and none in music or effects alone, so where loud sound near such a sign was left out,
# Whisper listens to everything around the signs instead (24 words lost, and none made up in four pieces of
# music). A plain talk is heard as before: cutting its pauses out keeps a few more words.

from typing import Any, NamedTuple, Optional

import numpy as np
from faster_whisper.vad import get_vad_model

from ccgen.config.defaults import AudioDefaults

_FRAME = 512  # the samples behind each of the detector's answers
_FRAME_S = _FRAME / AudioDefaults.SAMPLE_RATE
_SURE, _WEAK = 0.5, 0.05
_AROUND_S = 3.0  # listened to on both sides of a weak sign
_JOIN_S = 1.0  # stretches this close are heard as one
_TAKEN_S = 0.5  # what the detector's own filter keeps on both sides of speech
_LOUD_DB = 20.0  # hides speech when it is at most this much below the speech
_QUIET_DB = -50.0  # and never when it is quieter than this
_USUAL_DB = -30.0  # taken as the speech's level when none was found
_HIDDEN_S = 2.0  # less than this is a breath or a door
# In music Whisper writes a stray "You" now and then: it says itself that there may be no speech, and is
# unsure of the word. A real line has at most one of the two.
_NO_SPEECH, _UNSURE = 0.6, -0.5


class HiddenSpeech(NamedTuple):
    """What to listen to where the voice detector misses speech."""

    stretches: list[float]  # each one's start and end, in seconds
    clear: np.ndarray  # the speech the detector is sure of, which tells the language


def is_made_up(segment: Any) -> bool:
    """True for a line of faster-whisper's that it heard in music alone."""
    return segment.no_speech_prob > _NO_SPEECH and segment.avg_logprob < _UNSURE


def _widen(frames: np.ndarray, seconds: float) -> np.ndarray:
    """Mark the frames within `seconds` of a marked one too."""
    reach = 2 * round(seconds / _FRAME_S) + 1
    return np.convolve(frames, np.ones(reach), mode="full")[reach // 2:][:frames.size] > 0.5


def _stretches(frames: np.ndarray) -> list[tuple[int, int]]:
    """The first frame of each marked stretch, and the one after its last."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], frames.astype(np.int8), [0]))))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def find_hidden_speech(samples: np.ndarray) -> Optional[HiddenSpeech]:
    """What to listen to in these 16 kHz samples when loud sound hides speech in them; None when the voice
    detector finds what there is."""
    count = samples.size // _FRAME
    if count == 0:
        return None
    frames = samples[:count * _FRAME]
    signs = np.asarray(get_vad_model()(frames)).ravel()[:count]
    near = _widen(signs > _WEAK, _AROUND_S)
    if not near.any():
        return None
    level = 10 * np.log10(np.mean(frames.reshape(-1, _FRAME) ** 2, axis=1) + 1e-12)
    sure = signs > _SURE
    speech = float(np.median(level[sure])) if sure.any() else _USUAL_DB
    taken = _widen(sure, _TAKEN_S)
    left_out = near & ~taken & (level > max(speech - _LOUD_DB, _QUIET_DB))
    # Only sound that goes on: at least 0.8 s of each second.
    second = round(1 / _FRAME_S)
    steady = np.convolve(left_out, np.ones(second), mode="same") >= 0.8 * second
    if np.count_nonzero(steady & left_out) * _FRAME_S < _HIDDEN_S:
        return None
    stretches: list[float] = []
    for first, end in _stretches(near):
        if stretches and first * _FRAME_S <= stretches[-1] + _JOIN_S:
            stretches[-1] = end * _FRAME_S
        else:
            stretches += [first * _FRAME_S, end * _FRAME_S]
    return HiddenSpeech(stretches, frames[np.repeat(taken, _FRAME)])
