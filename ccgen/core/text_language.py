# text_language.py - tell which language a text is in, and which encoding an old text file has
#
# Only the languages the app works with are told apart, and only when the text leaves no doubt:
# the user is asked otherwise. The script decides first, then the small words every sentence uses.
# Languages in Latin letters are also weighed against close relatives the app doesn't offer, so
# Italian isn't taken for Spanish.

import codecs
import re
from collections import Counter
from typing import Iterable

from charset_normalizer import from_bytes

_MIN_LETTERS = 20
# Of all letters, at least this share has to be in one script.
_MOSTLY = 0.7
# Japanese is at least this much kana, also in formal writing.
_KANA_SHARE = 0.35

_SCRIPTS = {
    "arabic": re.compile(r"[\u0600-\u06ff]"),
    "cyrillic": re.compile(r"[\u0400-\u04ff]"),
    "devanagari": re.compile(r"[\u0900-\u097f]"),
    "kana": re.compile(r"[\u3040-\u30ff]"),
    "han": re.compile(r"[\u4e00-\u9fff]"),
    "hangul": re.compile(r"[\uac00-\ud7af]"),
    "latin": re.compile(r"[A-Za-z\u00c0-\u024f]"),
}
# Letters Urdu has and neither Arabic nor Persian uses, those Persian lacks, and one Bulgarian lacks.
_URDU_LETTERS = re.compile(r"[\u0679\u0688\u0691\u06ba\u06be\u06c1\u06d2]")
_ARABIC_LETTERS = re.compile(r"[\u0629\u0649\u064a\u0643\u0623\u0625]")
_RUSSIAN_LETTERS = re.compile(r"[ыЫ]")
# Of the languages in Latin letters, Turkish has these, and Azerbaijani also the one after. A Turkish
# name in another language's text doesn't reach this share of its letters.
_TURKISH_LETTERS = re.compile(r"[ığ]")
_AZERBAIJANI_LETTER = "ə"
_TURKISH_SHARE = 0.02

# Vowel signs belong to Devanagari's words, though they aren't letters.
_WORD = re.compile(r"(?:[^\W\d_]|[\u0900-\u0963])+")
_SMALL_WORDS = {code: frozenset(words.split()) for code, words in {
    "ar": "في من على إلى أن ما لا هذا هذه لم هو هي عن مع كان التي الذي يا أنا أنت هل قد كل",
    "ur": "کے کی کا ہے ہیں میں اور سے کو نہیں کہ یہ وہ پر نے بھی تھا ایک ہو تو کیا",
    "hi": "के की का है हैं में और से को नहीं कि यह वह पर ने भी था एक हो तो क्या",
    "ru": "и в не на что я с он как это по но ты мы а к у из за то все так вы",
    "en": "the and is of to in it you that was for are with this have not what be we they he she",
    "es": "el los las que en y es por con para una del se lo como pero está más muy yo qué no me te si su al eso hay cuando",
    "fr": "le les des est et une que qui dans pour pas vous nous je il elle sur avec ce au du un l d qu n c s",
    "de": "der die das und ist nicht ich sie ein eine zu den mit wir es auf für was auch dem",
    "pt": "o os as que não é uma em para com do da um você mas se por no na isso está eu ele ela mais seu sua meu",
    "tr": "bir ve bu için ne çok da de ben sen var değil gibi ama o mi daha kadar olarak her",
    # Not offered by the app: these win the text instead of a relative that is.
    "it": "il che di la è non un per sono gli della con una mi ma questo più ho anche come",
    "nl": "de het een en van ik je dat niet is in op te zijn met voor wat maar we er",
    "ro": "și în nu este de la o cu un pe că din mai sunt pentru ce să am fost care",
    "id": "yang dan di ini itu tidak dengan untuk dari ada saya kamu akan ke pada dia bisa kita apa",
    "roman-ur": "hai ka ke ki ko se mein aur nahi kya main tum hain bhi yeh ho par woh kar tha",
}.items()}
_LATIN = ("en", "es", "fr", "de", "pt", "tr", "it", "nl", "ro", "id", "roman-ur")
_LATIN_OFFERED = frozenset(_LATIN[:6])
# The small words of a language are at least this share of its text, and this many times the next one's.
_MIN_SHARE = 0.12
_CLEAR_LEAD = 1.5
# Enough of them where they only confirm what the script says.
_SOME_SHARE = 0.05

