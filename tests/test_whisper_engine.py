# test_whisper_engine.py - unit tests for ccgen.engines.captions.whisper_engine

from types import SimpleNamespace
from unittest.mock import ANY, MagicMock, patch

import numpy as np
import pytest

from ccgen.engines.captions.whisper_engine import WhisperEngine, resolve_compute


@pytest.fixture(autouse=True)
def no_hidden_speech():
    """These recordings are steady sounds, in which the voice detector would hear something (test_hidden_speech.py)."""
    with patch("ccgen.engines.captions.whisper_engine.find_hidden_speech", return_value=None):
        yield


def _fake_word(word: str, start: float, end: float) -> SimpleNamespace:
    return SimpleNamespace(word=word, start=start, end=end)


def _fake_segment(start: float, end: float, text: str, words=None) -> SimpleNamespace:
    return SimpleNamespace(start=start, end=end, text=text, words=words or [])


def _fake_info(language: str = "en", duration: float = 10.0) -> SimpleNamespace:
    return SimpleNamespace(language=language, duration=duration, duration_after_vad=duration)


def _loaded_engine(mock_model_cls, segments, info, **kwargs) -> WhisperEngine:
    engine = WhisperEngine(**kwargs)
    mock_model_cls.return_value.transcribe.return_value = (segments, info)
    engine.load()
    return engine


class TestLoad:
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_wraps_model_load_in_download_progress(self, mock_model_cls, mock_download_progress):
        engine = WhisperEngine(model_name="tiny", device="cpu", compute_type="int8")
        cb = MagicMock()
        engine.load(progress_num_cb=cb)
        mock_download_progress.assert_called_once_with(cb)
        # The processor's thread count is covered in test_keep_responsive.py.
        mock_model_cls.assert_called_once_with("tiny", device="cpu", compute_type="int8", cpu_threads=ANY)
        assert engine.is_loaded()

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_progress_cb_messages(self, mock_model_cls, mock_download_progress):
        engine = WhisperEngine(model_name="tiny", device="cpu")
        messages = []
        engine.load(progress_cb=messages.append)
        assert messages == ["Loading model 'tiny'...", "Model ready (CPU)."]

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_second_engine_reuses_cached_model(self, mock_model_cls, mock_download_progress):
        WhisperEngine(model_name="tiny", device="cpu", compute_type="int8").load()
        WhisperEngine(model_name="tiny", device="cpu", compute_type="int8").load()
        mock_model_cls.assert_called_once()

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_switching_model_evicts_previous(self, mock_model_cls, mock_download_progress):
        WhisperEngine(model_name="tiny", device="cpu", compute_type="int8").load()
        WhisperEngine(model_name="base", device="cpu", compute_type="int8").load()
        WhisperEngine(model_name="tiny", device="cpu", compute_type="int8").load()
        assert mock_model_cls.call_count == 3

    @patch("ccgen.engines.devices.ct2_gpu_compute_type", return_value="float16")
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_auto_device_falls_back_to_cpu_when_gpu_fails(self, mock_model_cls, mock_download_progress, _):
        gpu_model = MagicMock()
        gpu_model.detect_language.side_effect = RuntimeError("cublas64_12.dll is not found")
        cpu_model = MagicMock()
        mock_model_cls.side_effect = [gpu_model, cpu_model]
        messages = []

        engine = WhisperEngine(model_name="tiny", device="auto", compute_type="auto")
        engine.load(progress_cb=messages.append)

        assert mock_model_cls.call_args_list[0].kwargs == {"device": "cuda", "compute_type": "float16", "cpu_threads": 0}
        assert mock_model_cls.call_args_list[1].kwargs == {"device": "cpu", "compute_type": "int8", "cpu_threads": ANY}
        assert messages[-1] == "Model ready (CPU)."

    @patch("ccgen.engines.captions.whisper_engine.ct2_gpu_compute_type", return_value="float16")
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_explicit_cuda_failure_is_not_hidden(self, mock_model_cls, mock_download_progress, _):
        mock_model_cls.return_value.detect_language.side_effect = RuntimeError("no cuDNN")
        engine = WhisperEngine(model_name="tiny", device="cuda", compute_type="float16")
        with pytest.raises(RuntimeError, match="no cuDNN"):
            engine.load()

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel", side_effect=RuntimeError("boom"))
    def test_construction_error_wrapped(self, mock_model_cls, mock_download_progress):
        engine = WhisperEngine(model_name="tiny")
        with pytest.raises(RuntimeError, match="Model load failed"):
            engine.load()


