# voices.py - save a voice to the user's library, hear whether a sentence was read as written and whether
# its owner agrees to its use elsewhere, and speak a text with any voice

import logging
import os
from dataclasses import asdict
from typing import Any, Optional

import numpy as np
import soundfile as sf

from ccgen.config.defaults import AUTO, ComputeDefaults, DubbingDefaults
from ccgen.config.licences import use_note, use_of
from ccgen.config.profiles import dub_engine, whisper_model
from ccgen.config.reading_texts import SAMPLE_TEXTS
from ccgen.config.voices import ENGINE_LABELS, voice_by_key
from ccgen.core import Segment
from ccgen.core.audio import audio_parts, load_audio
from ccgen.core.consent import LONGEST_S, OTHER_VOICE, consent_problem
from ccgen.core.cues import text_sentences
from ccgen.core.guided_reading import GuidedReading, timed_words
from ccgen.core.muxing import write_sound
from ccgen.core.projects import ProjectStore, cues_of
from ccgen.core.recording_checks import (
    FILE_NOTES,
    TWO_VOICES,
    sentence_problem,
    sound_problem,
    speech_seconds,
    speech_span,
    words_problem,
)
from ccgen.core.speakers import assign_speakers, reference_clips
from ccgen.core.takes import TakeStore
from ccgen.core.tasks.base import RunContext, Task, TaskResult
from ccgen.core.tasks.configs import (
    CheckConsentConfig,
    CheckReadingConfig,
    SaveVoiceConfig,
    SpeakConfig,
    VoiceSampleConfig,
)
from ccgen.core.tasks.dubber import Dubber, DubSettings, Source, dub_stage_seconds, work_folder
from ccgen.core.tasks.outputs import place
from ccgen.core.voice_library import SAMPLE_RATE, VoiceLibrary, best_part
from ccgen.engines.captions import CaptionEngine
from ccgen.engines.captions import create_engine as create_caption_engine
from ccgen.engines.speech import create_engine
from ccgen.engines.speech.base import REFERENCE_RATE
from ccgen.engines.speech.line_check import CHECK_TRANSCRIBER, character_error_rate, load_transcriber
from ccgen.engines.speech.voice_files import ensure_voice_print, speaker_vectors_cached, voice_print_cached
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.files import replacing

_log = logging.getLogger(__name__)

# A long recording is listened to in parts of this length, until one holds enough speech for a voice.
_PART_S = 60.0
_ENOUGH_S = 10.0
_HEARING_RATE = 16000
# Takes of earlier texts and voices stay until there are more than this, so going back to one is quick.
_TAKES_KEPT = 300


