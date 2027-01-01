# whisper_engine.py - faster-whisper wrapper producing word-timestamped segments

import logging
import os
from typing import Any, Callable, Iterable, Iterator, Optional

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

from ccgen.config.defaults import AUTO, AudioDefaults, ComputeDefaults, TranscriptionDefaults
from ccgen.config.profiles import whisper_model
from ccgen.core import Segment, WordToken
from ccgen.core.errors import is_memory_error
from ccgen.engines.captions.base import CaptionEngine
from ccgen.engines.captions.hidden_speech import HiddenSpeech, find_hidden_speech, is_made_up
from ccgen.engines.devices import ct2_gpu_compute_type, ct2_open, ct2_threads, leave_gpu
from ccgen.engines.model_cache import ModelCache
from ccgen.utils.callbacks import JobCancelled, emit_progress, emit_segment, emit_status
from ccgen.utils.download_progress import download_progress

_log = logging.getLogger(__name__)

_models: ModelCache[WhisperModel] = ModelCache("Whisper")
# One second of silence: enough to run the encoder once and prove the GPU libraries load.
_CUDA_PROBE_SAMPLES = 16000
# Whisper looks for speech in all it is given before the first word comes out, which takes minutes
# for a film. A long file is given in parts of this length, cut within the last seconds of each.
_PART_S = 300
_SEARCH_S = 30
# The model that takes over when there is too little memory for one.
_SMALLER_MODEL = {
    "large-v3": "large-v3-turbo", "large-v3-turbo": "small", "medium": "small", "small": "base", "base": "tiny",
}


def resolve_compute(device: str, compute_type: str) -> tuple[str, str]:
    """Resolve "auto" device/compute type values into concrete CTranslate2 settings: the GPU's
    fastest type (float32 on older GPUs) or 8-bit on the CPU."""
    gpu_type = None if device == "cpu" else ct2_gpu_compute_type()
    if device == ComputeDefaults.DEVICE_AUTO:
        device = "cuda" if gpu_type else "cpu"
    if compute_type == ComputeDefaults.COMPUTE_AUTO:
        compute_type = (gpu_type or "float32") if device == "cuda" else "int8"
    return device, compute_type


