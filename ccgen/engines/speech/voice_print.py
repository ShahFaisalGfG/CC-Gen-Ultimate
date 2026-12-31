# voice_print.py - is this the same person? Compares two recordings with WeSpeaker's voice prints
#
# WavLM's speaker vectors (speaker_vectors.py) sort the lines of one recording, but they call most people
# of the same sex one voice: 83 of 100 pairs of different people in the FLEURS recordings of four languages
# passed its limit. This model is made to tell whether two recordings are of one person.

from typing import Any

import numpy as np
import torch

from ccgen.engines.devices import limit_torch_threads
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.speaker_vectors import resample
from ccgen.engines.speech.voice_files import ensure_voice_print

# Two halves of one FLEURS recording scored 0.62 or more, and different stock voices 0.58 or less, 0.45
# or less for most. A person who speaks on another day and microphone scores lower than in one recording.
SAME_PERSON = 0.5
_RATE = 16000
_models: ModelCache[Any] = ModelCache("Voice print")


def similarity(one: np.ndarray, other: np.ndarray, rate: int) -> float:
    """How alike the voices in two mono recordings are: 1 is the same, SAME_PERSON or more one person."""
    first, second = (_voice_print(audio, rate) for audio in (one, other))
    return float(np.dot(first, second) / (np.linalg.norm(first) * np.linalg.norm(second)))


def _voice_print(audio: np.ndarray, rate: int) -> np.ndarray:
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
