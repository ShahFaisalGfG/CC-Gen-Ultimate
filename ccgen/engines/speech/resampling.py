# resampling.py - bring a mono recording to the sample rate a model learned from

import numpy as np
import torch


def resample(audio: np.ndarray, rate: int, target: int) -> np.ndarray:
    """Band-limited resampling with torchaudio."""
    import torchaudio

    tensor = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
    return torchaudio.functional.resample(tensor, rate, target).numpy()