class SaveVoiceTask(Task[SaveVoiceConfig]):
    """Turn a recording, a guided reading, or a speaker of a project into a saved voice."""

    @property
    def stages(self) -> list[str]:
        """Finding out what is said, which a guided reading knows already, then saving."""
        return ["write"] if self.config.reading else ["transcribe", "write"]

    def _run(self, ctx: RunContext) -> TaskResult:
        config = self.config
        reading, rate = None, REFERENCE_RATE
        if config.reading:
            read = GuidedReading.load(config.input_path)
            if not read.sentences:
                raise ValueError("Nothing was read yet.")
            (audio, words), language = read.sample(), read.language
            reading, rate = read.reading(), SAMPLE_RATE
        else:
            ctx.begin("transcribe", "Listening to the voice...")
            audio, words, language = self._from_project(ctx) if config.project else self._from_recording(ctx)
        ctx.begin("write", "Saving the voice...")
        library = VoiceLibrary(config.library or None)
        voice = library.save(config.name, audio, rate, words, language, config.source, config.permission, reading,
                             config.replaces)
        return TaskResult(success=True, input_path=config.input_path, output_files=[library.sample_path(voice)],
                          report={"voice": voice.key})

    def _from_recording(self, ctx: RunContext) -> tuple[np.ndarray, list, str]:
        """The clearest stretch of a recording, its words, and its language."""
        engine = self._recogniser(ctx)
        best: tuple[np.ndarray, list, str] = (np.zeros(0, dtype=np.float32), [], "")
        several = False
        for part in audio_parts(self.config.input_path, REFERENCE_RATE, _PART_S):
            segments, language = self._listen(engine, part, ctx)
            runs = _one_speaker(segments, part)
            several = several or len(runs) > 1
            found = [best_part(part, REFERENCE_RATE, run) for run in runs]
            audio, words = max(found, key=lambda one: _spoken(one[1]))
            # Without words the loudest part is kept: it tells silence from sound without speech.
            if words and (not best[1] or audio.size > best[0].size) or not best[1] and _peak(audio) >= _peak(best[0]):
                best = audio, words, language
            if best[1] and best[0].size >= _ENOUGH_S * REFERENCE_RATE:
                break
        note = FILE_NOTES.get(sound_problem(best[0], REFERENCE_RATE)) if best[1] else None
        for message in (TWO_VOICES if several else None, note):
            if message:
                ctx.warn(message)
        return best

    def _from_project(self, ctx: RunContext) -> tuple[np.ndarray, list, str]:
        """The clearest recording of one of a project's speakers, its words, and its language."""
        store = ProjectStore(self.config.store or None)
        project = store.load(self.config.project)
        lines = store.lines(project.id)
        cues = cues_of(lines, project.language)
        if not any(line.speaker == self.config.speaker for line in lines):
            raise ValueError("That speaker isn't in the project any more.")
        sound = load_audio(project.source, REFERENCE_RATE)
        known = [w for cue in cues for w in cue["words"]]
        clips = reference_clips(cues, sound, REFERENCE_RATE, [line.speaker for line in lines], known or None)
        clip = max(clips[self.config.speaker], key=lambda c: c.audio.size)
        if clip.words:
            segment = Segment(id=0, start=0.0, end=clip.audio.size / REFERENCE_RATE, text="",
                              words=list(clip.words), language=project.language)
            return (*best_part(clip.audio, REFERENCE_RATE, [segment]), project.language)
        segments, language = self._listen(self._recogniser(ctx), clip.audio, ctx)
        return (*best_part(clip.audio, REFERENCE_RATE, segments), language)

    def _recogniser(self, ctx: RunContext) -> CaptionEngine:
        """The speech recognition of the profile, ready to listen."""
        engine = create_caption_engine(
            model_name=whisper_model(AUTO, self.config.profile), device=ComputeDefaults.DEFAULT_DEVICE,
            compute_type=ComputeDefaults.DEFAULT_COMPUTE_TYPE,
        )
        engine.load(ctx.status, ctx.progress)
        return engine

    @staticmethod
    def _listen(engine: CaptionEngine, sound: np.ndarray, ctx: RunContext) -> tuple[list[Segment], str]:
        """What is said in a recording, with word times, and its language."""
        length = max(1, round(sound.size * _HEARING_RATE / REFERENCE_RATE))
        heard = np.interp(np.linspace(0, max(0, sound.size - 1), length), np.arange(sound.size), sound)
        segments = engine.transcribe(
            heard.astype(np.float32), language=None, beam_size=5, vad_filter=True,
            progress_cb=ctx.status, segment_cb=None, progress_num_cb=ctx.progress,
        )
        return segments, segments[0]["language"] if segments else ""


def _one_speaker(segments: list[Segment], sound: np.ndarray) -> list[list[Segment]]:
    """The stretches in which the person who speaks most isn't interrupted by another one.

    Everything is one stretch while the model that tells voices apart isn't on this PC: it comes
    with voice cloning, and one recording is no reason to download it.
    """
    if len(segments) < 2 or not speaker_vectors_cached():
        return [segments]
    from ccgen.engines.speech.speaker_vectors import SAME_VOICE, speaker_vector

    speakers = assign_speakers(segments, sound, REFERENCE_RATE, lambda clip: speaker_vector(clip, REFERENCE_RATE),
                               DubbingDefaults.MAX_SPEAKERS, SAME_VOICE)
    said = {n: sum(s["end"] - s["start"] for s, who in zip(segments, speakers) if who == n) for n in set(speakers)}
    main = max(said, key=lambda n: said[n])
    runs: list[list[Segment]] = [[]]
    for segment, speaker in zip(segments, speakers):
        if speaker == main:
            runs[-1].append(segment)
        elif runs[-1]:
            runs.append([])
    return [run for run in runs if run]


