# urdu_roman_map.py - Urdu (Nastaliq) <-> Roman Urdu, as people type it
#
# indic-transliteration's "urdu" scheme follows Sanskrit's sounds and barely converts Urdu text, and
# Urdu leaves out its short vowels, so no letter table can give "zaban" for "زبان". Spellings are looked up
# in three steps: the everyday words below, then what people wrote for other words (words that don't
# follow the rules), then rules for a letter between its neighbours, learned from the same people.
# scripts/make_roman_urdu.py builds the last two from the Dakshina dataset.

import gzip
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Optional

_LEARNED = Path(__file__).resolve().parents[2] / "assets" / "roman_urdu.json.gz"

_WORD_MAP: dict[str, str] = {
    "کیا": "kya", "حال": "haal", "ہے": "hai", "پیارے": "piyare", "ہو": "ho",
    "تم": "tum", "میں": "mein", "نہیں": "nahi", "ہاں": "haan", "کیسے": "kaise",
    "کیوں": "kyun", "کہاں": "kahan", "کب": "kab", "کون": "kaun", "یہ": "yeh",
    "وہ": "woh", "اور": "aur", "کی": "ki", "کا": "ka", "کے": "ke",
    "سے": "se", "پر": "par", "کو": "ko", "ایک": "ek", "بہت": "bohat",
    "اچھا": "acha", "شکریہ": "shukriya", "خدا": "khuda", "حافظ": "hafiz",
    "سلام": "salam", "وقت": "waqt", "دن": "din", "رات": "raat", "پانی": "pani",
    "کھانا": "khana", "جانا": "jana", "آنا": "aana", "کرنا": "karna", "ہونا": "hona",
    "میرا": "mera", "تیرا": "tera", "اپنا": "apna", "دوست": "dost", "گھر": "ghar",
    "کام": "kaam", "زندگی": "zindagi", "محبت": "mohabbat", "خوش": "khush", "غم": "gham",
}
_REVERSE_WORD_MAP: dict[str, str] = {roman: urdu for urdu, roman in _WORD_MAP.items()}

# How many letters before and after a rule looks at, from the most general to the most exact.
WINDOWS = ((0, 0), (0, 1), (1, 1), (1, 2), (2, 2), (3, 3))
# Put around a word, so that rules know its beginning and end.
EDGE = "###"

_URDU_RUN = re.compile("[\u0610-\u061a\u0620-\u065f\u066e-\u06d3\u06d5-\u06dc\u06df-\u06e8\u06ea-\u06ef\u06fa-\u06ff\u200c]+")
# Vowel marks, which most writing leaves out, and the joiner inside words.
_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e8\u06ea-\u06ed\u200c]")
# Letters of Arabic keyboards, by the Urdu ones they stand for.
_SAME_LETTERS = str.maketrans({"\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9", "\u0647": "\u06c1", "\u0629": "\u06c3"})
_SIGNS = str.maketrans({
    "\u061f": "?", "\u060c": ",", "\u06d4": ".", "\u061b": ";", "\u066a": "%", "\u066b": ".", "\u066c": ",",
    **{chr(first + digit): str(digit) for first in (0x660, 0x6F0) for digit in range(10)},
})
_ROMAN_RUN = re.compile(r"[A-Za-z]+(?:['\u2019-][A-Za-z]+)*")
_URDU_SIGNS = str.maketrans({"?": "\u061f", ",": "\u060c", ";": "\u061b"})
# A dot ends a sentence, unless a digit or letter follows (3.5, example.com).
_FULL_STOP = re.compile(r"\.(?!\w)")


def urdu_to_roman(text: str) -> str:
    """Convert Urdu (Nastaliq) text to informal Roman Urdu; what isn't Urdu stays as it is."""
    return _URDU_RUN.sub(lambda run: _roman_word(run.group()), text).translate(_SIGNS)


def roman_to_urdu(text: str) -> str:
    """Convert Roman Urdu text to Urdu (Nastaliq) script."""
    urdu = _ROMAN_RUN.sub(lambda run: _urdu_word(run.group()), text)
    return _FULL_STOP.sub("\u06d4", urdu.translate(_URDU_SIGNS))


def _roman_word(word: str) -> str:
    word = plain_urdu(word)
    learned = _learned()["to_roman"]
    return _WORD_MAP.get(word) or learned["words"].get(word) or by_rules(learned["rules"], word)


def _urdu_word(word: str) -> str:
    word = word.lower().replace("\u2019", "'")
    learned = _learned()["to_urdu"]
    return _REVERSE_WORD_MAP.get(word) or learned["words"].get(word) or by_rules(learned["rules"], word)


def plain_urdu(word: str) -> str:
    """A word without vowel marks, in Urdu's own letters, as spellings are looked up."""
    return _MARKS.sub("", word.replace("\u0627\u0653", "\u0622")).translate(_SAME_LETTERS)


def by_rules(rules: Mapping[str, str], word: str) -> str:
    """A word spelled letter by letter."""
    padded = EDGE + word + EDGE
    return "".join(spell_by_rules(rules, padded, i + len(EDGE)) or "" for i in range(len(word)))


def spell_by_rules(rules: Mapping[str, str], text: str, index: int) -> Optional[str]:
    """How the letter at `index` is spelled there, by the most exact rule that fits; None without one."""
    for window in reversed(WINDOWS):
        before, after = window
        if before <= index and index + after < len(text):
            spelling = rules.get(context_key(text, index, window))
            if spelling is not None:
                return spelling
    return None


def context_key(text: str, index: int, window: tuple[int, int]) -> str:
    """What a rule is filed under: how far it looks, and the letters it sees."""
    before, after = window
    return f"{before}{after}{text[index - before: index + after + 1]}"


@lru_cache(maxsize=1)
def _learned() -> dict[str, dict[str, dict[str, str]]]:
    """The spellings learned from people, read once."""
    return json.loads(gzip.decompress(_LEARNED.read_bytes()).decode("utf-8"))
