# microphone.py - the sound of a microphone as it comes in
#
# The microphone stays open while a page listens, so a recording starts without losing its first
# word. The sound is only kept in memory, and only what the caller asks for leaves this file.

import logging
from typing import Any, Optional

import numpy as np
from PySide6.QtCore import QIODevice, QObject, Signal
from PySide6.QtMultimedia import QAudio, QAudioDevice, QAudioFormat, QAudioSource, QMediaDevices

_log = logging.getLogger(__name__)

_RATE = 48_000
_SAMPLES = {
    QAudioFormat.SampleFormat.UInt8: (np.uint8, 128.0, 128.0),
    QAudioFormat.SampleFormat.Int16: (np.int16, 0.0, 32768.0),
    QAudioFormat.SampleFormat.Int32: (np.int32, 0.0, 2147483648.0),
    QAudioFormat.SampleFormat.Float: (np.float32, 0.0, 1.0),
}


def microphones() -> list[dict[str, str]]:
    """The connected microphones as {label, code}, the system's own choice first."""
    chosen = QMediaDevices.defaultAudioInput()
    found = sorted(QMediaDevices.audioInputs(), key=lambda device: device != chosen)
    return [{"label": device.description(), "code": _code(device)} for device in found]


class Microphone(QObject):
    """One open microphone, heard as mono float samples."""

    # New sound has come in: mono float32 samples at `rate`.
    heard = Signal(object)
    # The microphone can't be used, or was unplugged.
    failed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.rate = _RATE
        self._source: Optional[QAudioSource] = None
        self._stream: Optional[QIODevice] = None
        self._channels = 1
        self._sample: Any = QAudioFormat.SampleFormat.Int16
        # Bytes of a sample that hasn't come in whole yet.
        self._rest = b""

    @property
    def open(self) -> bool:
        """True while the microphone is listened to."""
        return self._source is not None

    def start(self, code: str = "") -> bool:
        """Open a microphone by its code, or the system's own; False when there is none."""
        self.stop()
        device = next((d for d in QMediaDevices.audioInputs() if _code(d) == code), QMediaDevices.defaultAudioInput())
        if device.isNull():
            return False
        wanted = QAudioFormat()
        wanted.setSampleRate(_RATE)
        wanted.setChannelCount(1)
        wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        use = wanted if device.isFormatSupported(wanted) else device.preferredFormat()
        if use.sampleFormat() not in _SAMPLES:
            _log.warning("The microphone's sample format isn't supported: %s", use.sampleFormat())
            return False
        self.rate, self._channels, self._sample, self._rest = use.sampleRate(), use.channelCount(), use.sampleFormat(), b""
        source = QAudioSource(device, use, self)
        source.stateChanged.connect(self._on_state)
        self._source = source
        stream = source.start()
        # Opening it may have failed at once, which _on_state has told then.
        if stream is None or self._source is None:
            self.stop()
            return False
        stream.readyRead.connect(self._read)
        self._stream = stream
        return True

    def stop(self) -> None:
        """Close the microphone."""
        source, self._source, self._stream = self._source, None, None
        if source is not None:
            source.stateChanged.disconnect(self._on_state)
            source.stop()
            source.deleteLater()

    def _read(self) -> None:
        if self._stream is not None:
            sound = self._decode(bytes(self._stream.readAll().data()))
            if sound.size:
                self.heard.emit(sound)

    def _decode(self, data: bytes) -> np.ndarray:
        """Raw bytes as mono samples from -1 to 1."""
        kind, middle, full = _SAMPLES[self._sample]
        data = self._rest + data
        frame = np.dtype(kind).itemsize * self._channels
        whole = len(data) - len(data) % frame
        self._rest = data[whole:]
        samples = (np.frombuffer(data[:whole], dtype=kind).astype(np.float32) - middle) / full
        return samples.reshape(-1, self._channels).mean(axis=1, dtype=np.float32)

    def _on_state(self, state: QAudio.State) -> None:
        if self._source is not None and state == QAudio.State.StoppedState and self._source.error() != QAudio.Error.NoError:
            _log.warning("The microphone stopped: %s", self._source.error())
            self.stop()
            self.failed.emit()


def _code(device: QAudioDevice) -> str:
    return bytes(device.id().data()).decode("utf-8", "replace")
