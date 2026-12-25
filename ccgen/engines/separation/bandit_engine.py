# bandit_engine.py - Bandit v2's speech head, run with ONNX Runtime
#
# The network takes the spectrogram of one channel and returns the voices' spectrogram. ONNX has no
# inverse transform, so both transforms are done here, scaled the way the network was trained.
# Speech is nearly always mixed to the centre, so the network looks at the middle of the two channels
# and at their difference only where the difference carries voice. For centred speech that gives the
# same background as a look at each channel (24.6 dB on the same clip), in half the time.
# Weights: Karn N. Watcharasupat, Chih-Wei Wu and Iroro Orife, CC BY-SA 4.0 (THIRD_PARTY_NOTICES.md).

import logging
import os
from typing import Any

import numpy as np

from ccgen.config.defaults import DubbingDefaults, ModelRepos
from ccgen.engines.devices import Accelerator, leave_gpu, left_gpu, onnx_session
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.separation.base import RATE, ProgressCb, Separator, StatusCb
from ccgen.engines.speech.voice_files import ensure_separator

_log = logging.getLogger(__name__)

MODEL_ID = f"{ModelRepos.SEPARATOR}@{ModelRepos.SEPARATOR_REVISION[:12]}"

_SIZE = 2048
_HOP = 512
_WINDOW = np.hanning(_SIZE + 1)[:-1].astype(np.float32)
_SCALE = float(1 / np.sqrt(np.sum(_WINDOW**2)))
# Quieter than this is digital silence, which holds no voice.
_SILENCE = 1e-5
# The channels' difference is looked at when it repeats at least this share of the voice's energy.
_SIDE_VOICE = 0.01

_sessions: ModelCache[tuple[Any, Accelerator]] = ModelCache("Voice separation")


class BanditSeparator(Separator):
    """Bandit v2 on the fastest device ONNX Runtime can use."""

    def __init__(self, device: str) -> None:
        self._device = DubbingDefaults.DEVICE_CPU if left_gpu(MODEL_ID) else device
        self._path = ""
        self._session: Any = None
        self._on_gpu = False

    def load(self, status_cb: StatusCb = None, progress_num_cb: ProgressCb = None) -> None:
        """Download the 81 MB model on first use and load it."""
        if status_cb:
            status_cb("Preparing the separation of voices and music...")
        folder = ensure_separator(progress_num_cb)
        self._path = os.path.join(folder, ModelRepos.SEPARATOR_FILES[0])
        self._open()

    def _open(self) -> None:
        """Open the network on the fastest device the setting allows."""
        self._session, accelerator = _sessions.get_or_load(
            (self._path, self._device), lambda: onnx_session(self._path, self._device, _probe),
        )
        self._on_gpu = accelerator.is_gpu
        _log.info("Voice separation ready on %s", accelerator.label)

    def voices(self, sound: np.ndarray) -> np.ndarray:
        """The voices in a window: those in the middle, and those the two channels don't share."""
        if self._session is None:
            raise RuntimeError("load() must run before voices().")
        if float(np.abs(sound).max(initial=0.0)) < _SILENCE:
            return np.zeros_like(sound)
        middle = self._voice_in(_spectrum(sound.mean(axis=1)))
        side = _spectrum((sound[:, 0] - sound[:, 1]) / 2)
        left = right = _sound(middle, len(sound))
        if _repeated_share(middle, side) >= _SIDE_VOICE:
            aside = _sound(self._voice_in(side), len(sound))
            left, right = left + aside, right - aside
        return np.stack([left, right], axis=1).astype(np.float32)

    def _voice_in(self, spectrum: np.ndarray) -> np.ndarray:
        """The voices' part of one channel's spectrum."""
        given = np.stack([np.real(spectrum), np.imag(spectrum)], axis=-1)[None].astype(np.float32)
        found = self._run(given)[0]
        return (found[..., 0] + 1j * found[..., 1]).T

    def _run(self, given: np.ndarray) -> np.ndarray:
        """The network's answer; when the GPU fails, the CPU does this window and the rest."""
        try:
            return self._session.run(None, {"spec": given})[0]
        except Exception as error:
            if not self._on_gpu:
                raise
            _log.warning("Voice separation failed on the GPU, continuing on the CPU: %r", error)
        leave_gpu(MODEL_ID)
        self._device, self._session = DubbingDefaults.DEVICE_CPU, None
        self._open()
        return self._session.run(None, {"spec": given})[0]


def _probe(session: Any) -> None:
    """Half a second of silence, to find the fastest device that can run the network."""
    frames = RATE // 2 // _HOP
    session.run(None, {"spec": np.zeros((1, frames, _SIZE // 2 + 1, 2), dtype=np.float32)})


def _repeated_share(voice: np.ndarray, other: np.ndarray) -> float:
    """How much of the voice's energy also sounds in `other`, at any loudness or small delay."""
    energy = np.sum(np.abs(voice) ** 2, axis=0)
    shared = np.abs(np.sum(other * np.conj(voice), axis=0)) ** 2 / np.maximum(energy, _SILENCE)
    return float(shared.sum() / max(float(energy.sum()), _SILENCE))


def _spectrum(samples: np.ndarray) -> np.ndarray:
    """Frames x frequencies, with the first and last sample at the middle of a frame."""
    rest = -len(samples) % _HOP
    padded = np.pad(samples, (_SIZE // 2, _SIZE // 2 + rest))
    frames = np.lib.stride_tricks.sliding_window_view(padded, _SIZE)[::_HOP]
    return (np.fft.rfft(frames * _WINDOW, axis=1) * _SCALE).astype(np.complex64)


def _sound(spectrum: np.ndarray, length: int) -> np.ndarray:
    """The samples a spectrum from _spectrum() stands for."""
    frames = np.fft.irfft(spectrum / _SCALE, axis=1) * _WINDOW
    total = np.zeros((len(frames) - 1) * _HOP + _SIZE)
    weight = np.zeros_like(total)
    for i, frame in enumerate(frames):
        total[i * _HOP: i * _HOP + _SIZE] += frame
        weight[i * _HOP: i * _HOP + _SIZE] += _WINDOW**2
    return (total / np.maximum(weight, 1e-8))[_SIZE // 2: _SIZE // 2 + length]
