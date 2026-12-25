# test_argos_engine.py - unit tests for ccgen.engines.translation.argos_engine

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ccgen.core import Segment
from ccgen.engines.translation import argos_engine
from ccgen.engines.translation.argos_engine import ArgosEngine


def _segment(text: str, seg_id: int = 0) -> Segment:
    return Segment(id=seg_id, start=0.0, end=1.0, text=text, words=[], language="en")


class _FakePackage:
    def __init__(self, from_code: str, to_code: str) -> None:
        self.from_code = from_code
        self.to_code = to_code
        self.package_version = "1.0"
        self.links = [f"https://example.test/{from_code}_{to_code}.argosmodel"]


@pytest.fixture
def downloads(monkeypatch, tmp_path):
    """Answers archive downloads with a small file, and lists the links asked for."""
    asked: list[str] = []

    def download_archive(urls, destination):
        asked.extend(urls)
        Path(destination).write_bytes(b"archive")

    monkeypatch.setattr(argos_engine, "download_archive", download_archive)
    monkeypatch.setattr(argos_engine.argostranslate.settings, "downloads_dir", tmp_path)
    return asked


class TestEnsureModelAlreadyInstalled:
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_skips_download(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        mock_translate.get_translation_from_codes.return_value = MagicMock()
        engine = ArgosEngine("en", "es")
        engine.ensure_model()
        mock_package.update_package_index.assert_not_called()
        mock_package.install_from_path.assert_not_called()

    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_does_not_call_progress_cb(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        mock_translate.get_translation_from_codes.return_value = MagicMock()
        engine = ArgosEngine("en", "es")
        progress_cb = MagicMock()
        engine.ensure_model(progress_cb=progress_cb)
        progress_cb.assert_not_called()


class TestEnsureModelDownload:
    @patch("ccgen.engines.translation.argos_engine.download_progress")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_downloads_and_installs(self, mock_package, mock_translate, mock_download_progress, downloads, tmp_path):
        mock_package.get_installed_packages.return_value = []
        fake_pkg = _FakePackage("en", "es")
        mock_package.get_available_packages.return_value = [fake_pkg]
        mock_translate.get_translation_from_codes.return_value = MagicMock()

        engine = ArgosEngine("en", "es")
        engine.ensure_model()

        mock_package.update_package_index.assert_called_once()
        assert downloads == fake_pkg.links
        mock_package.install_from_path.assert_called_once_with(tmp_path / "translate-en_es-1.0.argosmodel")
        assert list(tmp_path.iterdir()) == []  # the archive is deleted once it is installed

    @patch("ccgen.engines.translation.argos_engine.download_progress")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_wraps_download_in_progress_context(self, mock_package, mock_translate, mock_download_progress, downloads):
        mock_package.get_installed_packages.return_value = []
        fake_pkg = _FakePackage("en", "es")
        mock_package.get_available_packages.return_value = [fake_pkg]
        mock_translate.get_translation_from_codes.return_value = MagicMock()

        engine = ArgosEngine("en", "es")
        cb = MagicMock()
        engine.ensure_model(progress_num_cb=cb)

        mock_download_progress.assert_called_once_with(cb)

    @patch("ccgen.engines.translation.argos_engine.download_progress")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_progress_cb_messages(self, mock_package, mock_translate, mock_download_progress, downloads):
        mock_package.get_installed_packages.return_value = []
        fake_pkg = _FakePackage("en", "es")
        mock_package.get_available_packages.return_value = [fake_pkg]
        mock_translate.get_translation_from_codes.return_value = MagicMock()

        engine = ArgosEngine("en", "es")
        messages = []
        engine.ensure_model(progress_cb=messages.append)

        assert messages == [
            "Downloading translation model en→es...",
            "Installing...",
            "Translation model ready.",
        ]


class TestEnsureModelUnsupportedPair:
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_raises_runtime_error(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = []
        mock_package.get_available_packages.return_value = [_FakePackage("fr", "de")]
        engine = ArgosEngine("en", "es")
        with pytest.raises(RuntimeError, match="No translation package for en→es"):
            engine.ensure_model()


class TestTranslateSegmentsBeforeEnsureModel:
    def test_raises_runtime_error(self):
        engine = ArgosEngine("en", "es")
        with pytest.raises(RuntimeError, match="Call ensure_model"):
            engine.translate_segments([_segment("Hello")])


class TestTranslateSegments:
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_translates_and_preserves_timing(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        fake_engine = MagicMock()
        fake_engine.translate.return_value = "Hola"
        mock_translate.get_translation_from_codes.return_value = fake_engine

        engine = ArgosEngine("en", "es")
        engine.ensure_model()
        result = engine.translate_segments([_segment("Hello", seg_id=3)])

        assert result[0]["id"] == 3
        assert result[0]["translated"] == "Hola"
        assert result[0]["language"] == "es"

    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_progress_num_cb_per_segment(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        fake_engine = MagicMock()
        fake_engine.translate.return_value = "x"
        mock_translate.get_translation_from_codes.return_value = fake_engine

        engine = ArgosEngine("en", "es")
        engine.ensure_model()
        calls = []
        engine.translate_segments(
            [_segment("a", 0), _segment("b", 1)],
            progress_num_cb=lambda done, total: calls.append((done, total)),
        )
        assert calls == [(1, 2), (2, 2)]

    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_segment_cb_receives_each_translated_segment(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        fake_engine = MagicMock()
        fake_engine.translate.return_value = "Hola"
        mock_translate.get_translation_from_codes.return_value = fake_engine

        engine = ArgosEngine("en", "es")
        engine.ensure_model()
        received = []
        engine.translate_segments([_segment("Hello", seg_id=5)], segment_cb=received.append)

        assert len(received) == 1
        assert received[0]["id"] == 5
        assert received[0]["translated"] == "Hola"


class TestSetPair:
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_resets_engine(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es")]
        mock_translate.get_translation_from_codes.return_value = MagicMock()
        engine = ArgosEngine("en", "es")
        engine.ensure_model()
        engine.set_pair("en", "fr")
        with pytest.raises(RuntimeError, match="Call ensure_model"):
            engine.translate_segments([_segment("Hello")])


class TestListInstalled:
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_formats_pairs(self, mock_package):
        mock_package.get_installed_packages.return_value = [_FakePackage("en", "es"), _FakePackage("en", "fr")]
        engine = ArgosEngine()
        assert engine.list_installed() == ["en→es", "en→fr"]


class TestPivotThroughEnglish:
    @patch("ccgen.engines.translation.argos_engine.download_progress")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_installs_both_legs_when_no_direct_pair(self, mock_package, mock_translate, mock_download_progress, downloads):
        mock_package.get_installed_packages.return_value = []
        ur_en, en_fr = _FakePackage("ur", "en"), _FakePackage("en", "fr")
        mock_package.get_available_packages.return_value = [ur_en, en_fr]
        mock_translate.get_translation_from_codes.return_value = MagicMock()

        ArgosEngine("ur", "fr").ensure_model()

        installed = [c.args[0].name for c in mock_package.install_from_path.call_args_list]
        assert installed == ["translate-ur_en-1.0.argosmodel", "translate-en_fr-1.0.argosmodel"]

    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_installed_legs_count_as_ready(self, mock_package, mock_translate):
        mock_package.get_installed_packages.return_value = [_FakePackage("ur", "en"), _FakePackage("en", "fr")]
        mock_translate.get_translation_from_codes.return_value = MagicMock()

        ArgosEngine("ur", "fr").ensure_model()

        mock_package.update_package_index.assert_not_called()

    @patch("ccgen.engines.translation.argos_engine.argostranslate.translate")
    @patch("ccgen.engines.translation.argos_engine.argostranslate.package")
    def test_missing_leg_reports_requested_pair(self, mock_package, mock_translate, downloads):
        mock_package.get_installed_packages.return_value = []
        mock_package.get_available_packages.return_value = [_FakePackage("ur", "en")]

        with pytest.raises(RuntimeError, match="No translation package for ur→fr"):
            ArgosEngine("ur", "fr").ensure_model()
