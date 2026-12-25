# workflow.py - run a user-built chain of steps on one file, passing text between them in memory
#
# Every step names its input: the workflow's own file or an earlier step. Nothing depends on a
# step silently: a translation of a transcript takes that transcript's detected language, and a
# step whose input can't provide what it needs was rejected when the config was validated.

import logging
from typing import Optional

from ccgen.config.capabilities import language_name, scheme_name, script_for_language
from ccgen.config.defaults import DubbingDefaults, TransliterationDefaults
from ccgen.config.profiles import transliteration_engine, whisper_model
from ccgen.core.audio import load_audio
from ccgen.core.cues import CueLayout
from ccgen.core.subtitle_parser import is_subtitle
from ccgen.core.tasks.base import RunContext, Task, TaskResult, Track
from ccgen.core.tasks.configs import (
    DubStep,
    GenerateStep,
    TranslateStep,
    TransliterateStep,
    WorkflowConfig,
    step_input_index,
    validate_transliterate,
)
from ccgen.core.tasks.dub import dub_settings
from ccgen.core.tasks.dubber import Dubber, Source, dub_stage_seconds, dub_stages
from ccgen.core.tasks.generate import transcribe
from ccgen.core.tasks.outputs import kept_message, place, transliteration_suffix, write_track
from ccgen.core.tasks.translate import create_translator, load_subtitle_track, translate_track
from ccgen.core.tasks.transliterate import transliterate_track
from ccgen.engines.captions import create_engine as create_caption_engine
from ccgen.engines.captions.base import CaptionEngine
from ccgen.engines.transliteration import create_engine as create_transliteration_engine

_log = logging.getLogger(__name__)

# A step in people's words, for "Step 1 of 2: Making subtitles".
STEP_LABELS = {
    "generate": "Making subtitles",
    "translate": "Translating",
    "transliterate": "Transliterating",
    "dub": "Dubbing",
}
# Speech recognition models all load in prepare(), so their "load" stages come first.
_STEP_STAGES = {
    "generate": ["transcribe"],
    "translate": ["translate"],
    "transliterate": ["transliterate"],
}


