# test_keep_responsive.py - Keep the PC responsive: models on the processor leave one thread free
#
# Every model is mocked; nothing is downloaded or loaded.

import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import torch
from fastapi.testclient import TestClient

from ccgen.api.app import app
from ccgen.api.services import settings_service
from ccgen.config.defaults import get_default_settings
from ccgen.config.translation_models import models_for
from ccgen.engines import devices
from ccgen.engines.captions.whisper_engine import WhisperEngine
from ccgen.engines.devices import Accelerator
from ccgen.engines.speech import omnivoice_engine, voice_print, xtts_engine
from ccgen.engines.translation import argos_engine, ct2_engine, fidelity, llama_engine
from ccgen.engines.transliteration import neural_engine, rekhta_backend
from ccgen.utils import asset_registry


@pytest.fixture
def pc(monkeypatch):
    """Pretend this PC has `threads` logical processor threads, with the switch on or off."""

    def set_up(threads: int, on: bool = True) -> None:
        monkeypatch.setattr(devices.os, "cpu_count", lambda: threads)
        monkeypatch.setattr(devices, "keep_responsive", lambda: on)

    return set_up


@pytest.fixture
def saved_settings(tmp_path, monkeypatch):
    """Point the settings file at a scratch file."""
    path = str(tmp_path / "settings.json")
    monkeypatch.setattr("ccgen.utils.settings.get_settings_file", lambda: path)
    monkeypatch.setattr("ccgen.api.services.settings_service.configure_from_settings", lambda *args: None)
    return path


class _Options:
    """A stand-in for onnxruntime.SessionOptions that keeps only what is set on it."""


def _fake_onnxruntime(providers: list[str]) -> MagicMock:
    ort = MagicMock()
    ort.get_available_providers.return_value = providers
    ort.SessionOptions = _Options
    return ort


