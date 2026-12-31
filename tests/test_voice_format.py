# test_voice_format.py - what voice.json holds, and which ones are refused (docs/voice-format.md)

import json
import re
from pathlib import Path

import pytest

from ccgen.core.voice_format import FORMAT, NewerFormat, read_voice, voice_data

_DOC = Path(__file__).resolve().parents[1] / "docs" / "voice-format.md"


@pytest.fixture
def data() -> dict:
    """The page's own example."""
    example = re.search(r"```json\n(.*?)```", _DOC.read_text(encoding="utf-8"), re.S)
    assert example
    return json.loads(example.group(1))


def test_the_page_describes_what_is_written(data):
    assert voice_data(read_voice(data)) == data and data["format"] == FORMAT
    described = re.findall(r"^\| `(\w+)` \|", _DOC.read_text(encoding="utf-8").split("| Field |")[1], re.M)
    assert described == list(data)


def test_a_voice_saved_before_the_number_is_format_1(data):
    del data["format"]
    assert read_voice(data).name == "My voice"


def test_a_newer_format_says_to_update(data):
    with pytest.raises(NewerFormat, match="Update the app"):
        read_voice({**data, "format": FORMAT + 1})


@pytest.mark.parametrize("change", [
    {"format": "1"}, {"format": True}, {"format": 0}, {"id": "../../../etc"}, {"id": "3f9a1c07be24\n"}, {"name": " "}, {"name": 5},
    {"language": None}, {"permission": ""}, {"seconds": "4"}, {"seconds": float("nan")}, {"words": "Good"}, {"words": [1]},
    {"words": [{"word": "a", "start": 0}]}, {"words": [{"word": "a", "start": 2, "end": 1}]},
    {"sentences": [{"text": "a", "start": -1, "end": 1}]}, {"sentences": [{"text": "a", "start": 0, "end": float("inf")}]},
])
def test_what_the_format_doesnt_allow_is_refused(data, change):
    with pytest.raises(ValueError):
        read_voice({**data, **change})


@pytest.mark.parametrize("data", [None, [], "voice", {}])
def test_anything_else_is_refused(data):
    with pytest.raises(ValueError):
        read_voice(data)
