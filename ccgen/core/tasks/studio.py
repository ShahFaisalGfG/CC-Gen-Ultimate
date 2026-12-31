# studio.py - run a project from its source file to its finished files, one saved stage at a time
#
# The stages are those of the single tasks: transcribe, translate or transliterate, find the
# speakers, speak, separate the background, write. Each one saves its result in the project with a
# fingerprint of what it was made from (see ccgen/core/projects.py) and is skipped while that
# fingerprint matches. So the same run() starts a project, continues a stopped one, and applies
# the user's edits.

import logging
import os
from collections import Counter
from itertools import count
from typing import Callable, Optional

from ccgen.config.capabilities import language_name, script_of_text
from ccgen.config.defaults import DubbingDefaults, TransliterationDefaults
from ccgen.config.profiles import dub_engine, translation_engine, transliteration_engine, whisper_model
from ccgen.core import Segment
from ccgen.core.audio import load_audio
from ccgen.core.cues import CueLayout
from ccgen.core.projects import (
    GOAL_CAPTIONS,
    GOAL_TRANSLITERATE,
    GOAL_VOICE,
    IN_USE,
    STAGE_BACKGROUND,
    STAGE_RESULT,
    STAGE_SPEAKERS,
    STAGE_TEXT,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_REVIEW,
    STATUS_RUNNING,
    STATUS_STOPPED,
    Line,
    Project,
    ProjectStore,
    Speaker,
    cues_of,
    lines_from,
    source_stamp,
)
from ccgen.core.subtitle_parser import is_subtitle
from ccgen.core.takes import TakeStore
from ccgen.core.tasks.base import ProgressCb, RunContext, SegmentCb, StatusCb, Task, TaskResult, Track, failed_result
from ccgen.core.tasks.configs import StudioConfig, StudioOptions, validate_transliterate
from ccgen.core.tasks.dubber import Dubber, DubSettings, Source, dub_stage_seconds
from ccgen.core.tasks.generate import transcribe
from ccgen.core.tasks.outputs import export_subtitles, kept_message, place
from ccgen.core.tasks.translate import create_translator, load_subtitle_track, translate_track
from ccgen.core.tasks.transliterate import transliterate_track
from ccgen.engines import separation
from ccgen.engines.captions import create_engine as create_caption_engine
from ccgen.engines.transliteration import create_engine as create_transliteration_engine
from ccgen.utils.files import digest
from ccgen.utils.helpers import plural

_log = logging.getLogger(__name__)

# How long a run waits for the one before it, which may have crashed and still be ending.
_LET_GO_S = 10.0
_TAKES = "lines"
_BACKGROUND = "background.flac"


