# watermark.py - an inaudible mark that says speech was made by a computer
#
# The mark is Perth's, by Resemble AI (MIT, https://github.com/resemble-ai/Perth): a small network raises and
# lowers the sound a little where louder speech covers it. Resemble's own free detector finds it, also after
# MP3 compression, so whoever gets a recording can check it. assets/watermark.npz holds the half of the
# network that writes the mark, in half precision; the half that finds it isn't needed here.
#
# Measured with ten sentences in four languages: found in every one of them, as MP3 at 64 kbit/s, as AAC, and
# in a second cut out of it; much weaker under loud noise. PESQ, a measure of how alike two recordings of
# speech sound to people, gave 4.24 on average, where 4.64 is no difference.

import numpy as np
import torch
from torch.nn import functional

from ccgen.engines.devices import limit_torch_threads
from ccgen.engines.model_cache import ModelCache
from ccgen.engines.speech.speaker_vectors import resample
from ccgen.utils.helpers import resource_path

# What the network was made with: its sample rate, its spectrum, and how loudness is scaled to 0 to 1.
_RATE, _WINDOW, _STEP = 32_000, 2048, 320
_QUIETEST_DB, _RANGE_DB = -180, 195
# It changes sound below 2 kHz only, and nothing in moments quieter than this share of the loudest one.
_BANDS = 128
_QUIET = 0.05

_Layers = list[tuple[torch.Tensor, torch.Tensor]]
_models: ModelCache[_Layers] = ModelCache("Watermark")


@torch.inference_mode()
def mark(speech: np.ndarray, rate: int) -> np.ndarray:
    """Mono speech with the mark in it, as long as before. The sound above 2 kHz isn't touched."""
    if not np.any(speech):
        return speech
    sound = torch.from_numpy(resample(speech, rate, _RATE))
    length = sound.numel()
    sound = functional.pad(sound, (0, max(0, _WINDOW - length)))  # one window is the least it takes
    window = torch.hann_window(_WINDOW)
    spectrum = torch.stft(sound, _WINDOW, _STEP, window=window, return_complex=True)
    loudness = (20 * torch.log10(spectrum.abs().clip(10 ** (_QUIETEST_DB / 20))) - _QUIETEST_DB) / _RANGE_DB
    moments = loudness.sum(0)
    change = _change(loudness[:_BANDS]) * (moments > moments.max() * _QUIET)
    added = torch.zeros_like(spectrum)
    added[:_BANDS] = spectrum[:_BANDS] * (10 ** (change * _RANGE_DB / 20) - 1)
    difference = torch.istft(added, _WINDOW, _STEP, window=window, length=sound.numel())[:length].numpy()
    difference = resample(difference, _RATE, rate)[:speech.size]
    marked = np.array(speech, dtype=np.float32)
    marked[:difference.size] += difference
    return marked


def _change(loudness: torch.Tensor) -> torch.Tensor:
    """By how much the network raises or lowers each band in each moment."""
    layers = _models.get_or_load("perth", _load)
    values = loudness.unsqueeze(0)
    for number, (weight, bias) in enumerate(layers):
        values = functional.conv1d(values, weight, bias, padding=weight.shape[2] // 2)
        if number < len(layers) - 1:
            values = functional.leaky_relu(values)
    return values[0]


def _load() -> _Layers:
    """The network's weights and biases, layer by layer."""
    limit_torch_threads()
    with np.load(resource_path("ccgen/assets/watermark.npz")) as saved:
        return [
            (torch.from_numpy(saved[f"{n}.weight"]).float(), torch.from_numpy(saved[f"{n}.bias"]).float())
            for n in range(len(saved.files) // 2)
        ]
