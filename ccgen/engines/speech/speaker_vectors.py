# speaker_vectors.py - tell voices apart with WavLM speaker vectors
#
# Used wherever the speaking engine has no speaker encoder of its own: OmniVoice and every stock
# voice engine.

from typing import Any

import numpy as np
import torch

from ccgen.engines.devices import limit_torch_threads
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.voice_files import ensure_speaker_vectors

# Vectors this similar belong to one voice. Measured on the FLEURS recordings of ten languages, cut
# into lines of one to three seconds: at 0.8 nobody was split in two and a man and a woman were told
# apart in 93 of 100 dialogues; at 0.5, XTTS's limit, in 38.
SAME_VOICE = 0.8
_RATE = 16000
_models: ModelCache[tuple[Any, Any]] = ModelCache("Speaker vectors")


def speaker_vector(audio: np.ndarray, rate: int) -> np.ndarray:
    """A vector for the voice in a mono clip; clips of one voice have similar vectors."""
    extractor, model = _models.get_or_load("wavlm", _load)
    inputs = extractor(resample(audio, rate, _RATE), sampling_rate=_RATE, return_tensors="pt")
    with torch.inference_mode():
        return model(**inputs).embeddings[0].numpy()


def resample(audio: np.ndarray, rate: int, target: int) -> np.ndarray:
    """Band-limited resampling with torchaudio."""
    import torchaudio

    tensor = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
    return torchaudio.functional.resample(tensor, rate, target).numpy()


def _load() -> tuple[Any, Any]:
    """The WavLM model and its feature extractor, on the CPU."""
    from transformers import AutoFeatureExtractor, WavLMForXVector

    folder = ensure_speaker_vectors()
    limit_torch_threads()
    return AutoFeatureExtractor.from_pretrained(folder), WavLMForXVector.from_pretrained(folder).eval()
