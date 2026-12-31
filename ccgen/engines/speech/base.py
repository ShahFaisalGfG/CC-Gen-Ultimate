# base.py - abstract contract for speech engines used by dubbing

import hashlib
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence, TypeVar

import numpy as np

from ccgen.config.defaults import DubbingDefaults
from ccgen.config.voices import VoiceOption
from ccgen.engines.devices import leave_gpu, left_gpu, release_gpu_memory
from ccgen.utils.callbacks import JobCancelled

_log = logging.getLogger(__name__)

_T = TypeVar("_T")

StatusCb = Optional[Callable[[str], None]]
ProgressCb = Optional[Callable[[int, int], None]]

# Reference audio handed to cloning engines is mono float32 at this rate (XTTS's input rate).
REFERENCE_RATE = 22050
# Sentence ends in Latin, CJK, Arabic, and Devanagari punctuation, keeping the mark with its sentence.
_SENTENCE_END = re.compile(r"(?<=[.!?。！？؟।])\s*")
# Marks that already close a line well enough for speech, and each language's own full stop.
_CLOSING_PUNCTUATION = ".!?…。！？؟।۔,;:،，、\"')]»”’"
_FULL_STOPS = {"hi": "।", "ur": "۔", "ja": "。", "zh": "。"}


@dataclass(frozen=True, eq=False)
class ReferenceClip:
    """A piece of a speaker's recording to clone: mono samples at REFERENCE_RATE and, when known,
    the words in it, timed from the clip's start (None has the engine listen for itself)."""

    audio: np.ndarray
    words: Optional[Sequence[Any]] = None

    def fingerprint(self) -> str:
        """Identifies the recording; the same samples always give the same one."""
        return hashlib.sha256(np.ascontiguousarray(self.audio).tobytes()).hexdigest()[:24]


class SpeechEngine(ABC):
    """Turns one line of text into speech with a fixed voice."""

    def __init__(self, voice: VoiceOption, device: str) -> None:
        self.voice = voice
        self._device_preference = DubbingDefaults.DEVICE_CPU if left_gpu(type(self).__name__) else device
        self.device_label = ""
        # True when the last synthesize() call had to cut speech that ran on past its text
        # (XTTS-v2's runaway sampling); the dub reports those lines.
        self.last_line_capped = False

    @abstractmethod
    def load(self, status_cb: StatusCb = None, progress_cb: ProgressCb = None) -> None:
        """Download (first use) and load the model on a working device, preferring a GPU."""

    @abstractmethod
    def synthesize(self, text: str, speed: float = 1.0, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak `text` and return mono float32 samples and their sample rate.

        `speed` above 1.0 speaks faster. `speaker` picks a cloned voice registered with
        set_speakers(); fixed-voice engines ignore it.
        """

    def _on_working_device(self, work: Callable[[], _T]) -> _T:
        """Do a piece of work, once more on the CPU when the GPU fails it.

        Some GPU drivers only fail on particular inputs, and a long line can need more memory than
        the card has left; a short probe at load time catches neither. So a failing line moves the
        rest of the job to the CPU instead of failing it. When the CPU does manage the same work,
        the GPU was at fault and later jobs stay away from it.
        """
        try:
            return work()
        except JobCancelled:
            raise
        except Exception as error:
            self._fall_back_to_cpu(error)
        result = work()
        leave_gpu(type(self).__name__)
        return result

    def _fall_back_to_cpu(self, error: Exception) -> None:
        """Load the model on the CPU after the GPU failed; re-raise when it was on the CPU already."""
        if self._device_preference == DubbingDefaults.DEVICE_CPU or self.device_label in ("", "CPU"):
            raise error
        _log.warning("%s failed on %s, continuing on the CPU: %r", self.voice.key, self.device_label, error)
        self._device_preference = DubbingDefaults.DEVICE_CPU
        self.load()
        release_gpu_memory()

    def natural_seconds(self, text: str, speaker: int = 0) -> Optional[float]:
        """How long `text` will take at normal speed, when the engine can tell before speaking.

        Engines that plan a line's length up front (OmniVoice) or learn it from the lines before
        (Kokoro) let the dub choose the right speed in one pass; the others return None and are sped
        up after a first take.
        """
        return None

    def retime(self, text: str, speed: float, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak the line just synthesized again at another speed.

        Fixed-voice engines are fast enough to synthesize again; engines that can reuse the
        first pass's work (XTTS) override this to skip the expensive part.
        """
        return self.synthesize(text, speed, speaker)

    def needs_check(self, speaker: int = 0) -> bool:
        """True when a speaker's lines can come out garbled, so each one has to be heard back."""
        return False

    def lines_at_once(self, speaker: int = 0) -> int:
        """How many lines to speak at the same time: more than one only where synthesize() may be called
        from several threads and that is faster than one line after another."""
        return 1

    def fingerprint(self, speaker: int = 0) -> str:
        """Identifies a speaker's voice in saved lines; another voice gives another one."""
        return self.voice.key


class CloningEngine(SpeechEngine):
    """A speech engine that imitates speakers from short reference recordings."""

    def __init__(self, voice: VoiceOption, device: str) -> None:
        super().__init__(voice, device)
        # Kept to register the voices again when the model has to move to another device.
        self._references: dict[int, list[ReferenceClip]] = {}

    def needs_check(self, speaker: int = 0) -> bool:
        """Cloning samples its speech, so now and then a line comes out as the wrong sounds."""
        return True

    def set_speakers(self, references: dict[int, list[ReferenceClip]]) -> None:
        """Register each speaker's reference clips under its speaker id."""
        self._on_working_device(lambda: self._register(references))
        self._references = references

    @abstractmethod
    def _register(self, references: dict[int, list[ReferenceClip]]) -> None:
        """Turn each speaker's reference clips into the voice the model speaks with."""

    def _fall_back_to_cpu(self, error: Exception) -> None:
        """Move to the CPU and register the voices there: loading forgets them."""
        super()._fall_back_to_cpu(error)
        if self._references:
            self._register(self._references)


def finish_sentence(text: str, language: str) -> str:
    """End `text` with the language's full stop when it has no closing punctuation.

    Subtitle lines often stop mid-sentence; sampling voices (XTTS-v2) read an unpunctuated
    ending as unfinished and tend to keep talking, so every line is given a proper ending.
    """
    text = text.strip()
    if not text or text.endswith(tuple(_CLOSING_PUNCTUATION)):
        return text
    return text + _FULL_STOPS.get(language, ".")


def split_for_speech(text: str, limit: int) -> list[str]:
    """Split text into pieces of at most `limit` characters, preferring sentence ends, then spaces."""
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []
    sentences = [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]
    pieces: list[str] = []
    for sentence in sentences:
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit + 1)
            cut = cut if cut > 0 else limit
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if pieces and len(pieces[-1]) + 1 + len(sentence) <= limit:
            pieces[-1] = f"{pieces[-1]} {sentence}"
        elif sentence:
            pieces.append(sentence)
    return pieces

