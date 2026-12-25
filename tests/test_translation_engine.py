# test_translation_engine.py — unit tests for ccgen.engines.translation.argos_engine

from unittest.mock import MagicMock, patch

import pytest

from ccgen.engines.translation import argos_engine
from ccgen.engines.translation.argos_engine import ArgosEngine


class TestArgosEngine:
    def _make_translator(self, installed: bool = False) -> ArgosEngine:
        t = ArgosEngine(source_lang="en", target_lang="es")
        if installed:
            pkg = MagicMock()
            pkg.from_code = "en"
            pkg.to_code = "es"
            with patch(
                "ccgen.engines.translation.argos_engine.argostranslate.package.get_installed_packages",
                return_value=[pkg],
            ):
                engine = MagicMock()
                engine.translate.return_value = "Hola mundo"
                with patch(
                    "ccgen.engines.translation.argos_engine.argostranslate.translate.get_translation_from_codes",
                    return_value=engine,
                ):
                    t.ensure_model()
        return t

    def test_ensure_model_skips_download_when_installed(self):
        t = ArgosEngine(source_lang="en", target_lang="es")
        pkg = MagicMock()
        pkg.from_code = "en"
        pkg.to_code = "es"
        engine = MagicMock()

        with patch(
            "ccgen.engines.translation.argos_engine.argostranslate.package.get_installed_packages",
            return_value=[pkg],
        ):
            with patch(
                "ccgen.engines.translation.argos_engine.argostranslate.translate.get_translation_from_codes",
                return_value=engine,
            ):
                with patch(
                    "ccgen.engines.translation.argos_engine.argostranslate.package.update_package_index"
                ) as mock_update:
                    t.ensure_model()
                    mock_update.assert_not_called()

    def test_a_package_is_fetched_installed_and_its_archive_deleted(self, tmp_path):
        pkg = MagicMock(from_code="en", to_code="es", package_version="1.9", links=["https://example.com/en_es"])
        archive = tmp_path / "translate-en_es-1.9.argosmodel"

        def fetch(links, path):
            assert (links, path) == (pkg.links, str(archive))
            archive.write_bytes(b"package")

        with (
            patch.object(argos_engine.argostranslate.package, "update_package_index"),
            patch.object(argos_engine.argostranslate.package, "get_available_packages", return_value=[pkg]),
            patch.object(argos_engine.argostranslate.package, "install_from_path") as install,
            patch.object(argos_engine.argostranslate.settings, "downloads_dir", tmp_path),
            patch.object(argos_engine, "download_archive", side_effect=fetch),
        ):
            argos_engine.install_route("en", "es")
        install.assert_called_once_with(archive)
        assert not archive.exists()

    def test_translate_without_ensure_raises(self, sample_segments):
        t = ArgosEngine()
        with pytest.raises(RuntimeError, match="ensure_model"):
            t.translate_segments(sample_segments)

    def test_translate_returns_translated_segments(self, sample_segments):
        t = ArgosEngine(source_lang="en", target_lang="es")
        pkg = MagicMock()
        pkg.from_code = "en"
        pkg.to_code = "es"
        engine = MagicMock()
        engine.translate.return_value = "Hola mundo, esto es una prueba."

        with patch(
            "ccgen.engines.translation.argos_engine.argostranslate.package.get_installed_packages",
            return_value=[pkg],
        ):
            with patch(
                "ccgen.engines.translation.argos_engine.argostranslate.translate.get_translation_from_codes",
                return_value=engine,
            ):
                t.ensure_model()
                result = t.translate_segments(sample_segments)

        assert len(result) == len(sample_segments)
        assert result[0]["language"] == "es"
        assert "translated" in result[0]
        assert result[0]["start"] == sample_segments[0]["start"]
        assert result[0]["end"] == sample_segments[0]["end"]

    def test_list_installed_returns_strings(self):
        t = ArgosEngine()
        pkg = MagicMock()
        pkg.from_code = "en"
        pkg.to_code = "es"
        with patch(
            "ccgen.engines.translation.argos_engine.argostranslate.package.get_installed_packages",
            return_value=[pkg],
        ):
            result = t.list_installed()
        assert result == ["en→es"]

    def test_unavailable_pair_raises(self):
        t = ArgosEngine(source_lang="xx", target_lang="yy")
        with patch(
            "ccgen.engines.translation.argos_engine.argostranslate.package.get_installed_packages",
            return_value=[],
        ):
            with patch(
                "ccgen.engines.translation.argos_engine.argostranslate.package.update_package_index"
            ):
                with patch(
                    "ccgen.engines.translation.argos_engine.argostranslate.package.get_available_packages",
                    return_value=[],
                ):
                    with pytest.raises(RuntimeError, match="No translation package"):
                        t.ensure_model()
