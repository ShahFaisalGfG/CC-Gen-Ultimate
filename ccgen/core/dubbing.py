# dubbing.py - speak a text on the timeline of its cues
#
# Cues are spoken a sentence at a time: a sentence split over several cues (as translations are)
# is said once, with natural intonation, in the time of all its cues. Each sentence starts at its
# first cue's start time, and its slot runs until the next sentence starts, so speech may spill
# into a following silence. Speech that doesn't fit is spoken faster, up to a limit; speech still
# too long may run up to a second into the next sentence's time, which then starts later, rather
# than lose its last words. Only beyond that, or past the end of the media, is it faded out and
# reported, so one wordy line never fails a whole film. The track is written to disk as it grows,
# so a long film never has to fit in memory. With a TakeStore, every line is also kept on its own,
# and a line that was spoken before and still fits is taken from there.
#
# Where a voice speaks several lines at once faster than one after another, the next lines are spoken
# ahead in the time their cues give them. One that turns out to have less time is spoken again, so
# every line is fitted as if the lines were spoken in turn.
#
# speak_text() speaks a plain text instead, which has no timeline: one sentence after another, at its
# own pace, with the same check and the same saved takes.

import logging
import wave
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from types import TracebackType
from typing import Callable, Optional, Sequence

import numpy as np

from ccgen.config.defaults import DubbingDefaults
from ccgen.core import Segment
from ccgen.core.cues import join_unit_text, sentence_units
from ccgen.core.takes import Take, TakeStore
from ccgen.engines.speech.base import SpeechEngine
from ccgen.engines.speech.line_check import FAILED_CER, LineChecker
from ccgen.utils.callbacks import JobCancelled

_log = logging.getLogger(__name__)

TRACK_RATE = DubbingDefaults.TRACK_RATE
# The last cue may run this far past its own end, since no next cue bounds it.
_LAST_CUE_TAIL_S = 1.0
_FADE_S = 0.03
_LOUDEST = 0.99
# A line the line check rejects is spoken again up to this many times; the best take is kept.
_RETAKES = 2
# A line that doesn't fit at the fastest allowed speed may run this far into the next line's time.
_MAX_DELAY_S = 1.0
# A line spoken faster is right when it takes no more than this times its slot. A voice's speed goes in
# steps, so another try misses too: 80 Kokoro lines ran over by 75 ms on average when each was spoken
# at normal speed first, and by 55 ms with a planned speed and this limit, in a fifth less time.
_CLOSE = 1.08
# How much longer speaking a line takes than reading one that is already spoken, for the progress.
_SPOKEN_WORK = 50
# A plain text has a pause of this length after a sentence, and of this one after a paragraph.
_SENTENCE_PAUSE_S = 0.35
_PARAGRAPH_PAUSE_S = 0.8
# Silence a voice adds around a sentence is cut down to this, so the pauses are the ones above.
_EDGE_S = 0.03
# Quieter than this share of the loudest sample is silence.
_SILENCE = 0.004
# The time a sentence of a plain text may take: more than any needs, so none is sped up or cut.
_NO_HURRY = 3600 * TRACK_RATE

Progress = Optional[Callable[[int, int], None]]
CancelCheck = Callable[[], bool]
# Told how many of how many lines a run speaks, and which part of the whole work that is.
Planned = Optional[Callable[[int, int, float], None]]
# Changes a speaker's finished line on its way to the track, without changing its length.
Finish = Optional[Callable[[np.ndarray, int], np.ndarray]]


@dataclass(frozen=True)
class SpokenLine:
    """One spoken sentence: its cues, where it plays in the track, and the name of its saved take."""

    cues: tuple[int, ...]
    start: float
    seconds: float
    key: str = ""


