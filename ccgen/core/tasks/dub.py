# dub.py - speak subtitles in a chosen or cloned voice and put the speech into the media

import os
from typing import Optional, Union

from ccgen.config.defaults import DubbingDefaults
from ccgen.config.profiles import dub_engine
from ccgen.core.subtitle_parser import is_subtitle
from ccgen.core.tasks.base import RunContext, Task, TaskResult, Track
from ccgen.core.tasks.configs import DubConfig, DubStep
from ccgen.core.tasks.dubber import Dubber, DubSettings, Source, dub_stage_seconds, dub_stages
from ccgen.core.tasks.outputs import kept_message, place
from ccgen.core.tasks.translate import load_subtitle_track


class DubTask(Task[DubConfig]):
    """Dub one media file (or speak one subtitle file) with the configured voice."""

    def __init__(self, config: DubConfig) -> None:
        super().__init__(config)
        self._source = Source(self.media_path, reference_audio=config.reference_audio)
        self._track: Optional[Track] = None
        self._dubber: Optional[Dubber] = None

    @property
    def stages(self) -> list[str]:
        """Loading the voice, finding speakers, speaking, keeping the background, and writing."""
        return dub_stages(self.config.background, self.media_path is not None)

    def stage_seconds(self, stage: str) -> float:
        cfg = self.config
        return dub_stage_seconds(stage, [cfg.voice, *cfg.speaker_voices.values()], cfg.mode, cfg.profile)

    @property
    def media_path(self) -> Optional[str]:
        """The video or audio being dubbed; None when only a subtitle file was given."""
        return None if is_subtitle(self.config.input_path) else self.config.input_path

    def _prepare(self, ctx: RunContext) -> None:
        cfg = self.config
        track = load_subtitle_track(cfg.text_path)
        language = track.language if cfg.language == DubbingDefaults.LANGUAGE_AUTO else cfg.language
        if not language:
            raise ValueError(
                f"Can't tell which language {os.path.basename(cfg.text_path)} is in. "
                "Choose the speech language, or name the file with a suffix such as movie_ur.srt."
            )
        self._track = Track(cues=track.cues, language=language)
        self._dubber = Dubber(dub_settings(cfg, cfg.profile), language, self._source, ctx)
        self._dubber.load(ctx)

    def _run(self, ctx: RunContext) -> TaskResult:
        cfg = self.config
        if self._track is None or self._dubber is None:
            raise RuntimeError("prepare() must run before run().")
        if not self._track.cues:
            raise ValueError(f"{os.path.basename(cfg.text_path)} has no lines to speak.")
        for cue in self._track.cues:
            ctx.segment(cue)
        language = self._dubber.language
        planned = self._dubber.planned_path(self.media_path, cfg.text_path, cfg.output_dir)
        final = place(planned, cfg.existing)
        files = []
        if final is None:
            ctx.warn(kept_message(planned))
        else:
            files.append(self._dubber.dub(self._track, self._source, final, ctx, cfg.existing))
        return TaskResult(
            success=True, input_path=cfg.input_path, output_files=files, detected_language=language,
            output_languages=dict.fromkeys(files, language),
        )


def dub_settings(cfg: Union[DubConfig, DubStep], profile: str) -> DubSettings:
    """Pick the speech settings out of a dub config or a workflow's dub step, resolving an
    "auto" mode and quality with the performance profile."""
    choice = dub_engine(cfg.mode, profile, cfg.quality)
    return DubSettings(
        mode=choice.mode, fast=choice.fast, voice=cfg.voice, speakers=cfg.speakers, max_speakers=cfg.max_speakers,
        max_speedup=cfg.max_speedup, output=cfg.output, default_track=cfg.default_track, device=cfg.device,
        automatic=choice.automatic, background=cfg.background, watermark=cfg.watermark,
        speaker_voices=dict(cfg.speaker_voices),
    )
