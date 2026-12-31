# dubber.py - speak a text with one voice per speaker and put it into the media
#
# Shared by the dub task, the workflow's dub step, and projects. Its steps are separate so a
# project can keep the result of each one: find the speakers, cast a voice for each, speak every
# line, separate the background, then mix and write the file.
#
# A voice is named by a choice: "auto" (the engine's own way: clone the speaker, or its best stock
# voice), "original" (clone the speaker), "stock" (the best stock voices), "library:<id>" (a saved
# voice), or a stock voice's key such as "kokoro:af_heart".

import logging
import os
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Collection, Iterable, Iterator, Optional, Sequence

import av
import numpy as np

from ccgen.config.defaults import DubbingDefaults
from ccgen.config.profiles import voice_engine
from ccgen.config.voices import (
    CLONING_ENGINES,
    ENGINE_KOKORO,
    ENGINE_LABELS,
    ENGINE_OMNIVOICE,
    ENGINE_ZONOS,
    VoiceOption,
    distinct_voices,
    foreign_voice_note,
    resolve_voice,
    voice_by_key,
)
from ccgen.core import Segment, SpokenSegment
from ccgen.core.audio import has_sound, load_audio
from ccgen.core.dubbing import TRACK_RATE, Finish, SpokenSentence, TrackReport, speak_text, synthesize_track
from ccgen.core.mixdown import background_gain, file_voice_level, matching_gain, mix, voice_level
from ccgen.core.muxing import FALLBACK_VIDEO_EXT, NewAudio, has_video, media_seconds, output_ext, write_media
from ccgen.core.speakers import assign_speakers, reference_clips, voice_pitch
from ccgen.core.takes import TakeStore
from ccgen.core.tasks.base import STAGE_SECONDS, RunContext, Track
from ccgen.core.tasks.configs import EXISTING_KEEP_BOTH, EXISTING_REPLACE
from ccgen.core.tasks.outputs import output_path, place
from ccgen.core.voice_library import LIBRARY_PREFIX, VoiceLibrary
from ccgen.engines import separation
from ccgen.engines.speech import CloningEngine, SpeechEngine, create_engine
from ccgen.engines.speech.base import REFERENCE_RATE, ReferenceClip
from ccgen.engines.speech.cast import Cast, Role
from ccgen.engines.speech.line_check import CHECK_TRANSCRIBER, LineChecker, load_transcriber
from ccgen.utils.files import WORK_PREFIX, digest, replacing
from ccgen.utils.leftovers import noted

_log = logging.getLogger(__name__)

# A separate reference recording is trimmed to this length; engines only condition on the start.
_REFERENCE_MAX_S = 30
# What STAGE_SECONDS says about "speak", for cloned voices.
_CLONING_SECONDS = 250
_LIGHT_CLONING_SECONDS = 90


def dub_stages(background: str, has_media: bool) -> list[str]:
    """The stages of a dub, in the order dub() goes through them."""
    separates = has_media and background_gain(background) > 0
    return ["load", "speakers", "speak", *(["separate"] if separates else []), "write"]


def dub_stage_seconds(stage: str, voices: Iterable[str], mode: str, profile: str) -> float:
    """About how long a dub's stage takes; cloned voices take several times as long to speak."""
    if stage == "speak":
        cloners = {voice_engine(voice, mode, profile) for voice in voices} & CLONING_ENGINES
        if cloners:
            return _LIGHT_CLONING_SECONDS if cloners == {ENGINE_ZONOS} else _CLONING_SECONDS
    return STAGE_SECONDS[stage]


@dataclass
class DubSettings:
    """How to speak a text and what to do with the result."""

    mode: str
    # The engine's faster mode (OmniVoice with fewer denoising steps), from the profile.
    fast: bool
    voice: str
    speakers: str
    max_speakers: int
    max_speedup: float
    output: str
    default_track: bool
    device: str
    # Automatic chose the engine, so falling back to another stock voice for a language is expected.
    automatic: bool = False
    background: str = DubbingDefaults.DEFAULT_BACKGROUND
    # Cloned speech gets an inaudible mark that says a computer made it.
    watermark: bool = DubbingDefaults.WATERMARK
    # Voice choices for single speakers, by speaker number; the others use `voice`.
    speaker_voices: dict[int, str] = field(default_factory=dict)