@dataclass
class TrackReport:
    """What happened while fitting speech into the cue timeline."""

    spoken: int = 0
    # Spoken lines that were already there from an earlier run.
    reused: int = 0
    lines: list[SpokenLine] = field(default_factory=list)
    sped_up: int = 0
    trimmed: list[int] = field(default_factory=list)
    # Lines where the voice kept talking past the text and the extra speech was cut.
    ran_on: list[int] = field(default_factory=list)
    # Lines the line check had to speak again, and those still unclear after every retake.
    retaken: list[int] = field(default_factory=list)
    unclear: list[int] = field(default_factory=list)

    def warnings(self) -> list[str]:
        """User-facing notes about lines that could not be spoken in full or as written."""
        notes = []
        if self.unclear:
            notes.append(
                f"{len(self.unclear)} line(s) may be hard to understand even after being spoken again "
                f"(subtitle {_numbers(self.unclear)}). Listen to them, and reword or dub again if needed."
            )
        if self.ran_on:
            notes.append(
                f"{len(self.ran_on)} line(s) kept talking past their text, so the extra speech was cut "
                f"(subtitle {_numbers(self.ran_on)}). Listen to them, and dub again if one sounds wrong."
            )
        if self.trimmed:
            notes.append(
                f"{len(self.trimmed)} line(s) were too long for their time and were cut short "
                f"(subtitle {_numbers(self.trimmed)}). Shorten them or raise the maximum speed-up."
            )
        return notes


def _numbers(lines: list[int]) -> str:
    """The first ten subtitle numbers, for a note."""
    return ", ".join(str(n) for n in lines[:10]) + (" ..." if len(lines) > 10 else "")


def synthesize_track(
    cues: list[Segment],
    speakers: list[int],
    engine: SpeechEngine,
    max_speedup: float,
    output_path: str,
    progress: Progress = None,
    cancelled: Optional[CancelCheck] = None,
    checker: Optional[LineChecker] = None,
    language: str = "",
    end: Optional[float] = None,
    takes: Optional[TakeStore] = None,
    tries: Optional[list[int]] = None,
    planned: Planned = None,
    finish: Finish = None,
) -> TrackReport:
    """Speak every sentence at its first cue's time and write the mono 16-bit track to `output_path`.

    With a `checker`, every line is heard back and spoken again when it comes out garbled.
    `language` decides how a sentence's cues are joined (no spaces for Chinese and Japanese).
    No speech runs past `end`, the media's length in seconds, where the dub track is cut.
    Notes name each sentence by its first subtitle's number.
    Lines already in `takes` aren't spoken again; `tries` counts, per cue, how often the user asked
    for another try, which makes a line new. `planned` is told how many of how many lines this run speaks,
    and which part of the whole work that is. `finish` changes each line on the track, not in `takes`.
    """
    report = TrackReport()
    units = spoken_units(cues, speakers, language)
    end_frame = round(end * TRACK_RATE) if end is not None else None
    slot_ends = _slot_ends(cues, units, end)
    keys = [
        "" if takes is None else takes.key(
            engine.fingerprint(speakers[members[0]]), text, language, max_speedup, [tries[i] if tries else 0 for i in members],
        )
        for members, text in units
    ]

    def number_of(members: list[int]) -> int:
        """A sentence's subtitle number as the user sees it; empty subtitles count too."""
        return cues[members[0]]["id"] + 1

    def line_from(number: int, start: int) -> _Line:
        """A sentence that starts at `start`, with the time it has from there."""
        members, text = units[number]
        slot = max(round(slot_ends[number] * TRACK_RATE) - start, 1)
        room = slot + round(_MAX_DELAY_S * TRACK_RATE)
        if end_frame is not None:
            room = min(room, end_frame - start)
            slot = min(slot, room)
        return _Line(text, speakers[members[0]], slot, room)

    def expected(number: int) -> Optional[_Line]:
        """A sentence in the time its cues give it, or None when it doesn't have to be spoken."""
        start = round(cues[units[number][0][0]]["start"] * TRACK_RATE)
        if (end_frame is not None and start >= end_frame) or (takes is not None and takes.holds(keys[number])):
            return None
        return line_from(number, start)

    work = _plan(keys, takes, planned)
    with _open_track(output_path) as track, _Ahead(engine, len(units), expected, max_speedup, checker) as ahead:
        written = done = 0
        for number, (members, _) in enumerate(units):
            if cancelled is not None and cancelled():
                raise JobCancelled()
            start = max(round(cues[members[0]]["start"] * TRACK_RATE), written)
            if end_frame is not None and start >= end_frame:
                report.trimmed.append(number_of(members))  # it would start after the media ends
            else:
                line = line_from(number, start)
                clip = _line_audio(ahead, number, line, report, number_of(members), takes, keys[number])
                report.lines.append(SpokenLine(tuple(members), start / TRACK_RATE, clip.size / TRACK_RATE, keys[number]))
                _write_silence(track, start - written)
                track.writeframes(_to_pcm(_finished(clip, line.speaker, finish)))
                written = start + clip.size
                report.spoken += 1
            done += work[number]
            if progress:
                progress(done, sum(work))
    return report


