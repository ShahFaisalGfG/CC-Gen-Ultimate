# base.py - take the voices out of a soundtrack of any length
#
# The soundtrack is read, separated, and written a window at a time, so a film never has to fit in
# memory. Windows overlap and are cross-faded, which hides their edges. A model is only asked about
# windows somebody speaks in; the rest of the soundtrack is background already and is copied.

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from typing import Callable, Optional

import av
import numpy as np
import soundfile as sf

from ccgen.core.audio import open_media, sound_blocks
from ccgen.utils.callbacks import JobCancelled
from ccgen.utils.files import replacing

RATE = 48000
CHANNELS = 2
WINDOW_S = 8.0
OVERLAP_S = 1.0
# Speech is looked for this far around the subtitle times, which can be a little off.
SPEECH_PAD_S = 0.75

StatusCb = Optional[Callable[[str], None]]
ProgressCb = Optional[Callable[[int, int], None]]
Spans = Optional[Sequence[tuple[float, float]]]


class Separator(ABC):
    """Finds the voices in a stereo soundtrack at RATE."""

    @abstractmethod
    def load(self, status_cb: StatusCb = None, progress_num_cb: ProgressCb = None) -> None:
        """Download (first use) and load the model."""

    @abstractmethod
    def voices(self, sound: np.ndarray) -> np.ndarray:
        """The voices in one window (samples x channels), in the same shape."""

    def write_background(
        self, media_path: str, path: str, progress: ProgressCb = None,
        cancelled: Callable[[], bool] = lambda: False, speech: Spans = None,
    ) -> None:
        """Write the media's sound without its voices to the FLAC file `path`.

        `speech` lists when somebody speaks, in seconds; None looks for voices everywhere.
        """
        window, overlap = int(WINDOW_S * RATE), int(OVERLAP_S * RATE)
        ramp = np.linspace(0.0, 1.0, overlap, endpoint=False, dtype=np.float32)[:, None]
        total = _length(media_path)
        with replacing(path) as pending:
            with sf.SoundFile(pending, "w", RATE, CHANNELS, format="FLAC", subtype="PCM_24") as out:
                tail: Optional[np.ndarray] = None
                done = 0
                for sound, last in _windows(media_path, window, overlap):
                    if cancelled():
                        raise JobCancelled()
                    background = sound
                    if _speaks(speech, done / RATE, (done + len(sound)) / RATE):
                        background = sound - self.voices(sound)
                    if tail is not None:
                        shared = min(overlap, len(background))
                        background = background.copy()
                        background[:shared] = tail[:shared] * (1 - ramp[:shared]) + background[:shared] * ramp[:shared]
                    keep = len(background) if last else len(background) - overlap
                    out.write(np.clip(background[:keep], -1.0, 1.0))
                    tail = background[keep:]
                    done += keep
                    if progress and total:
                        progress(min(done, total), total)


def _speaks(speech: Spans, start: float, end: float) -> bool:
    if speech is None:
        return True
    return any(a - SPEECH_PAD_S < end and b + SPEECH_PAD_S > start for a, b in speech)


def _length(media_path: str) -> int:
    """The soundtrack's length in samples at RATE, 0 when the file doesn't say."""
    with open_media(media_path) as container:
        return int((container.duration or 0) / av.time_base * RATE)


def _windows(media_path: str, window: int, overlap: int) -> Iterator[tuple[np.ndarray, bool]]:
    """Windows of the soundtrack, each starting with the last `overlap` samples of the one before;
    the flag marks the last one."""
    buffer = np.zeros((0, CHANNELS), dtype=np.float32)
    for block in sound_blocks(media_path, RATE, "stereo", "fltp"):
        buffer = np.concatenate([buffer, block.T])
        # More than a window has to be there, or the last one would only be known afterwards.
        while len(buffer) > window:
            yield buffer[:window], False
            buffer = buffer[window - overlap:]
    if len(buffer):
        yield buffer, True
