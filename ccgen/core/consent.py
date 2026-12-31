# consent.py - the sentence in which a person lets their voice be used outside CC-Gen-Ultimate, and whether
# it was read
#
# A saved voice speaks inside the app once the user confirms that its owner agreed. To leave the app, in a
# file or through `ccgen speak`, the owner says so aloud: a sentence with a one-time code
# (config/consent_texts.py), heard by speech recognition and compared with the saved voice.

import secrets
import unicodedata
from dataclasses import dataclass

from ccgen.config.consent_texts import CODE_DIGITS, CODE_LENGTH, CONSENT_TEXTS, ROMAN_CONSENT_TEXTS, ConsentText
from ccgen.core.recording_checks import words_problem
from ccgen.engines.speech.line_check import character_error_rate, common_length, normalize

# A slow reader with a pause before every digit.
LONGEST_S = 25.0
WRONG_CODE = "The code wasn't heard. Read the four words at the end clearly."
OTHER_VOICE = "This doesn't sound like the saved voice. The same person has to read the sentence."
NEEDED = ("{name} can't be used outside CC-Gen-Ultimate yet. The person has to read a sentence of consent aloud first.")
# Speech recognition mishears a short word now and then, so one of the four may be wrong. An old recording gets
# this far by chance once in a hundred times, and it has to be the same person's.
_WORDS_HEARD = CODE_LENGTH - 1
# The code is looked for in the last words, or in the last letters of a language without spaces.
_LAST_WORDS, _LAST_LETTERS = 9, 12
# A word of the code that is spelled a little differently still counts: up to this part of its letters.
_MISSPELLED = 0.4
# Languages whose number words stand without spaces between them.
_JOINED = frozenset({"ja", "ko", "zh"})


@dataclass(frozen=True)
class ConsentQuestion:
    """The sentence to read: its language, its one-time code in digits, and its text."""

    language: str
    code: str
    text: str
    roman: str = ""


def new_question(language: str) -> ConsentQuestion:
    """A sentence with a new code, in English for a language that has none of its own."""
    language = language if language in CONSENT_TEXTS else "en"
    code = "".join(secrets.SystemRandom().sample(CODE_DIGITS, CODE_LENGTH))
    roman = ROMAN_CONSENT_TEXTS.get(language)
    return ConsentQuestion(language, code, _written(CONSENT_TEXTS[language], code), _written(roman, code) if roman else "")


def consent_problem(heard: str, question: ConsentQuestion, seconds: float) -> str:
    """What is wrong with the words heard in `seconds` of speech ("" when the sentence and its code were read)."""
    said, text = (_with_digits(words, question.language) for words in (heard, question.text))
    problem = words_problem(said, text, question.language, seconds)
    if problem:
        return problem
    if question.language in _JOINED:
        last = said[-_LAST_LETTERS:]
    else:
        last = "".join(_nearest(word, question.language) for word in said.split()[-_LAST_WORDS:])
    digits = "".join(char for char in last if char.isdigit())
    return "" if common_length(digits, question.code) >= _WORDS_HEARD else WRONG_CODE


def _written(text: ConsentText, code: str) -> str:
    return text.text.format(code=text.between.join(text.words[CODE_DIGITS.index(digit)] for digit in code))


def _code_words(language: str) -> dict[str, str]:
    """The words a code is spelled with, as line_check compares them, and the digit each stands for."""
    text = CONSENT_TEXTS[language]
    return {normalize(word, language): digit for word, digit in (*zip(text.words, CODE_DIGITS), *text.heard)}


def _nearest(word: str, language: str) -> str:
    """The digit of the code word that a heard word is nearly spelled like, or the word."""
    errors = {code: character_error_rate(word, code, language) for code in _code_words(language)}
    best = min(errors, key=lambda code: errors[code])
    return _code_words(language)[best] if errors[best] <= _MISSPELLED else word


def _with_digits(text: str, language: str) -> str:
    """A text as line_check compares it, with every word of the code as its digit, 2 to 9."""
    digits = _code_words(language)
    text = "".join(str(unicodedata.digit(char)) if char.isdecimal() else char for char in normalize(text, language))
    if language not in _JOINED:
        return " ".join(digits.get(word, word) for word in text.split())
    for word in sorted(digits, key=len, reverse=True):
        text = text.replace(word, digits[word])
    return text
