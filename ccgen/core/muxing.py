# muxing.py - write a copy of the media whose voice is the new track
#
# Runs in-process with PyAV. Video, subtitles, fonts, chapters, and metadata are copied without
# re-encoding. The new audio replaces the original (REPLACE) or joins it as one more track (ADD).
# The copy keeps the source's own format wherever that format can hold the result, so an MP4 stays
# an MP4; anything else becomes Matroska, which holds nearly everything.

import logging
import os
import shutil
import tempfile
import wave
from dataclasses import dataclass
from typing import Any, Callable, Optional

import av
from av.stream import Disposition
import numpy as np

from ccgen.config.defaults import DubbingDefaults
from ccgen.core.audio import open_media
from ccgen.utils.callbacks import JobCancelled
from ccgen.utils.files import WORK_PREFIX, replace_file, replacing
from ccgen.utils.leftovers import noted

_log = logging.getLogger(__name__)

TRACK_RATE = DubbingDefaults.TRACK_RATE
# Encode the new audio this far ahead of the packets being copied, so the muxer can interleave.
_MUX_LEAD_S = 0.5
_FRAME = 1024
_BIT_RATE = 192_000
# FFmpeg's quicker way to encode AAC: 40 % less work on speech than its default, which is most of the time a long
# file takes to write, and at this bit rate with less noise.
_AAC_OPTIONS = {"aac_coder": "fast"}
# Containers tag tracks with ISO 639-2 codes.
_ISO_639_2 = {
    "ar": "ara", "de": "deu", "en": "eng", "es": "spa", "fr": "fra", "hi": "hin", "ja": "jpn",
    "ko": "kor", "pt": "por", "ru": "rus", "tr": "tur", "ur": "urd", "zh": "zho",
}
_MKV_SUBTITLES = frozenset({
    "subrip", "ass", "ssa", "webvtt", "hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle",
})


@dataclass(frozen=True)
class _Container:
    """What one file format is written with and can hold."""

    muxer: str
    codec: str
    subtitles: frozenset[str] = frozenset()
    attachments: bool = False
    # Cover art, stored as a picture stream.
    cover: bool = True


_MATROSKA = _Container("matroska", "aac", _MKV_SUBTITLES, attachments=True)
_MP4 = _Container("mp4", "aac", frozenset({"mov_text"}))
_CONTAINERS: dict[str, _Container] = {
    ".mkv": _MATROSKA,
    ".mka": _MATROSKA,
    ".mp4": _MP4,
    ".m4v": _MP4,
    ".m4a": _MP4,
    ".mov": _Container("mov", "aac", frozenset({"mov_text"})),
    ".webm": _Container("webm", "libopus", frozenset({"webvtt"}), cover=False),
    ".mp3": _Container("mp3", "libmp3lame"),
    ".flac": _Container("flac", "flac"),
    ".ogg": _Container("ogg", "libopus", cover=False),
}
_VIDEO_KEPT = frozenset({".mkv", ".mp4", ".m4v", ".mov", ".webm"})
_AUDIO_KEPT = frozenset({".m4a", ".mp3", ".flac", ".ogg", ".wav"})
FALLBACK_VIDEO_EXT = ".mkv"

CancelCheck = Callable[[], bool]
Progress = Optional[Callable[[int, int], None]]


@dataclass(frozen=True)
class NewAudio:
    """The audio to put into the media: a 16-bit WAV at TRACK_RATE and how its track is labelled."""

    wav_path: str
    title: str
    language: str
    # Take the original audio's place; otherwise the original tracks stay beside it.
    replace: bool = True
    # With the originals kept, whether players start with the new track.
    make_default: bool = False


def output_ext(media_path: str, replace: bool) -> str:
    """The format of the finished file: the source's own where it can hold the result, Matroska
    otherwise. Audio files keep their format when their one track is replaced; adding a track to
    an audio file needs Matroska audio."""
    ext = os.path.splitext(media_path)[1].lower()
    if has_video(media_path):
        return ext if ext in _VIDEO_KEPT else FALLBACK_VIDEO_EXT
    if not replace:
        return ".mka"
    return ext if ext in _AUDIO_KEPT else ".m4a"