class TestResolveCompute:
    @patch("ccgen.engines.captions.whisper_engine.ct2_gpu_compute_type", return_value=None)
    def test_auto_without_gpu_uses_cpu_int8(self, _):
        assert resolve_compute("auto", "auto") == ("cpu", "int8")

    @patch("ccgen.engines.captions.whisper_engine.ct2_gpu_compute_type", return_value="float16")
    def test_auto_with_gpu_uses_cuda_float16(self, _):
        assert resolve_compute("auto", "auto") == ("cuda", "float16")

    @patch("ccgen.engines.captions.whisper_engine.ct2_gpu_compute_type", return_value="float32")
    def test_an_older_gpu_runs_float32(self, _):
        assert resolve_compute("cuda", "auto") == ("cuda", "float32")

    def test_explicit_values_pass_through(self):
        assert resolve_compute("cpu", "float32") == ("cpu", "float32")


class TestTranscribeQualitySettings:
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_long_form_safeguards_passed_to_faster_whisper(self, mock_model_cls, mock_download_progress, tmp_wav):
        engine = _loaded_engine(mock_model_cls, [], _fake_info())
        engine.transcribe(tmp_wav)
        kwargs = mock_model_cls.return_value.transcribe.call_args.kwargs
        assert kwargs["condition_on_previous_text"] is False
        assert kwargs["hallucination_silence_threshold"] == 2.0
        assert kwargs["word_timestamps"] is True
        assert kwargs["language_detection_segments"] == 3


class TestTranscribeBeforeLoad:
    def test_raises_runtime_error(self, tmp_wav):
        engine = WhisperEngine()
        with pytest.raises(RuntimeError, match="Call load"):
            engine.transcribe(tmp_wav)


class TestTranscribeMissingAudio:
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_raises_file_not_found(self, mock_model_cls, mock_download_progress, tmp_path):
        engine = _loaded_engine(mock_model_cls, [], _fake_info())
        with pytest.raises(FileNotFoundError):
            engine.transcribe(str(tmp_path / "missing.wav"))