@dataclass(frozen=True)
class SpokenSentence:
    """One sentence of a plain text: where it plays, its saved take ("" when none is kept), and
    whether it is still unclear after every try."""

    text: str
    start: float
    seconds: float
    file: str = ""
    unclear: bool = False


def speak_text(
    paragraphs: list[list[str]],
    engine: SpeechEngine,
    language: str,
    output_path: str,
    progress: Progress = None,
    cancelled: Optional[CancelCheck] = None,
    checker: Optional[LineChecker] = None,
    takes: Optional[TakeStore] = None,
    tries: Sequence[int] = (),
    planned: Planned = None,
    spoken: Optional[Callable[[int, SpokenSentence], None]] = None,
    finish: Finish = None,
) -> list[SpokenSentence]:
    """Speak the sentences of a plain text one after another, each at its own pace, and write the
    mono 16-bit track to `output_path`.

    `takes`, `checker`, `planned`, and `finish` work as in synthesize_track(); `tries` counts by the sentence's
    number how often the user asked for another one. `spoken` gets every sentence once it is there.
    """
    texts = [text for paragraph in paragraphs for text in paragraph]
    last = {sum(map(len, paragraphs[:n + 1])) - 1 for n in range(len(paragraphs))}
    again = [*tries, *[0] * len(texts)]
    keys = ["" if takes is None else takes.key("text", engine.fingerprint(), text, language, again[number])
            for number, text in enumerate(texts)]
    work = _plan(keys, takes, planned)
    result: list[SpokenSentence] = []

    def expected(number: int) -> Optional[_Line]:
        """A sentence that has to be spoken."""
        return None if takes is not None and takes.holds(keys[number]) else _unhurried(texts[number])

    with _open_track(output_path) as track, _Ahead(engine, len(texts), expected, 1.0, checker) as ahead:
        written = 0
        for number, text in enumerate(texts):
            if cancelled is not None and cancelled():
                raise JobCancelled()
            take = takes.get(keys[number], _NO_HURRY, _NO_HURRY) if takes is not None else None
            if take is None:
                take = ahead.speak(number, _unhurried(text))
                take.clip = _without_edges(take.clip)
                if takes is not None:
                    takes.put(keys[number], _NO_HURRY, _NO_HURRY, take)
            track.writeframes(_to_pcm(_finished(take.clip, 0, finish)))
            sentence = SpokenSentence(
                text, written / TRACK_RATE, take.clip.size / TRACK_RATE,
                takes.audio_path(keys[number]) if takes is not None else "", take.error >= FAILED_CER or take.ran_on,
            )
            written += take.clip.size
            if number < len(texts) - 1:
                pause = round((_PARAGRAPH_PAUSE_S if number in last else _SENTENCE_PAUSE_S) * TRACK_RATE)
                _write_silence(track, pause)
                written += pause
            result.append(sentence)
            if spoken:
                spoken(number, sentence)
            if progress:
                progress(sum(work[: number + 1]), sum(work))
    return result


def _plan(keys: list[str], takes: Optional[TakeStore], planned: Planned) -> list[int]:
    """How much work each line is: much when it is spoken, little when its take is there."""
    work = [_SPOKEN_WORK if takes is None or not takes.holds(key) else 1 for key in keys]
    if planned and work:
        planned(work.count(_SPOKEN_WORK), len(work), sum(work) / (_SPOKEN_WORK * len(work)))
    return work


def _open_track(path: str) -> wave.Wave_write:
    """A new mono 16-bit track at TRACK_RATE."""
    track = wave.open(path, "wb")
    track.setnchannels(1)
    track.setsampwidth(2)
    track.setframerate(TRACK_RATE)
    return track


