# audio.py - read the sound of any video or audio file
#
# Decoding runs in-process through PyAV (the FFmpeg libraries bundled with faster-whisper),
# so the app needs no separate ffmpeg install, no subprocess, and no temporary WAV file.
#
# Sound is read on the file's own clock, the one its player and its subtitles use. Silence stands
# where the audio track starts later than the picture, has a gap, or is damaged, so everything that
# follows keeps its time.

import logging
import os
from typing import Any, Callable, Iterator, Optional

import av
import numpy as np

from ccgen.config.defaults import AudioDefaults

_log = logging.getLogger(__name__)

# Smaller differences between a track's times and its samples are rounding.
_GAP_S = 0.05
# Longest gap believed in a file that doesn't say how long it is.
_LONGEST_GAP_S = 60.0
# Damage shorter than this is common at the edges of healthy files, so nobody is told.
_LOST_S = 1.0

Warn = Callable[[str], None]


def open_media(path: str) -> Any:
    """Open a media file for reading, whatever encoding its tags are in."""
    return av.open(path, metadata_errors="ignore")


def has_sound(path: str) -> bool:
    """True when a media file has an audio track."""
    with open_media(path) as container:
        return bool(container.streams.audio)


def load_audio(
    input_path: str, sample_rate: int = AudioDefaults.SAMPLE_RATE, warn: Optional[Warn] = None,
) -> np.ndarray:
    """Return the file's audio as mono float32 samples at `sample_rate` (16 kHz for Whisper).

    Damaged sound is reported through `warn`. Raises FileNotFoundError for a missing file and
    RuntimeError with a readable message when the file has no audio track or is not a media file.
    """
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")
    name = os.path.basename(input_path)
    sound, size = np.empty(sample_rate, dtype=np.float32), 0
    try:
        for block in sound_blocks(input_path, sample_rate, "mono", "s16", warn):
            end = size + block.shape[1]
            if end > sound.size:
                sound = np.concatenate([sound[:size], np.empty(max(end - size, size // 2), dtype=np.float32)])
            sound[size:end] = block[0]
            size = end
    except av.FFmpegError as e:
        raise RuntimeError(f"{name} could not be read as audio or video ({e.strerror or e}).") from e
    if size == 0:
        raise RuntimeError(f"{name} contains no audio.")
    return sound[:size] / 32768.0


def sound_blocks(
    path: str, rate: int, layout: str, sample_format: str, warn: Optional[Warn] = None,
) -> Iterator[np.ndarray]:
    """The first audio track in blocks of about a second, each channels x samples.

    Raises RuntimeError for a file without one, and FFmpegError when nothing in it can be read.
    """
    name = os.path.basename(path)
    with open_media(path) as container:
        if not container.streams.audio:
            raise RuntimeError(f"{name} has no audio track.")
        stream = container.streams.audio[0]
        begins = (container.start_time or 0) / av.time_base
        length = container.duration / av.time_base if container.duration else None
        packets = _Packets(container, stream)
        resampler = _Resampler(rate, layout, sample_format)
        waiting: list[np.ndarray] = []
        clock = 0.0
        for frame in packets.frames():
            at = clock if frame.time is None else frame.time - begins
            if _GAP_S < at - clock and at <= (clock + _LONGEST_GAP_S if length is None else length):
                waiting += resampler.silence(at - clock)
                clock = at
            clock += frame.samples / frame.sample_rate
            waiting += resampler.convert(frame)
            if sum(block.shape[1] for block in waiting) >= rate:
                yield np.concatenate(waiting, axis=1)
                waiting = []
        waiting += resampler.convert(None)
        if waiting:
            yield np.concatenate(waiting, axis=1)
        if stream.duration and stream.time_base:
            packets.lost = max(packets.lost, float(stream.duration * stream.time_base) - clock)
        if warn is not None and packets.damaged and packets.lost >= _LOST_S:
            warn(f"Part of the sound in {name} is damaged, so words may be missing there.")


class _Packets:
    """A track's packets, read past the damaged ones."""

    def __init__(self, container: Any, stream: Any) -> None:
        self._container = container
        self._stream = stream
        self.damaged = False
        # Seconds of sound in the packets that couldn't be read.
        self.lost = 0.0

    def frames(self) -> Iterator[Any]:
        """Every frame that can be decoded. Raises FFmpegError when there is none."""
        read = False
        failure: Optional[Exception] = None
        packets = self._container.demux(self._stream)
        while True:
            packet = None
            try:
                packet = next(packets, None)
                if packet is None:
                    break
                frames = packet.decode()
            except av.FFmpegError as error:
                if not self.damaged:
                    _log.warning("Damaged sound in %s: %r", os.path.basename(self._container.name), error)
                self.damaged, failure = True, error
                if packet is None:
                    break  # the file can't be read any further
                if packet.duration and packet.time_base:
                    self.lost += float(packet.duration * packet.time_base)
                continue
            for frame in frames:
                read = True
                yield frame
        if failure is not None and not read:
            raise failure


class _Resampler:
    """Converts frames to one rate, layout, and format, also when a track changes its own midway."""

    def __init__(self, rate: int, layout: str, sample_format: str) -> None:
        self._wanted = {"format": sample_format, "layout": layout, "rate": rate}
        self._current: Any = None
        self._source: Any = None

    def convert(self, frame: Any) -> list[np.ndarray]:
        """The samples of a frame, or what is left after the last one (None)."""
        left: list[np.ndarray] = []
        source = None if frame is None else (frame.format.name, frame.layout.name, frame.sample_rate)
        if source != self._source:
            if self._current is not None:
                left = [piece.to_ndarray() for piece in self._current.resample(None)]
            self._current = None if frame is None else av.AudioResampler(**self._wanted)
            self._source = source
        if frame is None:
            return left
        return left + [piece.to_ndarray() for piece in self._current.resample(frame)]

    def silence(self, seconds: float) -> list[np.ndarray]:
        """Silent samples, in the converted form."""
        form = av.AudioFrame(self._wanted["format"], self._wanted["layout"], 1).to_ndarray()
        return [np.zeros((form.shape[0], round(seconds * self._wanted["rate"])), dtype=form.dtype)]