class WorkflowTask(Task[WorkflowConfig]):
    """Run every step of a workflow on one file."""

    def __init__(self, config: WorkflowConfig) -> None:
        super().__init__(config)
        self._layout = CueLayout(max_line_length=config.max_line_length, max_lines=config.max_lines)
        self._captioners: dict[int, CaptionEngine] = {
            i: create_caption_engine(
                model_name=whisper_model(s.model_name, config.profile), device=s.device, compute_type=s.compute_type,
            )
            for i, s in enumerate(config.steps)
            if isinstance(s, GenerateStep)
        }

    @property
    def stages(self) -> list[str]:
        """Model loading for every generate step, then every stage of every step, in order."""
        loads = ["load"] * len(self._captioners)
        has_media = not is_subtitle(self.config.input_path)
        return loads + [
            stage for step in self.config.steps
            for stage in (dub_stages(step.background, has_media) if isinstance(step, DubStep) else _STEP_STAGES[step.kind])
        ]

    def stage_seconds(self, stage: str) -> float:
        dubs = [step for step in self.config.steps if isinstance(step, DubStep)]
        return max((dub_stage_seconds(stage, [d.voice, *d.speaker_voices.values()], d.mode, self.config.profile) for d in dubs),
                   default=super().stage_seconds(stage))

    def _prepare(self, ctx: RunContext) -> None:
        # Speech recognition models load up front; translation, transliteration, and voice
        # models load when their step runs, once the language they need is known.
        for engine in self._captioners.values():
            ctx.begin("load", "Loading speech recognition model...")
            engine.load(ctx.status, ctx.progress)

    def _run(self, ctx: RunContext) -> TaskResult:
        cfg = self.config
        tracks: list[Optional[Track]] = []
        files: list[str] = []
        languages: dict[str, str] = {}
        source_track: Optional[Track] = None
        detected = ""
        heard: Optional[Track] = None
        for index, step in enumerate(cfg.steps):
            ctx.status(f"Step {index + 1} of {len(cfg.steps)}: {STEP_LABELS[step.kind]}")
            if isinstance(step, GenerateStep):
                track = self._generate(index, step, ctx)
                detected = detected or track.language
                heard = heard or track
                if step.write_output:
                    files += self._write(track, "", languages, ctx)
                tracks.append(track)
                continue
            source = step_input_index(step.input)
            if source is None:
                source_track = source_track or load_subtitle_track(cfg.source_text_path, cfg.text_language)
                text = source_track
            else:
                text = tracks[source]
                assert text is not None  # validate_workflow rejects dub steps as inputs
            if isinstance(step, TranslateStep):
                track = self._translate(step, text, ctx, self._dubbed(index))
                if step.write_output:
                    files += self._write(track, f"_{step.target_lang}", languages, ctx)
            elif isinstance(step, TransliterateStep):
                track, source_scheme, target_scheme = self._transliterate(step, text, ctx)
                if step.write_output:
                    suffix = transliteration_suffix(source_scheme, target_scheme)
                    files += self._write(track, suffix, languages, ctx)
            else:
                path, language = self._dub(step, text, heard, ctx)
                if path:
                    files.append(path)
                    languages[path] = language
                track = None
            tracks.append(track)
        return TaskResult(
            success=True, input_path=cfg.input_path, output_files=files, detected_language=detected,
            output_languages=languages,
        )

    def _generate(self, index: int, step: GenerateStep, ctx: RunContext) -> Track:
        """Transcribe the workflow's media file."""
        ctx.begin("transcribe", "Reading audio...")
        audio = load_audio(self.config.input_path, warn=ctx.warn)
        ctx.status("Transcribing...")
        track = transcribe(
            self._captioners[index], audio, step.language, step.beam_size, step.vad_filter, self._layout, ctx,
        )
        if not track.cues:
            ctx.warn("No speech was found, so the transcript is empty.")
        return track

    def _dubbed(self, index: int) -> bool:
        """True when a dub step speaks the text of step `index`."""
        return any(isinstance(s, DubStep) and step_input_index(s.input) == index for s in self.config.steps)

    def _translate(self, step: TranslateStep, text: Track, ctx: RunContext, for_speech: bool) -> Track:
        """Translate an earlier step's text, taking its language when the step says auto.

        `for_speech`: a later step dubs this translation, so it is kept about as long to say.
        """
        ctx.begin("translate", "Translating...")
        source = text.language if step.source_lang == "auto" else step.source_lang
        if not source:
            raise ValueError("The language of this step's input is unknown. Choose its source language.")
        if source == step.target_lang:
            # Only an "auto" source gets here: a detected language that is already the target.
            ctx.warn(f"The text is already in {language_name(source)}, so it was kept as it is.")
            return Track(cues=text.cues, language=source, script=text.script)
        engine, meaning = create_translator(step.engine, source, step.target_lang, self.config.profile, for_speech)
        return translate_track(text, engine, source, step.target_lang, ctx, meaning)

    def _transliterate(self, step: TransliterateStep, text: Track, ctx: RunContext) -> tuple[Track, str, str]:
        """Convert an earlier step's text to the step's script; return (track, source script, target script).

        An "auto" source script is the script of the text's language, which a generate step
        only learns while transcribing, so the pair is checked here.
        """
        ctx.begin("transliterate", "Transliterating...")
        source = step.source_scheme
        target = step.target_scheme
        if source == TransliterationDefaults.SOURCE_AUTO:
            source = text.script or script_for_language(text.language)
            if not source:
                raise ValueError(
                    f"Transliteration doesn't support {language_name(text.language) or 'this language'}'s script."
                )
            if source == target and step.alternate_target and step.alternate_target != source:
                ctx.warn(f"The text is already in that script, so it was converted to "
                         f"{scheme_name(step.alternate_target)} instead.")
                target = step.alternate_target
            validate_transliterate(step.engine, source, target, self.config.profile)
        engine = create_transliteration_engine(
            transliteration_engine(step.engine, self.config.profile, source, target),
            source_scheme=source, target_scheme=target,
        )
        return transliterate_track(text, engine, source, target, ctx), source, target

    def _dub(self, step: DubStep, text: Track, heard: Optional[Track], ctx: RunContext) -> tuple[str, str]:
        """Speak an earlier step's text and put it into the workflow's media; return (path, language).

        `heard` is the transcript made in this run, whose words tell a cloning engine what each
        speaker says. The path is "" when a dub already there was kept.
        """
        cfg = self.config
        language = text.language if step.language == DubbingDefaults.LANGUAGE_AUTO else step.language
        if not language:
            raise ValueError("The language of this step's input is unknown. Choose the speech language.")
        media = None if is_subtitle(cfg.input_path) else cfg.input_path
        source = Source(media, original=heard)
        dubber = Dubber(dub_settings(step, cfg.profile), language, source, ctx)
        planned = dubber.planned_path(media, cfg.input_path, cfg.output_dir)
        final = place(planned, cfg.existing)
        if final is None:
            ctx.warn(kept_message(planned))
            return "", language
        dubber.load(ctx)
        return dubber.dub(Track(cues=text.cues, language=language), source, final, ctx, cfg.existing), language

    def _write(self, track: Track, suffix: str, languages: dict[str, str], ctx: RunContext) -> list[str]:
        """Write one step's subtitles in the workflow's formats, noting their language."""
        cfg = self.config
        ctx.status("Writing subtitle files...")
        files = write_track(
            track, cfg.input_path, suffix, cfg.formats, self._layout, cfg.output_dir, cfg.existing, ctx.warn,
        )
        languages.update(dict.fromkeys(files, track.language))
        return files
