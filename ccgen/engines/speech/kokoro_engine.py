# kokoro_engine.py - Kokoro text-to-speech: one shared 82M-parameter ONNX model, many stock voices

import logging
import threading
from typing import Optional

import numpy as np
from kokoro_onnx import Kokoro

from ccgen.config.voices import VoiceOption
from ccgen.engines.devices import onnx_session, runs_at_once
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.base import ProgressCb, SpeechEngine, StatusCb
from ccgen.engines.speech.voice_files import ensure_kokoro
from ccgen.utils.callbacks import emit_status

_log = logging.getLogger(__name__)

_models: ModelCache[tuple[Kokoro, str]] = ModelCache("Kokoro")
# Kokoro accepts speeds in this range; faster requests are clamped to its maximum.
_MAX_SPEED = 2.0
# A typical line, spoken on each device at load to find the fastest one that can run the voice.
_PROBE_TEXT = "This short sentence checks how quickly speech runs on this device."
# After this many lines at normal speed, the length of the next ones is known to within a few percent:
# it follows the number of sounds in a straight line (0.065 off at most in 80 Spanish sentences).
_LINES_TO_LEARN = 8
# eSpeak, which turns text into sounds, does one text at a time.
_espeak = threading.Lock()


class KokoroEngine(SpeechEngine):
    """Speaks with one Kokoro stock voice."""

    def __init__(self, voice: VoiceOption, device: str) -> None:
        super().__init__(voice, device)
        # (sounds, seconds) of the lines spoken at normal speed.
        self._spoken: list[tuple[int, float]] = []

    def load(self, status_cb: StatusCb = None, progress_cb: ProgressCb = None) -> None:
        """Download the shared model on first use and open it on the fastest ONNX provider."""
        def loader() -> tuple[Kokoro, str]:
            emit_status(status_cb, "Preparing Kokoro...")
            model_path, voices_path = ensure_kokoro(progress_cb)

            def probe(session) -> None:
                Kokoro.from_session(session, voices_path).create(
                    _PROBE_TEXT, voice=self.voice.voice_id, lang=self.voice.locale,
                )

            session, accelerator = onnx_session(model_path, self._device_preference, probe)
            return Kokoro.from_session(session, voices_path), accelerator.label

        self._kokoro, self.device_label = _models.get_or_load(self._device_preference, loader)

    def synthesize(self, text: str, speed: float = 1.0, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak `text` in the configured voice and accent."""
        return self._on_working_device(lambda: self._speak(text, speed))

    def lines_at_once(self, speaker: int = 0) -> int:
        """Several lines on the processor; a graphics card is given one at a time."""
        return runs_at_once() if self.device_label == "CPU" else 1

    def _speak(self, text: str, speed: float) -> tuple[np.ndarray, int]:
        """One synthesis on the current session."""
        sounds = self._sounds(text)
        samples, rate = self._kokoro.create(
            sounds, voice=self.voice.voice_id, speed=min(speed, _MAX_SPEED), is_phonemes=True,
        )
        if speed == 1.0:
            self._spoken.append((len(sounds), len(samples) / rate))
        return np.asarray(samples, dtype=np.float32), rate

    def _sounds(self, text: str) -> str:
        """What eSpeak makes of a text."""
        with _espeak:
            return self._kokoro.tokenizer.phonemize(text, self.voice.locale)

    def natural_seconds(self, text: str, speaker: int = 0) -> Optional[float]:
        """How long `text` will take, from the lines this voice has spoken; None until there are enough."""
        spoken = self._spoken.copy()
        if len(spoken) < _LINES_TO_LEARN:
            return None
        sounds, seconds = np.array(spoken).T
        if sounds.min() == sounds.max():
            return None
        per_sound, start = np.polyfit(sounds, seconds, 1)
        return max(0.0, float(per_sound * len(self._sounds(text)) + start))