def _spoken(words: list) -> float:
    """How much of a run of words is speech."""
    return sum(word["end"] - word["start"] for word in words)


def _peak(sound: np.ndarray) -> float:
    """The loudest sample."""
    return float(np.max(np.abs(sound))) if sound.size else 0.0


class VoiceSampleTask(Task[VoiceSampleConfig]):
    """Speak one sentence with a stock voice and keep the sound for the next time."""

    reads_input = False

    @property
    def stages(self) -> list[str]:
        """Loading the voice, then speaking."""
        return ["load", "speak"]

    def _run(self, ctx: RunContext) -> TaskResult:
        voice = voice_by_key(self.config.voice)
        assert voice is not None  # checked by the config
        path = os.path.join(self.config.folder or voice_samples_dir(), voice.key.replace(":", "-") + ".wav")
        if not os.path.isfile(path):
            ctx.begin("load", f"Loading {ENGINE_LABELS[voice.engine]}...")
            engine = create_engine(voice, "auto", True)
            engine.load(ctx.status, ctx.progress)
            ctx.begin("speak", f"Speaking with {voice.label}...")
            audio, rate = engine.synthesize(SAMPLE_TEXTS[voice.language])
            with replacing(path) as pending:
                sf.write(pending, audio, rate, subtype="PCM_16")
        return TaskResult(success=True, input_path=self.config.input_path, output_files=[path])


class CheckReadingTask(Task[CheckReadingConfig]):
    """Hear one sentence that was read aloud: were its words read, and when is each of them said."""

    @property
    def stages(self) -> list[str]:
        """Listening is all there is to do."""
        return ["transcribe"]

    def _run(self, ctx: RunContext) -> TaskResult:
        config = self.config
        ctx.begin("transcribe", "Listening to the sentence...")
        sound = load_audio(config.input_path, _HEARING_RATE)
        heard, segments = _heard(sound, config.language)
        ctx.check_cancelled()
        words = [word for segment in segments for word in segment.get("words") or []]
        start, end = speech_span(sound, _HEARING_RATE)
        problem = words_problem(heard, config.text, config.language, speech_seconds(sound, _HEARING_RATE))
        _log.debug("Reading check: %r heard as %r (%s)", config.text, heard, problem or "good")
        return TaskResult(success=True, input_path=config.input_path, report={
            "problem": problem, "error": round(character_error_rate(heard, config.text, config.language), 3),
            "words": timed_words(words, config.text, config.language, (start / _HEARING_RATE, end / _HEARING_RATE)),
        })


def _heard(sound: np.ndarray, language: str) -> tuple[str, list[Any]]:
    """The words of a sentence read aloud, as one text and with their times."""
    segments = load_transcriber(CHECK_TRANSCRIBER).transcribe(sound, language=language, vad_filter=False)
    return " ".join(segment["text"].strip() for segment in segments), segments


