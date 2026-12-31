# zonos_engine.py - ZONOS3-Mini voice cloning (Zyphra, Apache-2.0): free for any use, light on the processor
#
# llama.cpp runs it as a program beside the app (see speech_server.py), with the voice to imitate sent
# along with every line. It has no way to say in advance how long a line will take, so a line that
# has to be shorter is played faster without changing its pitch, which keeps the take that was heard.

import io
import logging
import math
import wave
from typing import Optional

import av
import av.error
import av.filter
import numpy as np

from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.base import (
    REFERENCE_RATE,
    CloningEngine,
    ProgressCb,
    ReferenceClip,
    StatusCb,
    finish_sentence,
    split_for_speech,
)
from ccgen.engines.speech.numbers import spell_numbers, spells_numbers
from ccgen.engines.speech.speaker_vectors import SAME_VOICE, speaker_vector
from ccgen.engines.speech.speech_server import SpeechServer
from ccgen.engines.speech.voice_files import ensure_zonos
from ccgen.utils.callbacks import emit_status

_log = logging.getLogger(__name__)

_servers: ModelCache[SpeechServer] = ModelCache("ZONOS3-Mini")

# A voice is learned from the start of its recordings; more than this only takes longer on each line.
_REFERENCE_MAX_S = 12.0
_PIECE_GAP_S = 0.12
# The longest text spoken in one go. A character of Chinese, Japanese, or Korean says far more.
_PIECE_CHARS = 200
_PIECE_CHARS_DENSE = 80
_DENSE = frozenset({"ja", "ko", "zh"})
# Speech stops here when the model keeps talking past its text: a frame is 1/15 of a second.
_FRAMES_PER_S = 15
_SLOWEST_S_PER_CHAR = 0.25
_SLOWEST_S_PER_DENSE_CHAR = 0.5
_ROOM_S = 3.0
# With some voices the model now and then answers with plain silence (a peak of 0.00003, where its
# quietest speech has 0.03); asked again, it speaks. Hearing that here costs far less than a line check.
_SILENT_PEAK = 0.001
_SILENT_TRIES = 5


class ZonosEngine(CloningEngine):
    """Clones each registered speaker with ZONOS3-Mini and speaks text in their voice."""

    same_voice = SAME_VOICE

    def load(self, status_cb: StatusCb = None, progress_cb: ProgressCb = None) -> None:
        """Download the model and its program on first use, then start it."""
        def loader() -> SpeechServer:
            emit_status(status_cb, "Preparing ZONOS3-Mini voice cloning...")
            files = ensure_zonos(progress_cb)
            emit_status(status_cb, "Loading ZONOS3-Mini...")
            return SpeechServer(*files)

        self._server = _servers.get_or_load("zonos", loader)
        self.device_label = "CPU"
        self._voices: dict[int, bytes] = {}
        self._last_take: Optional[tuple[str, int, np.ndarray, int]] = None

    def embed(self, audio: np.ndarray) -> np.ndarray:
        """WavLM speaker vector of one clip, used to tell speakers apart."""
        return speaker_vector(audio, REFERENCE_RATE)

    def _register(self, references: dict[int, list[ReferenceClip]]) -> None:
        """Keep each speaker's clips as the recording that is sent with their lines."""
        self._voices = {speaker: _recording(clips) for speaker, clips in references.items()}

    def synthesize(self, text: str, speed: float = 1.0, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak `text` in the registered speaker's cloned voice."""
        if speaker not in self._voices:
            raise RuntimeError(f"No reference voice was registered for speaker {speaker}.")
        language = self.voice.language
        spoken = finish_sentence(text, language)
        spoken = spell_numbers(spoken, language) if spells_numbers(language) else spoken
        dense = language in _DENSE
        slowest = _SLOWEST_S_PER_DENSE_CHAR if dense else _SLOWEST_S_PER_CHAR
        self.last_line_capped = False
        parts: list[np.ndarray] = []
        rate = REFERENCE_RATE
        for piece in split_for_speech(spoken, _PIECE_CHARS_DENSE if dense else _PIECE_CHARS):
            most = math.ceil((_ROOM_S + len(piece) * slowest) * _FRAMES_PER_S)
            sound, rate = self._speak(piece, speaker, most)
            self.last_line_capped |= sound.size >= (most - 1) * rate // _FRAMES_PER_S
            parts += [sound, np.zeros(int(_PIECE_GAP_S * rate), dtype=np.float32)]
        take = np.concatenate(parts[:-1]) if parts else np.zeros(0, dtype=np.float32)
        self._last_take = (text, speaker, take, rate)
        return faster(take, rate, speed), rate

    def _speak(self, piece: str, speaker: int, most: int) -> tuple[np.ndarray, int]:
        """One piece of a line, asked for again while the answer is silence."""
        sound, rate = self._server.speak(piece, self.voice.model_path, self._voices[speaker], most)
        for _ in range(_SILENT_TRIES - 1):
            if sound.size and np.abs(sound).max() >= _SILENT_PEAK:
                break
            _log.info("ZONOS3-Mini answered %r with silence; asking again", piece)
            sound, rate = self._server.speak(piece, self.voice.model_path, self._voices[speaker], most)
        return sound, rate

    def retime(self, text: str, speed: float, speaker: int = 0) -> tuple[np.ndarray, int]:
        """The last take played faster; a line that isn't the last one is spoken anew."""
        if self._last_take is None or self._last_take[:2] != (text, speaker):
            return self.synthesize(text, speed, speaker)
        _, _, take, rate = self._last_take
        return faster(take, rate, speed), rate


def faster(audio: np.ndarray, rate: int, speed: float) -> np.ndarray:
    """Mono speech played `speed` times faster at the same pitch (FFmpeg's atempo)."""
    if speed == 1.0 or not audio.size:
        return audio
    graph = av.filter.Graph()
    source = graph.add_abuffer(sample_rate=rate, format="flt", layout="mono")
    tempo = graph.add("atempo", f"{speed:.4f}")
    sink = graph.add("abuffersink")
    source.link_to(tempo)
    tempo.link_to(sink)
    graph.configure()
    frame = av.AudioFrame.from_ndarray(audio.reshape(1, -1).astype(np.float32), format="flt", layout="mono")
    frame.sample_rate = rate
    graph.push(frame)
    graph.push(None)
    parts: list[np.ndarray] = []
    while True:
        try:
            parts.append(graph.pull().to_ndarray().reshape(-1))  # type: ignore[union-attr]
        except (av.error.BlockingIOError, av.error.EOFError):
            break
    return np.concatenate(parts).astype(np.float32) if parts else audio


def _recording(clips: list[ReferenceClip]) -> bytes:
    """A speaker's clips joined into one short 16-bit WAV file."""
    joined = np.concatenate([clip.audio for clip in clips])[: int(_REFERENCE_MAX_S * REFERENCE_RATE)]
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(REFERENCE_RATE)
        wav.writeframes((np.clip(joined, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return data.getvalue()