def _without_edges(clip: np.ndarray) -> np.ndarray:
    """A clip without the silence before and after its speech."""
    loud = np.abs(clip)
    heard = np.flatnonzero(loud > _SILENCE * float(loud.max(initial=0.0)))
    if not heard.size:
        return clip
    edge = round(_EDGE_S * TRACK_RATE)
    return clip[max(0, int(heard[0]) - edge): int(heard[-1]) + edge]


def _slot_ends(cues: list[Segment], units: list[tuple[list[int], str]], end: Optional[float]) -> list[float]:
    """When each sentence's time ends: where the next one starts, or after the last cue."""
    ends = [cues[members[0]]["start"] for members, _ in units[1:]]
    if units:
        last = cues[units[-1][0][-1]]["end"] + _LAST_CUE_TAIL_S
        ends.append(min(last, end) if end is not None else last)
    return ends


def spoken_units(cues: list[Segment], speakers: list[int], language: str) -> list[tuple[list[int], str]]:
    """The lines to speak: each sentence's cues (only one speaker's) and their joined text."""
    units: list[tuple[list[int], str]] = []
    for sentence in sentence_units(cues):
        group: list[int] = []
        for index in sentence:
            if not cues[index]["text"].strip():
                continue
            if group and speakers[index] != speakers[group[-1]]:
                units.append((group, join_unit_text([cues[i] for i in group], language)))
                group = []
            group.append(index)
        if group:
            units.append((group, join_unit_text([cues[i] for i in group], language)))
    return units


@dataclass
class _Line:
    """One sentence to speak: its text and speaker, the samples until the next sentence starts
    (`slot`), and the most it may take, running into the next sentence's time (`room`)."""

    text: str
    speaker: int
    slot: int
    room: int

    def fits(self, size: int, sped_up: bool) -> bool:
        """True when speech of `size` samples doesn't have to be spoken faster."""
        return size <= (min(self.slot * _CLOSE, self.room) if sped_up else self.slot)


def _unhurried(text: str) -> _Line:
    """A sentence of a plain text, which may take the time it needs."""
    return _Line(text, 0, _NO_HURRY, _NO_HURRY)


class _Ahead:
    """Speaks the lines of a text, the next ones ahead of their turn where the voice gains from it."""

    def __init__(
        self, engine: SpeechEngine, count: int, expected: Callable[[int], Optional[_Line]], max_speedup: float,
        checker: Optional[LineChecker],
    ) -> None:
        self._engine, self._max_speedup, self._checker = engine, max_speedup, checker
        self._expected = expected
        self._numbers = deque(range(count))
        self._waiting: dict[int, tuple[_Line, Future[Take]]] = {}
        self._pool: Optional[ThreadPoolExecutor] = None

    def __enter__(self) -> "_Ahead":
        return self

    def __exit__(
        self, kind: Optional[type[BaseException]], error: Optional[BaseException], trace: Optional[TracebackType],
    ) -> None:
        if self._pool is not None:
            self._pool.shutdown(cancel_futures=True)

    def speak(self, number: int, line: _Line) -> Take:
        """Line `number` in the time it has."""
        while self._numbers and self._numbers[0] < number:
            self._numbers.popleft()
        self._begin_more()
        planned, spoken = self._waiting.pop(number, (line, None))
        if spoken is not None:
            take = spoken.result()
            self._begin_more()
            same_time = (planned.slot, planned.room) == (line.slot, line.room)
            if same_time or (not take.trimmed and line.fits(take.clip.size, take.sped_up)):
                return take
        return self._speak(line)

    def _begin_more(self) -> None:
        """Hand out lines until each worker has one to speak and the next one waiting."""
        while self._numbers:
            line = self._expected(self._numbers[0])
            if line is not None:
                at_once = 1 if self._checks(line) else self._engine.lines_at_once(line.speaker)
                if at_once < 2 or len(self._waiting) >= 2 * at_once:
                    return
                if self._pool is None:
                    self._pool = ThreadPoolExecutor(at_once, thread_name_prefix="speak")
                self._waiting[self._numbers[0]] = (line, self._pool.submit(self._speak, line))
            self._numbers.popleft()

    def _checks(self, line: _Line) -> bool:
        return self._checker is not None and self._engine.needs_check(line.speaker)

    def _speak(self, line: _Line) -> Take:
        return _speak_checked(self._engine, line, self._max_speedup, self._checker if self._checks(line) else None)