class TestCpuThreads:
    def test_a_count_that_takes_every_thread_leaves_one_free(self, pc):
        pc(4)
        assert devices.cpu_threads(4) == 3

    def test_a_count_below_the_cap_is_left_alone(self, pc):
        pc(16)
        assert devices.cpu_threads(4) == 4

    def test_never_fewer_than_one(self, pc):
        pc(1)
        assert devices.cpu_threads(4) == 1
        pc(2)
        assert devices.cpu_threads(4) == 1

    def test_an_unknown_thread_count_runs_one(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(devices.os, "cpu_count", lambda: None)
        assert devices.cpu_threads(4) == 1

    def test_switched_off_keeps_the_runtime_count(self, pc):
        pc(4, on=False)
        assert devices.cpu_threads(4) == 4

    def test_an_explicit_choice_wins_over_the_saved_one(self, pc):
        pc(4, on=False)
        assert devices.cpu_threads(4, keep_free=True) == 3


class TestRunsAtOnce:
    @pytest.mark.parametrize(("threads", "cores", "on", "expected"), [
        (8, 4, True, 4),    # each run brings a thread to the session's 4, and one stays free
        (4, 2, True, 2),
        (4, 4, True, 1),    # no threads beside the cores: one line after another
        (4, 4, False, 1),
        (32, 16, True, 4),  # more gain nothing
        (1, 1, True, 1),
    ])
    def test_as_many_as_the_free_threads_allow(self, pc, monkeypatch, threads, cores, on, expected):
        pc(threads, on)
        monkeypatch.setattr(devices, "physical_cores", lambda: cores)
        assert devices.runs_at_once() == expected

    def test_kokoro_speaks_several_lines_only_on_the_processor(self, pc, monkeypatch):
        from ccgen.engines.speech.kokoro_engine import KokoroEngine

        pc(8)
        monkeypatch.setattr(devices, "physical_cores", lambda: 4)
        engine = KokoroEngine(MagicMock(key="kokoro:a"), "auto")
        engine.device_label = "CPU"
        assert engine.lines_at_once() == 4
        engine.device_label = "GPU (DirectML)"
        assert engine.lines_at_once() == 1


class TestSavedSetting:
    def test_on_by_default(self, saved_settings):
        assert get_default_settings()["performance"]["keep_responsive"] is True
        assert devices.keep_responsive() is True

    def test_follows_the_saved_value(self, saved_settings):
        settings_service.set_one("performance.keep_responsive", False)
        assert devices.keep_responsive() is False

    def test_a_value_that_is_not_true_or_false_counts_as_on(self, monkeypatch):
        monkeypatch.setattr(devices, "load_settings", lambda: {"performance": {"keep_responsive": "no"}})
        assert devices.keep_responsive() is True

    def test_the_command_line_takes_on_and_off(self):
        assert settings_service.parse_value("performance.keep_responsive", "off") is False
        assert settings_service.parse_value("performance.keep_responsive", "true") is True
        with pytest.raises(ValueError, match="true or false"):
            settings_service.parse_value("performance.keep_responsive", "half")

    def test_the_api_saves_it_for_the_engines(self, saved_settings):
        client = TestClient(app)
        response = client.patch("/settings", json={"values": {"performance.keep_responsive": False}})
        assert response.status_code == 200
        assert devices.keep_responsive() is False


class TestTorchThreads:
    @pytest.fixture
    def fake_torch(self, monkeypatch):
        state = {"threads": 4}
        fake = MagicMock()
        fake.get_num_threads.side_effect = lambda: state["threads"]
        fake.set_num_threads.side_effect = lambda n: state.update(threads=n)
        monkeypatch.setitem(sys.modules, "torch", fake)
        monkeypatch.setattr(devices, "_torch_threads", None)
        return state

    def test_lowers_torchs_own_count(self, fake_torch, pc):
        pc(4)
        assert devices.limit_torch_threads() == 3
        assert fake_torch["threads"] == 3

    def test_switching_off_gives_the_thread_back(self, fake_torch, pc):
        pc(4)
        devices.limit_torch_threads()
        pc(4, on=False)
        assert devices.limit_torch_threads() == 4
        assert fake_torch["threads"] == 4

    def test_a_count_below_the_cap_is_left_alone(self, fake_torch, pc):
        pc(16)
        assert devices.limit_torch_threads() == 4


class TestOnnxSessions:
    def test_a_processor_session_leaves_one_thread_free(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(devices, "physical_cores", lambda: 4)
        ort = _fake_onnxruntime(["CPUExecutionProvider"])
        with patch.dict(sys.modules, {"onnxruntime": ort}):
            devices.onnx_session("voice.onnx")
        assert ort.InferenceSession.call_args.kwargs["sess_options"].intra_op_num_threads == 3

    def test_a_gpu_session_is_left_alone(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(devices, "physical_cores", lambda: 4)
        ort = _fake_onnxruntime(["DmlExecutionProvider", "CPUExecutionProvider"])
        with patch.dict(sys.modules, {"onnxruntime": ort}):
            _, accelerator = devices.onnx_session("voice.onnx")
        assert accelerator.is_gpu
        assert not hasattr(ort.InferenceSession.call_args.kwargs["sess_options"], "intra_op_num_threads")

    def test_the_meaning_check_leaves_one_thread_free(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(fidelity, "physical_cores", lambda: 4)
        ort = _fake_onnxruntime(["CPUExecutionProvider"])
        with patch.dict(sys.modules, {"onnxruntime": ort, "tokenizers": MagicMock()}):
            fidelity._load("meaning-model")
        assert ort.InferenceSession.call_args.kwargs["sess_options"].intra_op_num_threads == 3


class TestCTranslate2:
    def test_threads_by_device(self, pc):
        pc(4)
        assert devices.ct2_threads("cpu") == 3
        assert devices.ct2_threads("cuda") == 0

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_whisper_on_the_processor(self, model_cls, _, pc):
        pc(4)
        WhisperEngine(model_name="tiny", device="cpu", compute_type="int8").load()
        assert model_cls.call_args.kwargs["cpu_threads"] == 3

    @patch("ccgen.engines.captions.whisper_engine.download_progress")
    @patch("ccgen.engines.captions.whisper_engine.WhisperModel")
    def test_whisper_on_a_gpu_is_left_alone(self, model_cls, _, pc):
        pc(4)
        WhisperEngine(model_name="tiny", device="cuda", compute_type="float16").load()
        assert model_cls.call_args.kwargs["cpu_threads"] == 0  # CTranslate2's own default

    @patch("ccgen.utils.asset_registry.download_progress")
    @patch("faster_whisper.WhisperModel")
    def test_whisper_download_check(self, model_cls, _, pc):
        pc(2)
        asset_registry._download_whisper("tiny", None)
        assert model_cls.call_args.kwargs["cpu_threads"] == 1

    def test_translation_models_on_the_processor(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(devices, "ct2_gpu_compute_type", lambda: None)
        monkeypatch.setattr(ct2_engine, "_load_tokenizer", lambda model: MagicMock())
        translator = MagicMock()
        monkeypatch.setattr(ct2_engine.ctranslate2, "Translator", translator)
        model = models_for("opus_mt", "en", "es")[0]
        ct2_engine.Ct2Engine("opus_mt", "en", "es")._load(model, "model-folder")
        assert translator.call_args.kwargs == {"device": "cpu", "compute_type": "int8", "intra_threads": 3}

    def test_argos_on_the_processor(self, pc, monkeypatch):
        pc(4)
        limited = MagicMock()
        monkeypatch.setattr(argos_engine, "limit_torch_threads", limited)
        monkeypatch.setattr(argos_engine.argostranslate.settings, "device", "cpu")
        monkeypatch.setattr(argos_engine.argostranslate.settings, "intra_threads", 0)
        monkeypatch.setattr(argos_engine.argostranslate.translate, "get_translation_from_codes",
                            lambda source, target: MagicMock())
        argos_engine.ArgosEngine("en", "es")._get_engine()
        assert argos_engine.argostranslate.settings.intra_threads == 3
        limited.assert_called_once()


class TestLlama:
    def test_hy_mt2_leaves_one_thread_free(self, pc, monkeypatch):
        pc(4)
        monkeypatch.setattr(llama_engine, "physical_cores", lambda: 4)
        llama_cpp = SimpleNamespace(Llama=MagicMock())
        with patch.dict(sys.modules, {"llama_cpp": llama_cpp}):
            llama_engine._load("model.gguf")
        assert llama_cpp.Llama.call_args.kwargs["n_threads"] == 3


class TestPyTorchModels:
    def test_xtts_on_the_processor(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(xtts_engine, "limit_torch_threads", limited)
        xtts_engine._place(MagicMock(), Accelerator(torch.device("cpu"), "CPU"))
        limited.assert_called_once()

    def test_xtts_on_a_gpu_is_left_alone(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(xtts_engine, "limit_torch_threads", limited)
        xtts_engine._place(MagicMock(), Accelerator(torch.device("cpu"), "GPU (test)"))
        limited.assert_not_called()

    def test_omnivoice_on_the_processor(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(omnivoice_engine, "limit_torch_threads", limited)
        omnivoice_engine._place(MagicMock(), Accelerator(torch.device("cpu"), "CPU"))
        limited.assert_called_once()

    def test_the_speaker_detector(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(voice_print, "limit_torch_threads", limited)
        monkeypatch.setattr(voice_print, "ensure_voice_print", lambda: "wespeaker.onnx")
        with patch.dict(sys.modules, {"onnxruntime": MagicMock()}):
            voice_print._load()
        limited.assert_called_once()

    def test_neural_transliteration(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(neural_engine, "limit_torch_threads", limited)
        monkeypatch.setattr(neural_engine._m2m_models, "get_or_load", lambda key, loader: (MagicMock(), MagicMock()))
        engine = neural_engine.NeuralEngine("urdu", "roman")
        engine._load_m2m100(next(iter(neural_engine.ModelRepos.M2M100)), None)
        limited.assert_called_once()

    def test_hindi_to_urdu(self, monkeypatch):
        limited = MagicMock()
        monkeypatch.setattr(rekhta_backend, "limit_torch_threads", limited)
        monkeypatch.setattr(rekhta_backend._rekhta_models, "get_or_load",
                            lambda key, loader: (MagicMock(), MagicMock(), MagicMock()))
        rekhta_backend.RekhtaBackend().load()
        limited.assert_called_once()


def test_the_api_answers_before_the_speech_libraries_load():
    """Settings and models are needed at once; torch and the engines only once a job starts."""
    heavy = ("torch", "ctranslate2", "transformers", "faster_whisper", "ccgen.core.tasks.registry")
    code = f"import sys, ccgen.api.embedded; print([name for name in {heavy!r} if name in sys.modules])"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert result.stdout.strip() == "[]", result.stdout + result.stderr