@dataclass
class Source:
    """What is being dubbed: the media (None for a subtitle alone), its original text when known,
    and a separate recording to clone instead of the media's own speakers."""

    media_path: Optional[str] = None
    original: Optional[Track] = None
    reference_audio: Optional[str] = None

    def voice_audio(self) -> np.ndarray:
        """The media's sound at the rate cloning engines take, decoded once."""
        if self._audio is None:
            if self.media_path is None:
                raise RuntimeError("Voice cloning needs the original recording.")
            self._audio = load_audio(self.media_path, REFERENCE_RATE)
        return self._audio

    @property
    def has_sound(self) -> bool:
        """True when the media can be listened to; some videos have no audio track."""
        if self._has_sound is None:
            self._has_sound = self.media_path is not None and has_sound(self.media_path)
        return self._has_sound

    @property
    def can_clone(self) -> bool:
        """True when there is a recording of the voices to copy."""
        return bool(self.reference_audio) or self.has_sound

    def speaks(self, language: str) -> bool:
        """True when the media is known to be spoken in `language`."""
        return self.original is not None and self.original.language == language

    _audio: Optional[np.ndarray] = field(default=None, init=False, repr=False)
    _has_sound: Optional[bool] = field(default=None, init=False, repr=False)


class Dubber:
    """Loads the voices and turns a text into dubbed media."""

    def __init__(
        self, settings: DubSettings, language: str, source: Source, ctx: RunContext,
        library: Optional[VoiceLibrary] = None,
    ) -> None:
        self.settings = settings
        self.language = language
        self._library = library or VoiceLibrary()
        self._engines: dict[str, SpeechEngine] = {}
        self.voice, warning = self._resolve(settings.voice, source)
        if warning and not settings.automatic:
            ctx.warn(warning)

    def load(self, ctx: RunContext) -> None:
        """Download (first use) and load the main voice's model."""
        ctx.begin("load", f"Loading {ENGINE_LABELS[self.voice.engine]}...")
        self._engine(self.voice, ctx)

    def dub(self, track: Track, source: Source, final: str, ctx: RunContext, existing: str) -> str:
        """Speak `track` and write the dubbed media (or a sound file) to `final`; return the path."""
        directory = os.path.dirname(os.path.abspath(final))
        os.makedirs(directory, exist_ok=True)
        ctx.begin("speakers", "Listening to the original voices...")
        speakers = self.find_speakers(track.cues, source, ctx) or [0] * len(track.cues)
        cast = self.cast(track.cues, speakers, source, ctx)
        with work_folder(directory) as folder:
            speech = os.path.join(folder, "speech.wav")
            ctx.begin("speak", f"Speaking {len(track.cues)} lines on {cast.device_label}...")
            report = self.speak(track, speakers, cast, source, speech, ctx)
            for warning in report.warnings():
                ctx.warn(warning)
            background = None
            if self.keeps_background(source):
                ctx.begin("separate", "Separating the voices from the music...")
                background = os.path.join(folder, "background.flac")
                self.separate(track.cues, source, background, ctx)
            ctx.begin("write", "Writing the dubbed file...")
            return self.finish(speech, background, track.cues, source, final, folder, ctx, existing)

    # ── Steps ────────────────────────────────────────────────────────────────

    def find_speakers(self, cues: list[Segment], source: Source, ctx: RunContext) -> Optional[list[int]]:
        """Which speaker says each cue, numbered from 0 in order of appearance. None when that
        can't be told for now, which the user is told about."""
        single = [0] * len(cues)
        if not source.has_sound or source.reference_audio:
            return single
        if self.settings.speakers == DubbingDefaults.SPEAKERS_SINGLE or self.settings.max_speakers < 2:
            return single
        engine = self._engine(self.voice, ctx)
        if isinstance(engine, CloningEngine):
            embed, same_voice = engine.embed, engine.same_voice
        else:
            from ccgen.engines.speech.speaker_vectors import SAME_VOICE, speaker_vector

            same_voice = SAME_VOICE

            def embed(audio: np.ndarray) -> np.ndarray:
                return speaker_vector(audio, REFERENCE_RATE)
        try:
            return assign_speakers(
                cues, source.voice_audio(), REFERENCE_RATE, embed, self.settings.max_speakers, same_voice, ctx.progress,
            )
        except OSError as error:
            if isinstance(engine, CloningEngine):
                raise
            # Stock voices don't need to know who speaks; without the model that tells, one voice does.
            _log.warning("The speakers couldn't be told apart: %r", error)
            ctx.warn("The model that tells speakers apart couldn't be downloaded, so one voice speaks every line.")
            return None

    def cast(self, cues: list[Segment], speakers: list[int], source: Source, ctx: RunContext) -> Cast:
        """Give every speaker a loaded voice."""
        numbers = sorted(set(speakers)) or [0]
        choices = {n: self.settings.speaker_voices.get(n, "") or self.settings.voice for n in numbers}
        voices: dict[int, VoiceOption] = {}
        for number, choice in choices.items():
            voices[number], warning = self._resolve(choice, source)
            if warning and not self.settings.automatic and warning not in ctx.warnings:
                ctx.warn(warning)
        self._spread_stock_voices(voices, choices, cues, speakers, source)
        clones: dict[str, dict[int, list[ReferenceClip]]] = {}
        own = self._own_references(cues, speakers, source, voices, choices)
        roles: dict[int, Role] = {}
        for number, voice in voices.items():
            engine = self._engine(voice, ctx)
            if not isinstance(engine, CloningEngine):
                roles[number] = Role(engine, 0, digest(voice.key))
                continue
            choice = choices[number]
            if choice.startswith(LIBRARY_PREFIX):
                saved = self._library.get(choice)
                clips = [self._library.reference(saved, REFERENCE_RATE)]
                made_from = self._library.fingerprint(saved)
                self._library.note_engine(saved.key, voice.engine)
            else:
                clips = own[number]
                made_from = digest(*(clip.fingerprint() for clip in clips))
            clones.setdefault(voice.engine, {})[number] = clips
            roles[number] = Role(engine, number, digest(voice.key, voice.language, self.settings.fast, made_from))
        for name, references in clones.items():
            count = len(references)
            ctx.status(f"Cloning {count} voice{'s' if count != 1 else ''}...")
            self._engines[name].set_speakers(references)  # type: ignore[attr-defined]
        return Cast(roles)

    def speak(
        self, track: Track, speakers: list[int], cast: Cast, source: Source, wav_path: str, ctx: RunContext,
        takes: Optional[TakeStore] = None, tries: Optional[list[int]] = None,
    ) -> TrackReport:
        """Speak every line into `wav_path`, reusing the lines already in `takes`.

        `tries` counts how often the user asked for each cue to be spoken again.
        """
        return synthesize_track(
            track.cues, speakers, cast, self.settings.max_speedup, wav_path,
            progress=ctx.progress, cancelled=ctx.is_cancelled, checker=self._checker(cast), language=self.language,
            planned=_planned(ctx, "lines"), end=media_seconds(source.media_path) if source.media_path else None,
            takes=takes, tries=tries, finish=self._mark(cast),
        )

    def say(
        self, paragraphs: list[list[str]], wav_path: str, ctx: RunContext, takes: Optional[TakeStore] = None,
        tries: Sequence[int] = (),
    ) -> list[SpokenSentence]:
        """Speak a plain text at its own pace into `wav_path` with the one voice of the settings."""
        cast = self.cast([], [], Source(), ctx)

        def spoken(number: int, sentence: SpokenSentence) -> None:
            ctx.segment(SpokenSegment(
                id=number, start=sentence.start, end=sentence.start + sentence.seconds, text=sentence.text,
                file=sentence.file, unclear=sentence.unclear,
            ))

        ctx.status(f"Speaking on {cast.device_label}...")
        return speak_text(
            paragraphs, cast, self.language, wav_path, ctx.progress, ctx.is_cancelled, self._checker(cast), takes, tries,
            _planned(ctx, "sentences"), spoken, self._mark(cast),
        )

    def _mark(self, cast: Cast) -> Finish:
        """What puts the watermark into a cloned line on its way to the track. The saved lines don't have
        it, so turning it on or off never makes a line new."""
        if not self.settings.watermark or not any(cast.clones(n) for n in cast.roles):
            return None
        from ccgen.engines.speech.watermark import mark

        return lambda clip, speaker: mark(clip, TRACK_RATE) if cast.clones(speaker) else clip

    def _checker(self, cast: Cast) -> Optional[LineChecker]:
        """Cloned voices are sampled, so their lines are heard back and retaken when garbled."""
        if any(cast.needs_check(n) for n in cast.roles):
            return LineChecker(lambda: load_transcriber(CHECK_TRANSCRIBER), self.language)
        return None

    def keeps_background(self, source: Source) -> bool:
        """True when the media's music and effects belong in the result."""
        return source.has_sound and background_gain(self.settings.background) > 0

    def separate(self, cues: list[Segment], source: Source, path: str, ctx: RunContext) -> None:
        """Write the media's sound without its voices to `path`; `cues` say when somebody speaks."""
        assert source.media_path is not None
        engine = separation.create_separator(self.settings.device)
        engine.load(ctx.status, ctx.progress)
        ctx.status("Separating the voices from the music...")
        spoken = source.original.cues if source.original else cues
        engine.write_background(
            source.media_path, path, ctx.progress, ctx.is_cancelled, [(cue["start"], cue["end"]) for cue in spoken],
        )

    def finish(
        self, speech: str, background: Optional[str], cues: list[Segment], source: Source, final: str, folder: str,
        ctx: RunContext, existing: str, own: Collection[str] = (),
    ) -> str:
        """Mix the speech over the background and write the finished file; return its path, which has
        another extension when the source's own format couldn't hold the result. `existing` and `own`
        say what may be replaced there (see place())."""
        sound = speech
        if background is not None:
            gain = 1.0
            if source.media_path is not None:
                timing = source.original.cues if source.original else cues
                gain = matching_gain(file_voice_level(speech), voice_level(source.voice_audio(), REFERENCE_RATE, timing))
            sound = os.path.join(folder, "mix.wav")
            mix(speech, background, sound, gain, background_gain(self.settings.background), cancelled=ctx.is_cancelled)
        if source.media_path is None or os.path.splitext(final)[1].lower() == ".wav":
            with replacing(final) as pending:
                shutil.copyfile(sound, pending)
            return final
        audio = NewAudio(
            sound, f"{ENGINE_LABELS[self.voice.engine]} ({self.language})", self.language,
            replace=self.settings.output == DubbingDefaults.OUTPUT_REPLACE, make_default=self.settings.default_track,
        )
        try:
            notes = write_media(source.media_path, audio, final, ctx.is_cancelled, ctx.progress)
        except av.FFmpegError as error:
            base, ext = os.path.splitext(final)
            if ext.lower() == FALLBACK_VIDEO_EXT or not has_video(source.media_path):
                raise
            _log.warning("The dub couldn't be written as %s: %r", ext, error)
            # The lines are spoken by now, so a file already there never means nothing is saved.
            keep = EXISTING_REPLACE if existing == EXISTING_REPLACE else EXISTING_KEEP_BOTH
            final = place(base + FALLBACK_VIDEO_EXT, keep, own) or final
            notes = write_media(source.media_path, audio, final, ctx.is_cancelled, ctx.progress)
            notes.append(f"This video can't be saved as {ext[1:].upper()}, so it was saved as MKV.")
        for note in notes:
            ctx.warn(note)
        return final

    def planned_path(self, media_path: Optional[str], out_base: str, output_dir: Optional[str]) -> str:
        """Where the dub goes: movie_dub_ur.mp4 beside the media, or a WAV file."""
        suffix = f"_dub_{self.language}"
        if self.settings.output == DubbingDefaults.OUTPUT_WAV or media_path is None:
            return output_path(out_base, suffix, ".wav", output_dir)
        ext = output_ext(media_path, self.settings.output == DubbingDefaults.OUTPUT_REPLACE)
        return output_path(media_path, suffix, ext, output_dir)

    # ── Voices ───────────────────────────────────────────────────────────────

    def _resolve(self, choice: str, source: Source) -> tuple[VoiceOption, Optional[str]]:
        """The voice a choice names in the dub's language, and a note when it isn't the one asked for
        or may not speak clearly."""
        mode, can_clone = self.settings.mode, source.can_clone
        # A recording the user chose to clone is used even where it may be unclear, with a note.
        foreign = not source.speaks(self.language) and not source.reference_audio
        if choice in (DubbingDefaults.VOICE_AUTO, ""):
            voice, warning = resolve_voice(self.language, mode, DubbingDefaults.VOICE_AUTO, can_clone, foreign)
            return voice, warning or self._recording_note(voice, source)
        if choice == DubbingDefaults.VOICE_STOCK:
            # Whichever stock engine speaks the language is what was asked for, so there is no note.
            return resolve_voice(self.language, ENGINE_KOKORO, DubbingDefaults.VOICE_AUTO, False)[0], None
        if choice == DubbingDefaults.VOICE_ORIGINAL or choice.startswith(LIBRARY_PREFIX):
            cloner = mode if mode in CLONING_ENGINES else ENGINE_OMNIVOICE
            # A voice that is gone is reported before anything is loaded.
            saved = self._library.get(choice) if choice.startswith(LIBRARY_PREFIX) else None
            voice, warning = resolve_voice(
                self.language, cloner, DubbingDefaults.VOICE_AUTO, can_clone or saved is not None, foreign and not saved,
            )
            if saved and voice.engine not in CLONING_ENGINES:
                raise ValueError(f"{ENGINE_LABELS[cloner]} can't speak this language with a saved voice. "
                                 "Choose a stock voice.")
            if saved:
                unclear = saved.language != self.language
                return voice, warning or (foreign_voice_note(voice.engine, self.language) if unclear else None)
            return voice, warning or self._recording_note(voice, source)
        stock = voice_by_key(choice)
        if stock is None:
            raise ValueError(f"Unknown voice: {choice}.")
        return resolve_voice(self.language, stock.engine, choice, can_clone)

    def _recording_note(self, voice: VoiceOption, source: Source) -> Optional[str]:
        """The note for a separate recording to clone, whose language nobody told."""
        return foreign_voice_note(voice.engine, self.language) if source.reference_audio else None

    def _engine(self, voice: VoiceOption, ctx: RunContext) -> SpeechEngine:
        """The loaded engine speaking with `voice`; a cloning engine is shared by all its speakers."""
        key = voice.engine if voice.engine in CLONING_ENGINES else voice.key
        engine = self._engines.get(key)
        if engine is None:
            engine = create_engine(voice, self.settings.device, self.settings.fast)
            engine.load(ctx.status, ctx.progress)
            self._engines[key] = engine
        return engine

    def _spread_stock_voices(
        self, voices: dict[int, VoiceOption], choices: dict[int, str], cues: list[Segment], speakers: list[int],
        source: Source,
    ) -> None:
        """Give speakers left on an automatic stock voice different ones, matching how high they speak."""
        unnamed = (DubbingDefaults.VOICE_AUTO, DubbingDefaults.VOICE_ORIGINAL, DubbingDefaults.VOICE_STOCK, "")
        automatic = [n for n, choice in choices.items()
                     if choice in unnamed and voices[n].engine not in CLONING_ENGINES]
        if len(automatic) < 2 or not source.has_sound:
            return
        audio = source.voice_audio()
        pitches = [voice_pitch(cues, speakers, n, audio, REFERENCE_RATE) for n in automatic]
        engine = voices[automatic[0]].engine
        taken = {voices[n].key for n in voices if n not in automatic}
        for number, voice in zip(automatic, distinct_voices(engine, self.language, pitches, taken)):
            voices[number] = voice

    def _own_references(
        self, cues: list[Segment], speakers: list[int], source: Source, voices: dict[int, VoiceOption],
        choices: dict[int, str],
    ) -> dict[int, list[ReferenceClip]]:
        """Reference clips for the speakers whose own voice is cloned."""
        needed = [n for n, v in voices.items() if v.engine in CLONING_ENGINES and not choices[n].startswith(LIBRARY_PREFIX)]
        if not needed:
            return {}
        if source.reference_audio:
            clip = ReferenceClip(load_audio(source.reference_audio, REFERENCE_RATE)[: _REFERENCE_MAX_S * REFERENCE_RATE])
            return dict.fromkeys(needed, [clip])
        # The transcript's word times say what each clip holds, so nothing is transcribed again.
        words = [w for cue in source.original.cues for w in cue["words"]] if source.original else None
        return reference_clips(cues, source.voice_audio(), REFERENCE_RATE, speakers, words)


def _planned(ctx: RunContext, things: str) -> Callable[[int, int, float], None]:
    """Says how many lines are new, and counts only those as this stage's work."""
    def planned(new: int, lines: int, part: float) -> None:
        ctx.shorten(part)
        if new < lines:
            ctx.status(f"Speaking {new} of {lines} {things}..." if new else f"Putting the {things} together...")

    return planned


@contextmanager
def work_folder(directory: str) -> Iterator[str]:
    """A temporary folder beside the output, removed afterwards."""
    folder = tempfile.mkdtemp(prefix=f"{WORK_PREFIX}dub-", dir=directory)
    with noted(folder):
        try:
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)