def has_video(media_path: str) -> bool:
    """True when a file holds moving pictures (cover art doesn't count)."""
    with open_media(media_path) as container:
        return any(not s.disposition & Disposition.attached_pic for s in container.streams.video)


def media_seconds(path: str) -> Optional[float]:
    """How long a media file plays, in seconds, or None when its container doesn't say."""
    with open_media(path) as container:
        return _duration_seconds(container)


def write_media(
    media_path: str, audio: NewAudio, output_path: str, cancelled: Optional[CancelCheck] = None,
    progress: Progress = None,
) -> list[str]:
    """Write `output_path`: a copy of `media_path` with the new audio in it, in the format its
    extension names. Returns notes about source streams that format can't hold. `progress` is told
    each whole percent when the source says how long it is.

    The file appears only once complete, so a cancelled or failed run never leaves a partial one.
    """
    ext = os.path.splitext(output_path)[1].lower()
    container = _CONTAINERS.get(ext)
    if container is None:
        raise ValueError(f"Can't write {ext or 'this'} files. Choose MP4, MKV, or another common format.")
    notes: list[str] = []
    directory = os.path.dirname(os.path.abspath(output_path))
    fd, pending = tempfile.mkstemp(prefix=f"{WORK_PREFIX}dub-", suffix=ext, dir=directory)
    os.close(fd)
    try:
        with noted(pending):
            _write(media_path, audio, pending, container, notes, cancelled, progress)
            replace_file(pending, output_path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)
    return notes


def write_sound(wav_path: str, output_path: str, language: str, cancelled: Optional[CancelCheck] = None) -> None:
    """Write a spoken track (16-bit WAV at TRACK_RATE) as the sound file the extension names."""
    if os.path.splitext(output_path)[1].lower() == ".wav":
        with replacing(output_path) as pending:
            shutil.copyfile(wav_path, pending)
    else:
        write_media(wav_path, NewAudio(wav_path, "", language), output_path, cancelled)


def _write(
    media_path: str, audio: NewAudio, pending: str, container: _Container, notes: list[str],
    cancelled: Optional[CancelCheck], progress: Progress,
) -> None:
    """Copy the source's streams and encode the new audio beside them into `pending`."""
    options = {"movflags": "+faststart"} if container.muxer in ("mp4", "mov") else {}
    with open_media(media_path) as source, av.open(pending, "w", format=container.muxer, options=options) as target, \
            wave.open(audio.wav_path, "rb") as wav:
        target.metadata.update(source.metadata)
        copied = _copy_streams(source, target, container, audio, notes)
        stream = _add_audio_stream(target, container, audio, wav.getnchannels())
        _copy_chapters(source, target)
        seconds = _duration_seconds(source)
        limit = int(seconds * TRACK_RATE) if seconds is not None else None
        # Copied packets keep the source's timestamps, which often don't start at zero (.ts and
        # .m2ts files usually start a second or more in), while cue times count from the file's
        # start (see core/audio.py). The new audio starts there too, to stay in sync.
        start = int((source.start_time or 0) / av.time_base * TRACK_RATE) if copied else 0
        encoder = _AudioEncoder(wav, stream, target, limit, start, progress)
        # demux() without streams would read them all, so a source with nothing to copy is skipped.
        for packet in source.demux(*(source.streams[i] for i in copied)) if copied else ():
            if cancelled is not None and cancelled():
                raise JobCancelled()
            if packet.dts is None:
                continue
            if packet.time_base is not None:
                encoder.encode_until(float(packet.dts * packet.time_base) + _MUX_LEAD_S)
            packet.stream = copied[packet.stream.index]
            target.mux(packet)
        encoder.finish(cancelled)


def _add_audio_stream(target: Any, container: _Container, audio: NewAudio, channels: int) -> Any:
    """Add the new audio's track, labelled with its title and language."""
    options = _AAC_OPTIONS if container.codec == "aac" else None
    layout = "stereo" if channels == 2 else "mono"
    stream = target.add_stream(container.codec, rate=TRACK_RATE, options=options, layout=layout)
    if container.codec != "flac":
        stream.bit_rate = _BIT_RATE
    stream.metadata["title"] = audio.title
    stream.metadata["language"] = _ISO_639_2.get(audio.language, "und")
    flags = Disposition.dub
    if audio.replace or audio.make_default:
        flags |= Disposition.default
    # PyAV reads dispositions as flags but only accepts the raw integer when setting one; its type
    # stubs mark the attribute read-only although the setter exists.
    stream.disposition = flags.value
    return stream