class CheckConsentTask(Task[CheckConsentConfig]):
    """Hear a voice's owner agree to its use outside the app: the sentence, its code, and that it is them."""

    @property
    def stages(self) -> list[str]:
        """Listening is all there is to do."""
        return ["transcribe"]

    def _run(self, ctx: RunContext) -> TaskResult:
        config = self.config
        from ccgen.engines.speech.voice_print import SAME_PERSON

        library = VoiceLibrary(config.library or None)
        question = library.consent_question(config.voice)
        ctx.begin("transcribe", "Listening to the sentence...")
        audio = load_audio(config.input_path, SAMPLE_RATE)
        problem, heard, similar = sentence_problem(audio, SAMPLE_RATE, LONGEST_S), "", 0.0
        if not problem:
            heard, _ = _heard(load_audio(config.input_path, _HEARING_RATE), question.language)
            problem = consent_problem(heard, question, speech_seconds(audio, SAMPLE_RATE))
        if not problem:
            similar = self._similar(audio, library, ctx)
            problem = "" if similar >= SAME_PERSON else OTHER_VOICE
        ctx.check_cancelled()
        _log.info("Consent for %s: %s (similarity %.3f)", config.voice, problem or "given", similar)
        if not problem:
            library.give_consent(config.voice, audio, heard, similar)
        return TaskResult(success=True, input_path=config.input_path, report={"problem": problem, "heard": heard})

    def _similar(self, audio: np.ndarray, library: VoiceLibrary, ctx: RunContext) -> float:
        """How much the recording sounds like the saved voice, 1 for the same."""
        from ccgen.engines.speech.voice_print import similarity

        if not voice_print_cached():
            ctx.status("Downloading the model that compares voices...")
            ensure_voice_print(ctx.progress)
        ctx.status("Comparing the voices...")
        saved = load_audio(library.sample_path(library.get(self.config.voice)), SAMPLE_RATE)
        return similarity(audio, saved, SAMPLE_RATE)


class SpeakTask(Task[SpeakConfig]):
    """Speak one text with a stock or saved voice, as a dub speaks its lines."""

    reads_input = False

    def __init__(self, config: SpeakConfig) -> None:
        super().__init__(config)
        self._dubber: Optional[Dubber] = None

    @property
    def stages(self) -> list[str]:
        """Loading the voice, then speaking."""
        return ["load", "speak"]

    def stage_seconds(self, stage: str) -> float:
        return dub_stage_seconds(stage, [self.config.voice], self.config.mode, self.config.profile)

    def _prepare(self, ctx: RunContext) -> None:
        config = self.config
        choice = dub_engine(config.mode, config.profile, config.quality)
        settings = DubSettings(
            mode=choice.mode, fast=choice.fast, voice=config.voice, speakers=DubbingDefaults.SPEAKERS_SINGLE,
            max_speakers=1, max_speedup=1.0, output=DubbingDefaults.OUTPUT_WAV, default_track=False,
            device=config.device, automatic=choice.automatic, background=DubbingDefaults.BACKGROUND_REMOVE,
            watermark=config.watermark,
        )
        self._dubber = Dubber(settings, config.language, Source(), ctx, VoiceLibrary(config.library or None))
        self._dubber.load(ctx)

    def _run(self, ctx: RunContext) -> TaskResult:
        if self._dubber is None:
            raise RuntimeError("prepare() must run before run().")
        config = self.config
        paragraphs = text_sentences(config.text, config.language)
        takes = TakeStore(config.takes) if config.takes else None
        output = place(config.output_path, config.existing) or config.output_path
        ctx.begin("speak", "Speaking...")
        directory = os.path.dirname(os.path.abspath(output))
        os.makedirs(directory, exist_ok=True)
        with work_folder(directory) as folder:
            speech = os.path.join(folder, "speech.wav")
            sentences = self._dubber.say(paragraphs, speech, ctx, takes, config.tries)
            write_sound(speech, output, config.language, ctx.is_cancelled)
        if takes and takes.count() > _TAKES_KEPT:
            takes.prune({os.path.splitext(os.path.basename(sentence.file))[0] for sentence in sentences})
        unclear = [str(number) for number, sentence in enumerate(sentences, 1) if sentence.unclear]
        if unclear and len(sentences) > 1:
            ctx.warn(f"Some sentences may be hard to understand even after being spoken again: {', '.join(unclear)}. "
                     "Listen to them.")
        elif unclear:
            ctx.warn("The speech may be hard to understand even after being spoken again. Listen to it.")
        return TaskResult(
            success=True, input_path=config.input_path, output_files=[output],
            detected_language=config.language, output_languages={output: config.language},
            report={"unclear": bool(unclear), "sentences": [asdict(sentence) for sentence in sentences],
                    "use": use_of(self._dubber.voice), "use_note": use_note(self._dubber.voice)},
        )
