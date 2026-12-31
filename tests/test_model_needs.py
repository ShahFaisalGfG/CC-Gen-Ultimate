# test_model_needs.py - what Start will download first

import pytest

from ccgen.core import jobs
from ccgen.utils import model_needs


@pytest.fixture(autouse=True)
def _nothing_downloaded(monkeypatch):
    monkeypatch.setattr(model_needs.model_status, "whisper_cached", lambda name: False)
    for check in ("engine_files_cached", "voice_print_cached", "separator_cached"):
        monkeypatch.setattr(model_needs.voice_files, check, lambda *args: False)


def _names(goal, has_media=True, has_text=False, voices=(), **options):
    chosen = {**jobs.studio_options({}), "target_language": "es", "model_name": "small", **options}
    return [name for name, size in model_needs.missing_studio_models(goal, chosen, has_media, has_text, voices) if size]


def test_captions_need_only_the_speech_model():
    assert _names("captions") == ["Whisper small"]


def test_a_cloned_dub_names_everything_it_uses_once():
    assert _names("dub", voice="original") == [
        "Whisper small", "OmniVoice voice cloning", "the speaker detector", "the background sound model"]


def test_stock_voices_need_the_speaker_detector_too():
    assert _names("dub", voice="kokoro:ef_dora", background="remove") == [
        "Whisper small", "Kokoro voices", "the speaker detector"]


def test_a_subtitle_is_not_listened_to():
    assert _names("dub", has_text=True, voice="stock", background="remove", speakers="single") == ["Kokoro voices"]
    assert _names("translate", has_media=False, has_text=True) == []


def test_a_speakers_own_cloned_voice_counts():
    assert "OmniVoice voice cloning" in _names("dub", voice="stock", voices=["original"])


def test_the_note_names_the_size_and_the_time():
    note = model_needs.download_note([("OmniVoice voice cloning", 3_750_000_000)])
    assert note.startswith("Start downloads OmniVoice voice cloning (") and "about 10 min" in note
    assert model_needs.download_note([]) == ""