def _copy_streams(
    source: Any, target: Any, container: _Container, audio: NewAudio, notes: list[str],
) -> dict[int, Any]:
    """Add a copy of every source stream that is kept and fits; return {source index: copy}."""
    copied: dict[int, Any] = {}
    for stream in source.streams:
        if not _is_kept(stream, container, audio.replace, notes):
            continue
        copy = target.add_stream_from_template(stream)
        copy.metadata.update(stream.metadata)
        disposition = stream.disposition
        if audio.make_default and stream.type == "audio":
            disposition &= ~Disposition.default
        copy.disposition = disposition.value
        if stream.type != "attachment":
            copied[stream.index] = copy
    return copied


def _is_kept(stream: Any, container: _Container, replace: bool, notes: list[str]) -> bool:
    """Whether a source stream goes into the copy; noted when only the format rules it out."""
    if stream.type == "audio":
        return not replace
    if stream.type == "video":
        return container.cover or not stream.disposition & Disposition.attached_pic
    if stream.type == "attachment":
        return container.attachments
    if stream.type != "subtitle":
        return False
    codec = stream.codec_context.name
    if codec in container.subtitles:
        return True
    notes.append(f"Subtitle track {stream.index} ({codec}) was not copied: "
                 f"the {container.muxer.upper()} format can't store it.")
    return False


class _AudioEncoder:
    """Encodes the new audio on demand, padded with silence to the source's length."""

    def __init__(
        self, wav: wave.Wave_read, stream: Any, target: Any, limit: Optional[int], start: int, progress: Progress,
    ) -> None:
        self._wav = wav
        self._channels = wav.getnchannels()
        self._stream = stream
        self._target = target
        self._limit = limit
        self._start = start
        self._progress = progress
        self._percent = 0
        self._samples = 0
        self._done = False

    def encode_until(self, seconds: float) -> None:
        """Encode audio up to `seconds` into the track."""
        while not self._done and self._start + self._samples < seconds * TRACK_RATE:
            self._encode_chunk()

    def finish(self, cancelled: Optional[CancelCheck] = None) -> None:
        """Encode whatever remains (up to the source's length) and flush the encoder."""
        while not self._done:
            if cancelled is not None and cancelled():
                raise JobCancelled()
            self._encode_chunk()
        for packet in self._stream.encode(None):
            self._target.mux(packet)

    def _encode_chunk(self) -> None:
        count = _FRAME
        if self._limit is not None:
            count = min(count, self._limit - self._samples)
        pcm = self._wav.readframes(count) if count > 0 else b""
        if not pcm and count > 0 and self._limit is not None:
            # Speech ended before the media did: pad so both tracks are equally long.
            pcm = bytes(2 * self._channels * count)
        if not pcm:
            self._done = True
            return
        # Packed samples: one row holding every channel interleaved.
        samples = np.frombuffer(pcm, dtype="<i2").reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="stereo" if self._channels == 2 else "mono")
        frame.sample_rate = TRACK_RATE
        frame.pts = self._start + self._samples
        self._samples += samples.shape[1] // self._channels
        for packet in self._stream.encode(frame):
            self._target.mux(packet)
        percent = 100 * self._samples // self._limit if self._limit else 0
        if self._progress and percent > self._percent:
            self._percent = percent
            self._progress(percent, 100)


def _copy_chapters(source: Any, target: Any) -> None:
    """Carry chapter markers over; a container without chapters is left as is."""
    try:
        chapters = source.chapters()
        if chapters:
            target.set_chapters(chapters)
    except (AttributeError, ValueError, av.FFmpegError):
        _log.debug("Chapters were not copied", exc_info=True)


def _duration_seconds(container: Any) -> Optional[float]:
    """Source length in seconds, or None when unknown."""
    if container.duration is not None and container.duration > 0:
        return container.duration / av.time_base
    lengths = [
        float(s.duration * s.time_base) for s in container.streams
        if s.duration is not None and s.time_base is not None
    ]
    return max(lengths) if lengths else None