class TestTranscribe:
    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_returns_segments_with_expected_shape(self, mock_model_cls, mock_download_progress, tmp_wav):
        seg1 = _fake_segment(0.0, 1.5, "Hello", words=[_fake_word("Hello", 0.0, 1.5)])
        seg2 = _fake_segment(1.5, 3.0, "world", words=[])
        info = _fake_info(language="en", duration=3.0)
        engine = _loaded_engine(mock_model_cls, [seg1, seg2], info)

        result = engine.transcribe(tmp_wav)

        assert len(result) == 2
        assert result[0]["id"] == 0
        assert result[0]["text"] == "Hello"
        assert result[0]["start"] == 0.0
        assert result[0]["end"] == 1.5
        assert result[0]["words"] == [{"word": "Hello", "start": 0.0, "end": 1.5}]
        assert result[0]["language"] == "en"
        assert result[1]["id"] == 1
        assert result[1]["words"] == []

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_segment_cb_fires_once_per_segment(self, mock_model_cls, mock_download_progress, tmp_wav):
        seg1 = _fake_segment(0.0, 1.0, "a")
        seg2 = _fake_segment(1.0, 2.0, "b")
        info = _fake_info(duration=2.0)
        engine = _loaded_engine(mock_model_cls, [seg1, seg2], info)

        received = []
        engine.transcribe(tmp_wav, segment_cb=received.append)

        assert len(received) == 2
        assert received[0]["text"] == "a"
        assert received[1]["text"] == "b"

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_progress_num_cb_reports_ms(self, mock_model_cls, mock_download_progress, tmp_wav):
        seg1 = _fake_segment(0.0, 1.5, "a")
        seg2 = _fake_segment(1.5, 4.25, "b")
        info = _fake_info(duration=5.0)
        engine = _loaded_engine(mock_model_cls, [seg1, seg2], info)

        calls = []
        engine.transcribe(tmp_wav, progress_num_cb=lambda done, total: calls.append((done, total)))

        assert calls == [(1500, 5000), (4250, 5000), (5000, 5000)]

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_detected_language_used_when_language_none(self, mock_model_cls, mock_download_progress, tmp_wav):
        seg1 = _fake_segment(0.0, 1.0, "a")
        info = _fake_info(language="fr", duration=1.0)
        engine = _loaded_engine(mock_model_cls, [seg1], info)

        result = engine.transcribe(tmp_wav, language=None)

        assert result[0]["language"] == "fr"

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_requested_language_overrides_detected(self, mock_model_cls, mock_download_progress, tmp_wav):
        seg1 = _fake_segment(0.0, 1.0, "a")
        info = _fake_info(language="fr", duration=1.0)
        engine = _loaded_engine(mock_model_cls, [seg1], info)

        result = engine.transcribe(tmp_wav, language="en")

        assert result[0]["language"] == "en"


@patch("ccgen.engines.captions.whisper_engine.download_progress")
@patch("ccgen.engines.captions.whisper_engine.WhisperModel")
class TestLongFiles:
    """A film is heard in parts, so its first lines don't wait for all of it."""

    RATE = 16000

    def _film(self, minutes: float, quiet_at: float) -> np.ndarray:
        """Steady sound with one pause of half a second."""
        sound = np.full(int(minutes * 60 * self.RATE), 0.2, dtype=np.float32)
        sound[int(quiet_at * self.RATE): int((quiet_at + 0.5) * self.RATE)] = 0.0
        return sound

    def test_parts_are_cut_in_a_pause_and_keep_the_files_time(self, mock_model_cls, mock_download_progress):
        model = mock_model_cls.return_value
        model.transcribe.side_effect = lambda *_args, **_kwargs: ([_fake_segment(1.0, 2.0, " Hi.")], _fake_info("ur"))
        engine = WhisperEngine(model_name="tiny", device="cpu")
        engine.load()
        found = engine.transcribe(self._film(8, quiet_at=280.0))
        sizes = [call.args[0].size / self.RATE for call in model.transcribe.call_args_list]
        assert len(sizes) == 2 and sum(sizes) == 480
        assert 280.0 < sizes[0] < 280.5
        assert [(s["id"], s["start"]) for s in found] == [(0, 1.0), (1, sizes[0] + 1.0)]
        assert model.transcribe.call_args.kwargs["language"] == "ur"  # as heard in the first part

    def test_a_part_without_speech_does_not_choose_the_language(self, mock_model_cls, mock_download_progress):
        model = mock_model_cls.return_value
        music = SimpleNamespace(language="cy", duration=280.0, duration_after_vad=0.0)
        model.transcribe.side_effect = [([], music), ([_fake_segment(1.0, 2.0, " Hi.")], _fake_info("ur"))]
        engine = WhisperEngine(model_name="tiny", device="cpu")
        engine.load()
        assert [s["language"] for s in engine.transcribe(self._film(8, quiet_at=280.0))] == ["ur"]
        assert model.transcribe.call_args.kwargs["language"] is None

    def test_a_short_rest_is_not_left_for_a_part_of_its_own(self, mock_model_cls, mock_download_progress):
        model = mock_model_cls.return_value
        model.transcribe.return_value = ([], _fake_info())
        engine = WhisperEngine(model_name="tiny", device="cpu")
        engine.load()
        engine.transcribe(self._film(5.4, quiet_at=100.0))
        assert model.transcribe.call_count == 1