class StudioTask(Task[StudioConfig]):
    """Bring one project up to date and write its finished files."""

    def __init__(self, config: StudioConfig) -> None:
        super().__init__(config)
        self._store = ProjectStore(config.store or None)
        self._read_project()

    def _read_project(self) -> None:
        """Take the project as it is saved now."""
        self._project = self._store.load(self.config.project)
        self._options = StudioOptions(**self._project.options)
        self._source = Source(None if is_subtitle(self._project.source) else self._project.source)

    @property
    def stages(self) -> list[str]:
        """Every stage the goal goes through in this run; finished ones pass by at once."""
        project = self._project
        stages = ["transcribe"]
        if project.goal == GOAL_TRANSLITERATE:
            stages.append("transliterate")
        elif project.has_result_text:
            stages.append("translate")
        if self._waits_for_review:
            return stages
        if project.speaks:
            stages += ["load", "speakers", "speak"]
            if self._source.media_path is not None and self._options.background != DubbingDefaults.BACKGROUND_REMOVE:
                stages.append("separate")
        return stages + ["write"]

    def stage_seconds(self, stage: str) -> float:
        options = self._options
        voices = [options.voice, *(s.voice for s in self._project.speakers if s.voice)]
        return dub_stage_seconds(stage, voices, options.mode, options.profile)

    @property
    def _waits_for_review(self) -> bool:
        """True when this run stops before speaking, so the text can be checked."""
        return self._project.speaks and self._options.review and not self._project.text_checked

    def run(
        self, status_cb: StatusCb = None, segment_cb: SegmentCb = None, progress_cb: ProgressCb = None,
    ) -> TaskResult:
        """Run every stage that isn't up to date and record how it ended in the project."""
        try:
            with self._store.claim(self._project.id, _LET_GO_S) as free:
                if not free:
                    raise ValueError(IN_USE)
                self._read_project()  # a run this one waited for has saved more since
                return self._run_claimed(status_cb, segment_cb, progress_cb)
        except ValueError as error:
            return failed_result(self._project.source, error)

    def _run_claimed(self, status_cb: StatusCb, segment_cb: SegmentCb, progress_cb: ProgressCb) -> TaskResult:
        project = self._project
        # A project that still says so at the next start was cut off (see ProjectStore.recover).
        project.status, project.error, project.warnings = STATUS_RUNNING, "", []
        self._store.save(project)
        result = super().run(status_cb, segment_cb, progress_cb)
        if result.success:
            project.warnings = result.warnings
            if project.status == STATUS_RUNNING:
                project.status, project.changed = STATUS_DONE, False
        else:
            project.status = STATUS_STOPPED if result.cancelled else STATUS_FAILED
            project.error = "" if result.cancelled else result.error
        self._store.save(project)
        return result

    def _run(self, ctx: RunContext) -> TaskResult:
        project = self._project
        lines = self._text(ctx)
        for cue in cues_of(lines, project.language):
            ctx.segment(cue)
        if not lines:
            if project.speaks:
                raise ValueError("No speech was found in this file, so there is nothing to say in a new voice.")
            ctx.warn("No speech was found, so the subtitle files are empty.")
        if project.goal == GOAL_TRANSLITERATE:
            self._transliterate(lines, ctx)
        elif project.has_result_text:
            self._translate(lines, ctx)
        if not project.speaks:
            return self._write_subtitles(lines, ctx)
        if self._waits_for_review:
            project.status = STATUS_REVIEW
            return self._result([])
        return self._dub(lines, ctx)

    # ── Text ─────────────────────────────────────────────────────────────────

    def _text(self, ctx: RunContext) -> list[Line]:
        """The source's lines: read from the project, from a subtitle file, or by listening."""
        project, options = self._project, self._options
        ctx.begin("transcribe", "Reading the text...")
        text_file = project.source if self._source.media_path is None else options.text_path
        if text_file:
            key = digest("file", source_stamp(text_file), options.spoken_language)
        else:
            model = whisper_model(options.model_name, options.profile)
            key = digest("speech", source_stamp(project.source), model, options.spoken_language, options.beam_size,
                         options.vad_filter, options.max_line_length, options.max_lines)
        if project.stages.get(STAGE_TEXT) == key:
            ctx.skip()
            return self._store.lines(project.id)
        track = load_subtitle_track(text_file, options.spoken_language) if text_file else self._transcribe(ctx)
        if text_file and not track.language:
            raise ValueError(f"Can't tell which language {os.path.basename(text_file)} is in. Choose its language.")
        lines = lines_from(track.cues)
        project.language = track.language
        # New text makes everything that was built on the old one stale.
        project.stages = {STAGE_TEXT: key, **{k: v for k, v in project.stages.items() if k == STAGE_BACKGROUND}}
        self._save(lines)
        return lines

    def _transcribe(self, ctx: RunContext) -> Track:
        """Listen to the source and write down what is said."""
        options = self._options
        engine = create_caption_engine(
            model_name=whisper_model(options.model_name, options.profile), device=options.whisper_device,
            compute_type=options.compute_type,
        )
        engine.load(ctx.status, ctx.progress)
        ctx.status("Listening to the speech...")
        return transcribe(
            engine, load_audio(self._project.source, warn=ctx.warn), options.spoken_language or None, options.beam_size,
            options.vad_filter, self._layout, ctx,
        )

    def _translate(self, lines: list[Line], ctx: RunContext) -> None:
        """Fill in every line's translation, keeping the ones the user wrote."""
        project, options = self._project, self._options
        ctx.begin("translate", "Translating...")
        source, target = project.language, options.target_language
        if target in ("", DubbingDefaults.LANGUAGE_AUTO) or target == source:
            # A dub into the language that is spoken anyway says the same words.
            self._keep_text(lines, source, ctx)
            return
        engine_key = translation_engine(options.translation_engine, options.profile, source, target)
        key = digest(engine_key, source, target, project.speaks, [line.text for line in lines])
        if project.stages.get(STAGE_RESULT) == key:
            ctx.skip()
            return
        engine, meaning = create_translator(options.translation_engine, source, target, options.profile, project.speaks)
        memory = self._store.memory(project.id)
        try:
            track = translate_track(
                Track(cues_of(lines, source), source), engine, source, target, ctx, meaning, memory,
                scope=digest(engine_key, source, target, project.speaks),
            )
        finally:
            self._store.save_memory(project.id, memory)
        self._take_results(lines, track.cues, target, "", ctx)
        project.stages[STAGE_RESULT] = key
        self._save(lines)

    def _transliterate(self, lines: list[Line], ctx: RunContext) -> None:
        """Fill in every line's text in the other script, keeping the ones the user wrote."""
        project, options = self._project, self._options
        ctx.begin("transliterate", "Changing the script...")
        source = options.source_script
        if source in ("", TransliterationDefaults.SOURCE_AUTO):
            source = script_of_text(project.language, " ".join(line.text for line in lines))
        if not source:
            raise ValueError(f"{language_name(project.language) or 'This language'}'s script can't be changed yet.")
        target = options.target_script
        engine_key = transliteration_engine(options.transliteration_engine, options.profile, source, target)
        validate_transliterate(options.transliteration_engine, source, target, options.profile)
        key = digest(engine_key, source, target, [line.text for line in lines])
        if project.stages.get(STAGE_RESULT) == key:
            ctx.skip()
            return
        engine = create_transliteration_engine(engine_key, source_scheme=source, target_scheme=target)
        track = transliterate_track(Track(cues_of(lines, project.language), project.language), engine, source, target, ctx)
        self._take_results(lines, track.cues, project.language, target, ctx)
        project.source_script = source
        project.stages[STAGE_RESULT] = key
        self._save(lines)

    def _keep_text(self, lines: list[Line], language: str, ctx: RunContext) -> None:
        """Use the original words as the result."""
        ctx.skip()
        key = digest("same", [line.text for line in lines])
        if self._project.stages.get(STAGE_RESULT) != key:
            if not self._project.speaks:
                ctx.warn(f"The text is already in {language_name(language)}, so it was kept as it is.")
            self._take_results(lines, cues_of(lines, language), language, "", ctx)
            self._project.stages[STAGE_RESULT] = key
            self._save(lines)

    def _take_results(self, lines: list[Line], cues: list[Segment], language: str, script: str, ctx: RunContext) -> None:
        """Store each cue's text in its line. A line the user edited keeps the user's words, unless
        those are in the language or script the result had before."""
        project = self._project
        by_id = {cue["id"]: cue["text"] for cue in cues}
        same = project.result_language in ("", language) and project.script in ("", script)
        outdated = 0 if same else sum(line.edited for line in lines)
        for line in lines:
            if not (line.edited and same):
                line.result, line.edited = by_id.get(line.id, ""), False
        if outdated:
            ctx.warn(f"{plural(outdated, 'line')} you had changed got new text, because the result is in another "
                     f"{'script' if script else 'language'} now.")
        project.result_language, project.script = language, script

    # ── Speech ───────────────────────────────────────────────────────────────

    def _dub(self, lines: list[Line], ctx: RunContext) -> TaskResult:
        """Speak the lines and write the media with its new voice."""
        project, options = self._project, self._options
        own_words = project.goal == GOAL_VOICE
        language = project.language if own_words else project.result_language
        # A line left empty by its translation gives its time to the line before it (see cues_of).
        cues = [cue for cue in cues_of(lines, language, result=not own_words) if cue["text"].strip()]
        by_id = {line.id: line for line in lines}
        spoken = [by_id[cue["id"]] for cue in cues]
        if not spoken:
            raise ValueError("Every line is empty, so there is nothing to say.")
        source = self._source
        source.original = Track(cues_of(lines, project.language), project.language)
        dubber = Dubber(self._dub_settings(), language, source, ctx)
        planned = dubber.planned_path(source.media_path, project.source, options.output_dir or None)
        final = place(planned, options.existing, project.outputs)
        if final is None:
            ctx.warn(kept_message(planned))
            return self._result(project.outputs)
        dubber.load(ctx)

        ctx.begin("speakers", "Finding who speaks when...")
        key = digest([(line.start, line.end) for line in spoken], options.speakers, options.max_speakers,
                     dubber.voice.engine)
        if project.stages.get(STAGE_SPEAKERS) != key:
            found = dubber.find_speakers(cues, source, ctx)
            if found is not None:
                self._take_speakers(spoken, found)
                project.stages[STAGE_SPEAKERS] = key
            self._name_speakers(spoken)
            self._save(lines)
        else:
            ctx.skip()
        dubber.settings.speaker_voices = {s.id: s.voice for s in project.speakers if s.voice}
        numbers = [line.speaker for line in spoken]
        cast = dubber.cast(cues, numbers, source, ctx)

        ctx.begin("speak", f"Speaking {len(spoken)} lines...")
        folder = self._store.path(project.id)
        speech = os.path.join(folder, "speech.wav")
        takes = TakeStore(os.path.join(folder, _TAKES))
        report = dubber.speak(
            Track(cues, language), numbers, cast, source, speech, ctx, takes, [line.take for line in spoken],
        )
        takes.prune({spoken_line.key for spoken_line in report.lines})
        for warning in report.warnings():
            ctx.warn(warning)
        background = self._background(dubber, cues, source, folder, ctx) if dubber.keeps_background(source) else None
        ctx.begin("write", "Writing the finished file...")
        os.makedirs(os.path.dirname(os.path.abspath(final)), exist_ok=True)
        try:
            path = dubber.finish(
                speech, background, cues, source, final, folder, ctx, options.existing, project.outputs,
            )
        finally:
            for name in ("speech.wav", "mix.wav"):
                _remove(os.path.join(folder, name))
        return self._result([path], language)

    def _background(
        self, dubber: Dubber, cues: list[Segment], source: Source, folder: str, ctx: RunContext,
    ) -> str:
        """The source's music and effects, separated once per project."""
        path = os.path.join(folder, _BACKGROUND)
        ctx.begin("separate", "Separating the voices from the music...")
        spoken = source.original.cues if source.original else cues
        key = digest(source_stamp(self._project.source), separation.MODEL_ID, [(c["start"], c["end"]) for c in spoken])
        if self._project.stages.get(STAGE_BACKGROUND) != key or not os.path.isfile(path):
            dubber.separate(cues, source, path, ctx)
            self._project.stages[STAGE_BACKGROUND] = key
            self._store.save(self._project)
        else:
            ctx.skip()
        return path

    def _take_speakers(self, lines: list[Line], found: list[int]) -> None:
        """Give every line the speaker that was heard. Speakers heard before keep their numbers, and
        with them their names and voices; lines the user gave to somebody stay with them."""
        if self._options.speakers == DubbingDefaults.SPEAKERS_SINGLE:
            for line in lines:
                line.speaker, line.speaker_set = 0, False
            return
        numbers: dict[int, int] = {}
        if self._project.speakers:
            heard = [(new, line.speaker) for line, new in zip(lines, found) if not line.speaker_set]
            numbers = _same_speakers(heard, {speaker.id for speaker in self._project.speakers})
        for line, speaker in zip(lines, found):
            if not line.speaker_set:
                line.speaker = numbers.get(speaker, speaker)

    def _name_speakers(self, lines: list[Line]) -> None:
        """One entry per speaker heard; names and voices the user gave are kept."""
        known = {speaker.id: speaker for speaker in self._project.speakers}
        self._project.speakers = [
            known.get(number) or Speaker(number, f"Speaker {number + 1}") for number in sorted({x.speaker for x in lines})
        ]

    def _dub_settings(self) -> DubSettings:
        options = self._options
        choice = dub_engine(options.mode, options.profile, options.quality)
        return DubSettings(
            mode=choice.mode, fast=choice.fast, voice=options.voice, speakers=options.speakers,
            max_speakers=options.max_speakers, max_speedup=options.max_speedup, output=options.audio,
            default_track=options.default_track, device=options.device, automatic=choice.automatic, background=options.background,
            watermark=options.watermark,
        )

    # ── Files ────────────────────────────────────────────────────────────────

    @property
    def _layout(self) -> CueLayout:
        return CueLayout(max_line_length=self._options.max_line_length, max_lines=self._options.max_lines)

    def _write_subtitles(self, lines: list[Line], ctx: RunContext) -> TaskResult:
        """Write the goal's subtitles in the chosen formats."""
        ctx.begin("write", "Writing the subtitles...")
        files = export_subtitles(self._project, lines, self._options.formats, ctx.warn)
        return self._result(files, self._project.result_language or self._project.language)

    def _result(self, files: list[str], language: str = "") -> TaskResult:
        if files:
            self._project.outputs = list(files)
        return TaskResult(
            success=True, input_path=self._project.source, output_files=list(files),
            detected_language=self._project.language, output_languages=dict.fromkeys(files, language),
        )

    def _save(self, lines: list[Line]) -> None:
        """Save the lines before the project, whose fingerprints vouch for them."""
        self._store.save_lines(self._project, lines)
        self._store.save(self._project)


def _same_speakers(heard: list[tuple[int, int]], known: set[int]) -> dict[int, int]:
    """The number each newly heard speaker had before, from (new, earlier) numbers of the same lines:
    whoever said most of them. Somebody new gets a number nobody has had."""
    numbers: dict[int, int] = {}
    for (new, earlier), _ in Counter(heard).most_common():
        if new not in numbers and earlier not in numbers.values():
            numbers[new] = earlier
    unused = (n for n in count() if n not in known)
    for new, _ in heard:
        if new not in numbers:
            numbers[new] = next(unused)
    return numbers


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass  # already gone, or still open in a player; the next run writes a new one