class WhisperEngine(CaptionEngine):
    """Wraps faster-whisper; loads the model once and transcribes on demand."""

    def __init__(
        self,
        model_name: str = AUTO,
        device: str = ComputeDefaults.DEFAULT_DEVICE,
        compute_type: str = ComputeDefaults.DEFAULT_COMPUTE_TYPE,
    ) -> None:
        super().__init__()
        self._model_name = whisper_model(model_name, "")
        self._device = device
        self._compute_type = compute_type
        self._model: Optional[WhisperModel] = None
        self._on_gpu = False

    def load(
        self,
        progress_cb: Optional[Callable[[str], None]] = None,
        progress_num_cb: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        """Load (and download if needed) the Whisper model, reusing a cached instance.

        With device "auto", a GPU that fails to initialise (for example missing CUDA runtime
        libraries) falls back to the CPU instead of failing the job, and an older GPU that runs
        only in float32 is timed against the CPU and used only when faster. A model that doesn't
        fit in memory gives way to a smaller one.
        """
        while True:
            try:
                self._open(progress_cb, progress_num_cb)
                return
            except JobCancelled:
                raise
            except Exception as e:
                if is_memory_error(e) and self._choose_smaller(e):
                    continue
                _log.error("Model load failed (%s): %r", self._model_name, e, exc_info=True)
                raise RuntimeError(f"Model load failed ({self._model_name}): {e}") from e

    def transcribe(
        self,
        audio: str | np.ndarray,
        language: Optional[str] = TranscriptionDefaults.DEFAULT_LANGUAGE,
        beam_size: int = TranscriptionDefaults.BEAM_SIZE,
        vad_filter: bool = TranscriptionDefaults.VAD_FILTER,
        progress_cb: Optional[Callable[[str], None]] = None,
        segment_cb: Optional[Callable[["Segment"], None]] = None,
        progress_num_cb: Optional[Callable[[int, int], None]] = None,
    ) -> list[Segment]:
        """Transcribe a media file path or 16 kHz mono samples into word-timestamped segments.

        Raises RuntimeError when the model is not loaded or transcription fails, and lets
        JobCancelled from a callback propagate so a cancelled job stops between segments.
        """
        try:
            if self._model is None:
                raise RuntimeError("Call load() before transcribe().")
            if isinstance(audio, str):
                if not os.path.isfile(audio):
                    raise FileNotFoundError(f"Audio file not found: {audio}")
                source = os.path.basename(audio)
            else:
                source = f"{audio.size / AudioDefaults.SAMPLE_RATE:.1f} s of audio"
            _log.info(
                "Transcribing: %s (lang=%s, beam=%d, vad=%s)", source, language, beam_size, vad_filter,
            )
            segments = list(
                self._iter_segments(audio, language, beam_size, vad_filter, progress_cb, segment_cb, progress_num_cb)
            )
            _log.info("Transcription complete: %d segments", len(segments))
            return segments
        except (RuntimeError, FileNotFoundError, JobCancelled):
            raise
        except Exception as e:
            _log.error("Transcription failed: %r", e, exc_info=True)
            raise RuntimeError(f"Transcription failed: {e}") from e

    def _open(
        self,
        progress_cb: Optional[Callable[[str], None]],
        progress_num_cb: Optional[Callable[[int, int], None]],
    ) -> None:
        """Load the chosen model on the device that runs it best."""
        emit_status(progress_cb, f"Loading model '{self._model_name}'...")
        if self._device == ComputeDefaults.DEVICE_AUTO:
            self._model, device, compute_type = ct2_open(
                self._device_key,
                lambda d, c: self._load_cached(d, c, progress_num_cb),
                lambda model: model.detect_language(np.zeros(_CUDA_PROBE_SAMPLES, dtype=np.float32)),
                self._compute_type,
            )
        else:
            device, compute_type = resolve_compute(self._device, self._compute_type)
            self._model = self._load_cached(device, compute_type, progress_num_cb)
        self._on_gpu = device == "cuda"
        emit_status(progress_cb, f"Model ready ({'GPU' if self._on_gpu else 'CPU'}).")
        _log.info("Whisper model ready: %s on %s/%s", self._model_name, device, compute_type)

    @property
    def _device_key(self) -> str:
        """What the device this model runs best on is remembered under."""
        return f"whisper:{self._model_name}"

    def _choose_smaller(self, error: Exception) -> bool:
        """Take the next smaller model after `error`; False when there is none."""
        smaller = _SMALLER_MODEL.get(self._model_name)
        if smaller is None:
            return False
        _log.warning("Too little memory for Whisper %s, using %s: %r", self._model_name, smaller, error)
        self.notes = [f"There wasn't enough memory for the speech model, so the smaller {smaller} model was used. "
                      "Some words may be less accurate."]
        self._model_name = smaller
        self._model = None
        return True

    def _recover(self, error: Exception, progress_cb: Optional[Callable[[str], None]]) -> bool:
        """After `error` in the middle of a file, load a model that can go on: the same one on the
        CPU when the GPU failed, or a smaller one when memory ran out. False when neither helps."""
        if self._on_gpu and self._device == ComputeDefaults.DEVICE_AUTO:
            _log.warning("Whisper %s failed on the GPU, continuing on the CPU: %r", self._model_name, error)
            leave_gpu(self._device_key)
            self._model = None
        elif not (is_memory_error(error) and self._choose_smaller(error)):
            return False
        self.load(progress_cb)
        return True

    def is_loaded(self) -> bool:
        """Return True when a model is currently held by this engine."""
        return self._model is not None

    def unload(self) -> None:
        """Drop this engine's reference to the model (the shared cache may still hold it)."""
        self._model = None

    def _load_cached(
        self,
        device: str,
        compute_type: str,
        progress_num_cb: Optional[Callable[[int, int], None]],
    ) -> WhisperModel:
        """Return the cached model for this configuration, loading it on a cache miss."""

        def loader() -> WhisperModel:
            with download_progress(progress_num_cb):
                model = WhisperModel(self._model_name, device=device, compute_type=compute_type,
                                     cpu_threads=ct2_threads(device))
            if device == "cuda":
                # Model construction succeeds even when cuBLAS/cuDNN are missing; the first
                # encoder pass is what fails, so probe once here instead of mid-transcription.
                model.detect_language(np.zeros(_CUDA_PROBE_SAMPLES, dtype=np.float32))
            return model

        return _models.get_or_load((self._model_name, device, compute_type), loader)

    def _iter_segments(
        self,
        audio: str | np.ndarray,
        language: Optional[str],
        beam_size: int,
        vad_filter: bool,
        progress_cb: Optional[Callable[[str], None]],
        segment_cb: Optional[Callable[["Segment"], None]],
        progress_num_cb: Optional[Callable[[int, int], None]],
    ) -> Iterator[Segment]:
        """Yield typed Segments, firing segment_cb for each. A long file is heard in parts, so its first
        lines come soon and a cancelled job stops soon. When the GPU or the memory gives out partway,
        another model goes on from the end of the last segment."""
        rate = AudioDefaults.SAMPLE_RATE
        samples = np.asarray(decode_audio(audio, sampling_rate=rate)) if isinstance(audio, str) else audio
        total_ms = int(samples.size / rate * 1000)
        count, begun = 0, 0
        while begun < samples.size:
            end = _part_end(samples, begun)
            offset = reached = begun / rate
            try:
                part = samples[begun:end]
                hidden = find_hidden_speech(part) if vad_filter else None
                if hidden and language is None:
                    if hidden.clear.size:
                        language = self._language_of(hidden.clear)
                    else:  # the language would be guessed from music, and lines made up in it
                        hidden = None
                segments, info = self._listen(part, language, beam_size, vad_filter, hidden)
                heard = str(language or info.language)
                if hidden is None and info.duration_after_vad > 0:  # nor can a part without speech
                    language = heard
                for seg in segments:
                    built = _segment(seg, count, offset, heard)
                    emit_progress(progress_num_cb, int(built["end"] * 1000), total_ms)
                    count, reached = count + 1, built["end"]
                    emit_segment(segment_cb, built)
                    yield built
                begun = end
                emit_progress(progress_num_cb, int(begun / rate * 1000), total_ms)
            except JobCancelled:
                raise
            except Exception as e:
                if not self._recover(e, progress_cb):
                    raise
                begun = max(begun, int(reached * rate))

    def _language_of(self, speech: np.ndarray) -> str:
        """The language most of this speech seems to be in."""
        return self._model.detect_language(  # type: ignore[union-attr]
            speech, language_detection_segments=TranscriptionDefaults.LANGUAGE_DETECTION_SEGMENTS)[0]

    def _listen(self, audio: np.ndarray, language: Optional[str], beam_size: int, vad_filter: bool,
                hidden: Optional[HiddenSpeech]) -> tuple[Iterable[Any], Any]:
        """Start one pass of the model over the audio: its lazy segments, and what it knows of them.
        Where loud sound hides speech, all that is near a voice is heard, not only what the filter finds."""
        segments, info = self._model.transcribe(  # type: ignore[union-attr]
            audio,
            language=language,
            beam_size=beam_size,
            word_timestamps=TranscriptionDefaults.WORD_TIMESTAMPS,
            vad_filter=vad_filter and hidden is None,
            clip_timestamps=hidden.stretches if hidden else "0",
            vad_parameters={"min_silence_duration_ms": TranscriptionDefaults.VAD_MIN_SILENCE_MS},
            condition_on_previous_text=TranscriptionDefaults.CONDITION_ON_PREVIOUS_TEXT,
            hallucination_silence_threshold=TranscriptionDefaults.HALLUCINATION_SILENCE_S,
            language_detection_segments=TranscriptionDefaults.LANGUAGE_DETECTION_SEGMENTS,
        )
        return (seg for seg in segments if not is_made_up(seg)) if hidden else segments, info


def _part_end(samples: np.ndarray, begun: int) -> int:
    """Where the part of a long file that starts at `begun` ends: at the quietest moment of its last
    stretch, so no word is cut in two."""
    longest = begun + _PART_S * AudioDefaults.SAMPLE_RATE
    if samples.size <= longest + _SEARCH_S * AudioDefaults.SAMPLE_RATE:
        return samples.size
    step = AudioDefaults.SAMPLE_RATE // 10
    first = longest - _SEARCH_S * AudioDefaults.SAMPLE_RATE
    pieces = samples[first:longest].reshape(-1, step)
    # Three tenths of a second at a time: a short dip inside a word isn't a pause.
    loudness = np.convolve(np.abs(pieces).mean(axis=1), np.ones(3), mode="valid")
    return first + int(np.argmin(loudness) + 1) * step + step // 2


def _segment(seg: Any, number: int, begun: float, language: str) -> Segment:
    """One of faster-whisper's segments as a Segment; `begun` is where its pass started in the file."""
    return Segment(
        id=number, start=begun + seg.start, end=begun + seg.end, text=seg.text,
        words=[WordToken(word=w.word, start=begun + w.start, end=begun + w.end) for w in seg.words or []],
        language=language,
    )