def _broken_after(segments, error):
    """A model's lazy segments, ending in `error` instead of the end of the file."""
    yield from segments
    raise error


@patch("ccgen.engines.captions.whisper_engine.download_progress")
@patch("ccgen.engines.captions.whisper_engine.WhisperModel")
class TestGoesOn:
    """A GPU or the memory giving out in the middle of a file."""

    AUDIO = np.zeros(16000 * 10, dtype=np.float32)

    @patch("ccgen.engines.devices.ct2_gpu_compute_type", return_value="float16")
    def test_the_processor_goes_on_where_the_gpu_stopped(self, _, mock_model_cls, mock_download_progress):
        first = [_fake_segment(0.0, 4.0, " One.", [_fake_word(" One.", 0.5, 1.0)])]
        rest = [_fake_segment(1.0, 3.0, " Two.", [_fake_word(" Two.", 1.0, 2.0)])]
        gpu, cpu = MagicMock(), MagicMock()
        gpu.transcribe.return_value = (_broken_after(first, RuntimeError("cuBLAS failed")), _fake_info("ur"))
        cpu.transcribe.return_value = (rest, _fake_info("en", 6.0))
        mock_model_cls.side_effect = [gpu, cpu]
        engine = WhisperEngine(model_name="tiny")
        engine.load()
        streamed, progress = [], []
        found = engine.transcribe(self.AUDIO, segment_cb=streamed.append,
                                  progress_num_cb=lambda done, total: progress.append((done, total)))
        assert [(s["id"], s["text"], s["start"], s["end"]) for s in found] == [
            (0, " One.", 0.0, 4.0), (1, " Two.", 5.0, 7.0)]
        assert found[1]["words"][0]["start"] == 5.0
        assert streamed == found and progress == [(4000, 10000), (7000, 10000), (10000, 10000)]
        assert cpu.transcribe.call_args.args[0].size == 16000 * 6  # only the rest is listened to
        assert cpu.transcribe.call_args.kwargs["language"] == "ur"  # as heard at the start
        assert engine.notes == []

    def test_a_smaller_model_takes_over_when_memory_runs_out(self, mock_model_cls, mock_download_progress):
        big, small = MagicMock(), MagicMock()
        big.transcribe.side_effect = RuntimeError("std::bad_alloc")
        small.transcribe.return_value = ([_fake_segment(0.0, 1.0, " Hi.")], _fake_info())
        mock_model_cls.side_effect = [big, small]
        engine = WhisperEngine(model_name="large-v3", device="cpu")
        engine.load()
        assert [s["text"] for s in engine.transcribe(self.AUDIO)] == [" Hi."]
        assert mock_model_cls.call_args.args == ("large-v3-turbo",)
        assert "smaller large-v3-turbo model" in engine.notes[0]

    def test_a_model_that_does_not_fit_gives_way_while_loading(self, mock_model_cls, mock_download_progress):
        mock_model_cls.side_effect = [MemoryError(), MagicMock()]
        engine = WhisperEngine(model_name="small", device="cpu")
        engine.load()
        assert mock_model_cls.call_args.args == ("base",) and engine.notes

    def test_other_errors_are_not_hidden(self, mock_model_cls, mock_download_progress):
        mock_model_cls.return_value.transcribe.side_effect = ValueError("bad audio")
        engine = WhisperEngine(model_name="large-v3", device="cpu")
        engine.load()
        with pytest.raises(RuntimeError, match="bad audio"):
            engine.transcribe(self.AUDIO)
        assert mock_model_cls.call_count == 1


class TestIsLoadedAndUnload:
    def test_is_loaded_false_before_load(self):
        engine = WhisperEngine()
        assert engine.is_loaded() is False

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_unload_clears_model(self, mock_model_cls, mock_download_progress):
        engine = _loaded_engine(mock_model_cls, [], _fake_info())
        assert engine.is_loaded() is True
        engine.unload()
        assert engine.is_loaded() is False
