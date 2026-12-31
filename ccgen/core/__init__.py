# core — shared data structures flowing through the pipeline

from typing import TypedDict, Union


class WordToken(TypedDict):
    """A single transcribed word with its start/end timestamps in seconds."""

    word: str
    start: float
    end: float


class Segment(TypedDict):
    """A transcription segment containing text, timing, and per-word tokens."""

    id: int
    start: float
    end: float
    text: str
    words: list[WordToken]
    language: str


class TranslatedSegment(TypedDict):
    """A translated segment that preserves original timing from transcription."""

    id: int
    start: float
    end: float
    original: str
    translated: str
    language: str


class TransliteratedSegment(TypedDict):
    """A phonetically converted segment preserving original timing."""

    id: int
    start: float
    end: float
    original: str
    transliterated: str
    source_scheme: str
    target_scheme: str


class SpokenSegment(TypedDict):
    """One spoken sentence of a text: where it plays in the whole, and the file it is kept in."""

    id: int
    start: float
    end: float
    text: str
    file: str
    unclear: bool


AnySegment = Union[Segment, TranslatedSegment, TransliteratedSegment, SpokenSegment]


__all__ = ["WordToken", "Segment", "TranslatedSegment", "TransliteratedSegment", "SpokenSegment", "AnySegment"]
