# voice_print.py - whose voice is this? WeSpeaker's voice prints tell the speakers of a recording apart, and
# whether two recordings are of one person
#
# The model is small (26 MB) and runs on the processor of any PC, whichever engine speaks: a line of one to
# three seconds took a seventh of the time that WavLM's speaker vectors took, which were used before it.

from typing import Any

import numpy as np
import torch

from ccgen.engines.devices import limit_torch_threads
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.resampling import resample
from ccgen.engines.speech.voice_files import ensure_voice_print

# From here on, two groups of lines in one recording are one voice. Measured on the FLEURS recordings of ten
# languages, cut into lines of one to three seconds: one person scored 0.34 to 0.85 and a man and a woman
# 0.30 or less, all but two of 169 pairs. Nobody was split in two, 99 of 100 dialogues of a man and a woman
# were told apart, and two people of one sex more than twice as often as with WavLM.
SAME_VOICE = 0.35
# Two halves of one FLEURS recording scored 0.62 or more, and different stock voices 0.58 or less, 0.45
# or less for most. A person who speaks on another day and microphone scores lower than in one recording.
SAME_PERSON = 0.5
_RATE = 16000
_models: ModelCache[Any] = ModelCache("Voice print")


def similarity(one: np.ndarray, other: np.ndarray, rate: int) -> float:
    """How alike the voices in two mono recordings are: 1 is the same, SAME_PERSON or more one person."""
    first, second = (voice_print(audio, rate) for audio in (one, other))
    return float(np.dot(first, second) / (np.linalg.norm(first) * np.linalg.norm(second)))


def voice_print(audio: np.ndarray, rate: int) -> np.ndarray:
    """What the model makes of the voice in a recording."""
    from torchaudio.compliance.kaldi import fbank

    session = _models.get_or_load("wespeaker", _load)
    sound = torch.from_numpy(resample(audio, rate, _RATE)).unsqueeze(0) * 32768  # the model learned from 16-bit sound
    bands = fbank(sound, num_mel_bins=80, sample_frequency=_RATE, window_type="hamming", dither=0.0)
    bands = (bands - bands.mean(0)).unsqueeze(0).numpy()
    return np.asarray(session.run(None, {session.get_inputs()[0].name: bands})[0])[0]


def _load() -> Any:
    """The model, on the CPU."""
    import onnxruntime

    limit_torch_threads()
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = torch.get_num_threads()
    return onnxruntime.InferenceSession(ensure_voice_print(), options, providers=["CPUExecutionProvider"])