# What files were written in before UTF-8, and the languages each was used for. Chinese and
# Korean ones are told apart by charset_normalizer.
_OLD_ENCODINGS = {
    "euc_jp": ("ja",), "shift_jis": ("ja",),  # first: other files rarely fit them, theirs fit the rest
    "cp1252": ("en", "es", "fr", "de", "pt"), "cp1254": ("tr",), "cp1256": ("ar", "ur"), "cp1251": ("ru",),
}
_ASIAN_ENCODINGS = ("cp949", "gb18030", "big5")
# Text read in the wrong encoding has capitals in the middle of its words.
_CAPITAL_INSIDE = re.compile(r"[a-zß-ÿа-я][A-ZÀ-ÞА-Я]")
_MAX_CAPITALS_INSIDE = 0.01
_MARKUP = re.compile(r"<[^<>]*>|\{[^{}]*\}")


def guess_language(text: str) -> str:
    """The language a text is in, or "" when it could be another one."""
    counts = {script: len(letters.findall(text)) for script, letters in _SCRIPTS.items()}
    total = sum(letter.isalpha() for letter in text)
    if total < _MIN_LETTERS:
        return ""
    if counts["kana"] + counts["han"] >= _MOSTLY * total:
        if not counts["kana"]:
            return "zh"
        return "ja" if counts["kana"] >= _KANA_SHARE * total else ""
    script = max(counts, key=lambda name: counts[name])
    if script == "devanagari":  # half of what it writes are vowel signs
        return _confirmed("hi", text)
    if counts[script] < _MOSTLY * total:
        return ""
    if script == "hangul":
        return "ko"
    if script == "cyrillic":
        return _confirmed("ru", text) if _RUSSIAN_LETTERS.search(text) else ""
    if script == "arabic":
        if _URDU_LETTERS.search(text):
            return _confirmed("ur", text)
        return _confirmed("ar", text) if _ARABIC_LETTERS.search(text) else ""
    if script == "latin":
        return _latin_language(text, total)
    return ""


def _latin_language(text: str, letters: int) -> str:
    """Which language's small words a text in Latin letters is full of."""
    if len(_TURKISH_LETTERS.findall(text)) >= _TURKISH_SHARE * letters:
        return "" if _AZERBAIJANI_LETTER in text else _confirmed("tr", text)
    shares = _shares(text, _LATIN)
    best, second = sorted(shares, key=lambda code: shares[code], reverse=True)[:2]
    sure = shares[best] >= _MIN_SHARE and shares[best] >= _CLEAR_LEAD * shares[second]
    return best if sure and best in _LATIN_OFFERED else ""


def _confirmed(code: str, text: str) -> str:
    """The language its script suggests, once the text has its small words too."""
    return code if _shares(text, [code])[code] >= _SOME_SHARE else ""


def _shares(text: str, codes: Iterable[str]) -> dict[str, float]:
    """How much of a text is made of each language's small words, from 0 to 1."""
    words = Counter(_WORD.findall(text.lower()))
    return {code: sum(words[word] for word in _SMALL_WORDS[code]) / max(1, words.total()) for code in codes}


def decode_text(raw: bytes) -> str:
    """The text of a file: UTF-8, UTF-16 with its mark, or an older encoding, told by which one makes
    words of a language it was used for. Raises ValueError when no encoding fits."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    for encoding, languages in _OLD_ENCODINGS.items():
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        words = _MARKUP.sub("", text)
        garbled = len(_CAPITAL_INSIDE.findall(words)) > _MAX_CAPITALS_INSIDE * len(words)
        if not garbled and guess_language(words) in languages:
            return text
    best = from_bytes(raw, cp_isolation=[*_OLD_ENCODINGS, *_ASIAN_ENCODINGS]).best()
    if best is None:
        raise ValueError("The text of this file can't be read. Save it as UTF-8 and add it again.")
    return str(best)
