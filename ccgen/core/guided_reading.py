# guided_reading.py - the sentences a person has read aloud, one recording each, until they are a voice
#
# A reading is a folder: one WAV file for each sentence and reading.json, which says what is read in
# them. It lives only while a voice is made; the voice library keeps what comes out of it: a sample
# of the best sentences for today's cloning engines, and everything that was read.

import os
import shutil
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import soundfile as sf

from ccgen.core.audio import load_audio
from ccgen.core.recording_checks import speech_span
from ccgen.core.voice_library import MAX_SAMPLE_S, SAMPLE_RATE, Reading
from ccgen.engines.speech.line_check import character_error_rate
from ccgen.utils.files import read_json, replacing, write_json

READING_FILE = "reading.json"
# Quiet kept around a sentence, and between two of them.
_EDGE_S = 0.15
_PAUSE_S = 0.3
_PEAK = 0.7
_MOST_GAIN = 6.0
# The heard words are the written ones when no more than this many of their letters differ.
_SAME_WORDS = 0.35


@dataclass
class ReadSentence:
    """One sentence that was read, and how well its words were heard (0 is perfect)."""

    text: str
    file: str
    error: float = 0.0
    # The words, timed from the recording's start.
    words: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class GuidedReading:
    """What one person has read, in one language."""

    folder: str
    language: str
    sentences: list[ReadSentence] = field(default_factory=list)

    @property
    def path(self) -> str:
        """The file that stands for the reading in a job."""
        return os.path.join(self.folder, READING_FILE)

    @classmethod
    def load(cls, path: str) -> "GuidedReading":
        """Read a reading back from its reading.json."""
        data: dict[str, Any] = read_json(path)
        return cls(os.path.dirname(path), data["language"], [ReadSentence(**s) for s in data["sentences"]])

    def save(self) -> str:
        """Write reading.json and return its path."""
        write_json(self.path, {"language": self.language, "sentences": [asdict(s) for s in self.sentences]})
        return self.path

    def write_take(self, number: int, audio: np.ndarray, rate: int) -> str:
        """Keep the recording of one sentence in place of the one before it; returns its path."""
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, f"{number:02}.wav")
        with replacing(path) as pending:
            sf.write(pending, audio, rate, subtype="PCM_16")
        return path

    def discard(self) -> None:
        """Delete everything that was read."""
        shutil.rmtree(self.folder, ignore_errors=True)

    def reading(self) -> Reading:
        """Everything that was read, one sentence after the other."""
        audio, words = self._joined(self.sentences)
        ends = [word["end"] for word in words]
        starts = [word["start"] for word in words]
        sentences = []
        first = 0
        for sentence in self.sentences:
            last = first + len(sentence.words)
            sentences.append({"text": sentence.text, "start": starts[first], "end": ends[last - 1]})
            first = last
        return Reading(audio, sentences)

    def sample(self) -> tuple[np.ndarray, list[dict[str, Any]]]:
        """The sentences heard best, as many as a voice's sample holds, in the order they were read:
        their sound at SAMPLE_RATE and their words."""
        chosen: list[ReadSentence] = []
        left = MAX_SAMPLE_S
        for sentence in sorted(self.sentences, key=lambda s: s.error):
            seconds = sentence.words[-1]["end"] - sentence.words[0]["start"] + 2 * _EDGE_S + _PAUSE_S
            if not chosen or seconds <= left:
                chosen.append(sentence)
                left -= seconds
        return self._joined([s for s in self.sentences if s in chosen])

    def _joined(self, sentences: list[ReadSentence]) -> tuple[np.ndarray, list[dict[str, Any]]]:
        """Sentences one after the other without the quiet around them, each as loud as the others,
        and their words."""
        parts: list[np.ndarray] = []
        words: list[dict[str, Any]] = []
        at = 0
        for sentence in sentences:
            if parts:
                parts.append(np.zeros(int(_PAUSE_S * SAMPLE_RATE), dtype=np.float32))
                at += parts[-1].size
            audio = load_audio(os.path.join(self.folder, sentence.file), SAMPLE_RATE)
            start, end = speech_span(audio, SAMPLE_RATE)
            start = max(0, start - int(_EDGE_S * SAMPLE_RATE))
            sound = audio[start: end + int(_EDGE_S * SAMPLE_RATE)]
            parts.append(sound * (_PEAK / max(float(np.max(np.abs(sound))), _PEAK / _MOST_GAIN)))
            moved, length = (at - start) / SAMPLE_RATE, (at + sound.size) / SAMPLE_RATE
            words += [{"word": w["word"], "start": round(max(at / SAMPLE_RATE, w["start"] + moved), 3),
                       "end": round(min(length, w["end"] + moved), 3)} for w in sentence.words]
            at += sound.size
        return np.concatenate(parts), words


def timed_words(
    heard: list[dict[str, Any]], text: str, language: str, span: tuple[float, float],
) -> list[dict[str, Any]]:
    """The words of a sentence as they are written, with the times they were heard at.

    Speech recognition spells as it likes, and the engine that clones the voice does best with
    exactly what was said. The heard words take the text's spelling when there are as many of them;
    otherwise the sentence stays whole, spoken from `span`'s start to its end.
    """
    written = text.split()
    if len(written) > 1 and len(heard) == len(written):
        said = "".join(word["word"] for word in heard)
        if character_error_rate(said, text, language) <= _SAME_WORDS:
            return [{"word": f" {spelling}", "start": round(max(span[0], word["start"]), 3),
                     "end": round(min(span[1], word["end"]), 3)} for word, spelling in zip(heard, written)]
    return [{"word": f" {text}", "start": round(span[0], 3), "end": round(span[1], 3)}]