def _line_audio(
    ahead: _Ahead, position: int, line: _Line, report: TrackReport, number: int, takes: Optional[TakeStore], key: str,
) -> np.ndarray:
    """A line's speech, from an earlier run when it still fits, noting in the report how it went."""
    take = takes.get(key, line.slot, line.room) if takes is not None else None
    if take is not None:
        report.reused += 1
    else:
        take = ahead.speak(position, line)
        if takes is not None:
            takes.put(key, line.slot, line.room, take)
    report.sped_up += int(take.sped_up)
    for happened, numbers in (
        (take.retaken, report.retaken), (take.error >= FAILED_CER, report.unclear), (take.trimmed, report.trimmed),
        (take.ran_on, report.ran_on),
    ):
        if happened:
            numbers.append(number)
    return take.clip


def _speak_checked(
    engine: SpeechEngine, line: _Line, max_speedup: float, checker: Optional[LineChecker],
) -> Take:
    """Speak a line to fit its slot; with a checker, retake a garbled line and keep the best take."""
    best: Optional[Take] = None
    for attempt in range(1 + (_RETAKES if checker is not None else 0)):
        take = _speak_to_fit(engine, line, max_speedup)
        if checker is not None:
            take.error = checker.score(take.clip, TRACK_RATE, line.text)
        if best is None or take.error < best.error:
            best = take
        best.retaken = attempt > 0
        if take.error < FAILED_CER:
            break
    assert best is not None
    return best


def _speak_to_fit(engine: SpeechEngine, line: _Line, max_speedup: float) -> Take:
    """Synthesize a line at TRACK_RATE to fit its slot, speeding up, or trimming beyond its room."""
    text, speaker, slot = line.text, line.speaker, line.slot
    speed = 1.0
    planned = engine.natural_seconds(text, speaker)
    if planned is not None and max_speedup > 1.0:
        speed = min(max(planned * TRACK_RATE / slot, 1.0), max_speedup)
    clip = _resample(*engine.synthesize(text, speed, speaker))
    ran_on = engine.last_line_capped
    if max_speedup > speed and not line.fits(clip.size, speed > 1.0):
        speed = min(speed * clip.size / slot, max_speedup)
        clip = _resample(*engine.retime(text, speed, speaker))
    trimmed = clip.size > line.room
    if trimmed:
        clip = _fade_out(clip[:line.room])
    return Take(_not_too_loud(clip), speed > 1.0, trimmed, ran_on)


def _finished(clip: np.ndarray, speaker: int, finish: Finish) -> np.ndarray:
    """A line as it goes on the track."""
    return clip if finish is None else _not_too_loud(finish(clip, speaker))


def _not_too_loud(clip: np.ndarray) -> np.ndarray:
    """A clip that stays below the level where it would distort."""
    peak = float(np.max(np.abs(clip))) if clip.size else 0.0
    return clip * (_LOUDEST / peak) if peak > _LOUDEST else clip


def _resample(samples: np.ndarray, rate: int) -> np.ndarray:
    """Linear-resample mono float samples to TRACK_RATE."""
    samples = np.asarray(samples, dtype=np.float32).ravel()
    if rate == TRACK_RATE or samples.size == 0:
        return samples
    length = max(1, round(samples.size * TRACK_RATE / rate))
    positions = np.linspace(0, samples.size - 1, length)
    return np.interp(positions, np.arange(samples.size), samples).astype(np.float32)


def _fade_out(clip: np.ndarray) -> np.ndarray:
    """Fade the last few milliseconds so a trimmed line doesn't end in a click."""
    fade = min(clip.size, int(_FADE_S * TRACK_RATE))
    if fade:
        clip = clip.copy()
        clip[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return clip


def _to_pcm(clip: np.ndarray) -> bytes:
    """Convert float samples to 16-bit PCM."""
    return (clip * 32767).astype("<i2").tobytes()


def _write_silence(track: wave.Wave_write, frames: int) -> None:
    """Write a gap without allocating it all at once."""
    chunk = bytes(2 * TRACK_RATE)
    remaining = frames * 2
    while remaining > 0:
        size = min(len(chunk), remaining)
        track.writeframesraw(chunk[:size])
        remaining -= size
