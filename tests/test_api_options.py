# test_api_options.py - tests for GET /options (UI dropdown option lists)

import pytest
from fastapi.testclient import TestClient

from ccgen.api.app import app
from ccgen.config.defaults import LanguageOptions, ModelDefaults, TransliterationDefaults
from ccgen.engines import hardware


@pytest.fixture
def client():
    return TestClient(app)


class TestGetOptions:
    def test_status_ok(self, client):
        assert client.get("/options").status_code == 200

    def test_response_shape(self, client):
        data = client.get("/options").json()
        expected_keys = {
            "models", "languages", "translation_targets", "translation_engines",
            "translit_schemes", "translit_engines",
            "dub_modes", "dub_languages", "dub_qualities", "dub_speakers", "dub_outputs", "dub_backgrounds", "voices",
            "devices", "compute_types", "subtitle_formats", "profiles", "licences",
        }
        assert set(data.keys()) == expected_keys
        for key in expected_keys:
            assert isinstance(data[key], list)

    def test_models_match_defaults(self, client):
        data = client.get("/options").json()
        assert data["models"] == ModelDefaults.SUPPORTED_MODELS

    def test_languages_are_label_code_items(self, client):
        data = client.get("/options").json()
        assert len(data["languages"]) == len(LanguageOptions.TRANSCRIPTION)
        for item in data["languages"]:
            assert set(item.keys()) == {"label", "code"}

    def test_auto_detect_code_is_empty_string(self, client):
        data = client.get("/options").json()
        auto = next(item for item in data["languages"] if item["label"] == "Auto-detect")
        assert auto["code"] == ""

    def test_translation_targets_match_defaults(self, client):
        data = client.get("/options").json()
        codes = [item["code"] for item in data["translation_targets"]]
        assert codes == [code for _, code in LanguageOptions.TRANSLATION_TARGETS]

    def test_translit_schemes_match_defaults(self, client):
        data = client.get("/options").json()
        codes = [item["code"] for item in data["translit_schemes"]]
        assert codes == [code for _, code in TransliterationDefaults.SCHEMES]

    def test_translit_engines_match_defaults(self, client):
        data = client.get("/options").json()
        codes = [item["code"] for item in data["translit_engines"]]
        assert codes == [code for _, code in TransliterationDefaults.ENGINES]

    def test_dub_modes_put_voice_cloning_first_with_trade_offs(self, client):
        modes = client.get("/options").json()["dub_modes"]
        assert [m["code"] for m in modes] == ["auto", "omnivoice", "zonos", "xtts", "kokoro", "piper"]
        assert all(m["hint"] for m in modes)

    def test_voices_cover_urdu(self, client):
        voices = client.get("/options").json()["voices"]
        assert any(v["language"] == "ur" and v["engine"] == "piper" for v in voices)
        assert set(voices[0].keys()) == {"key", "engine", "language", "label", "use"}


def test_hardware_comes_with_the_profile_that_suits_it(client, monkeypatch):
    found = hardware.HardwareProfile(gpu="NVIDIA RTX 4090", vram_gb=24.0, ram_gb=64.0, physical_cores=16)
    monkeypatch.setattr(hardware, "detect", lambda: found)
    data = client.get("/hardware").json()
    assert data["recommended"] == "quality" and data["summary"] == found.summary
    assert (data["fingerprint"], data["gpu"], data["gpu_note"]) == (found.fingerprint, "NVIDIA RTX 4090", "")
