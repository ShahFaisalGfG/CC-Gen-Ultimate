# voices.py - save a voice to the user's library, and speak a sample of a stock voice

import os

import numpy as np
import soundfile as sf

from ccgen.config.profiles import whisper_model
from ccgen.config.defaults import AUTO, ComputeDefaults
from ccgen.config.voices import ENGINE_LABELS, voice_by_key
from ccgen.core import Segment
from ccgen.core.audio import load_audio
from ccgen.core.projects import ProjectStore, cues_of
from ccgen.core.speakers import reference_clips
from ccgen.core.tasks.base import RunContext, Task, TaskResult
from ccgen.core.tasks.configs import SaveVoiceConfig, VoiceSampleConfig
from ccgen.core.voice_library import VoiceLibrary, best_part
from ccgen.engines.captions import create_engine as create_caption_engine
from ccgen.engines.speech import create_engine
from ccgen.engines.speech.base import REFERENCE_RATE
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.files import replacing

# What a stock voice says when the user wants to hear it.
SAMPLE_TEXT = {
    "ar": "مرحبا، هكذا يبدو صوتي في مقاطع الفيديو الخاصة بك.",
    "de": "Hallo, so klingt meine Stimme in deinen Videos.",
    "en": "Hello, this is how my voice sounds in your videos.",
    "es": "Hola, así suena mi voz en tus vídeos.",
    "fr": "Bonjour, voici comment ma voix sonne dans vos vidéos.",
    "hi": "नमस्ते, आपके वीडियो में मेरी आवाज़ ऐसी सुनाई देगी।",
    "ja": "こんにちは。あなたの動画では、私の声はこのように聞こえます。",
    "ko": "안녕하세요. 영상에서 제 목소리는 이렇게 들립니다.",
    "pt": "Olá, é assim que a minha voz soa nos seus vídeos.",
    "ru": "Здравствуйте, вот так мой голос звучит в ваших видео.",
    "tr": "Merhaba, sesim videolarınızda böyle duyulacak.",
    "ur": "السلام علیکم، آپ کی ویڈیوز میں میری آواز ایسی سنائی دے گی۔",
    "zh": "你好，我的声音在你的视频里听起来是这样的。",
}


class SaveVoiceTask(Task[SaveVoiceConfig]):
    """Turn a recording, or a speaker of a project, into a saved voice."""

    @property
    def stages(self) -> list[str]:
        """Finding out what is said, then saving."""
        return ["transcribe", "write"]

    def _run(self, ctx: RunContext) -> TaskResult:
        config = self.config
        ctx.begin("transcribe", "Listening to the voice...")
        if config.project:
            audio, words, language = self._from_project(ctx)
        else:
            sound = load_audio(config.input_path, REFERENCE_RATE)
            segments, language = self._listen(sound, ctx)
            audio, words = best_part(sound, REFERENCE_RATE, segments)
        ctx.begin("write", "Saving the voice...")
        library = VoiceLibrary(config.library or None)
        voice = library.save(config.name, audio, REFERENCE_RATE, words, language, config.source, config.permission)
        return TaskResult(success=True, input_path=config.input_path, output_files=[library.sample_path(voice)])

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
        segments, language = self._listen(clip.audio, ctx)
        return (*best_part(clip.audio, REFERENCE_RATE, segments), language)

    def _listen(self, sound: np.ndarray, ctx: RunContext) -> tuple[list[Segment], str]:
        """What is said in a recording, with word times, and its language."""
        engine = create_caption_engine(
            model_name=whisper_model(AUTO, self.config.profile), device=ComputeDefaults.DEFAULT_DEVICE,
            compute_type=ComputeDefaults.DEFAULT_COMPUTE_TYPE,
        )
        engine.load(ctx.status, ctx.progress)
        length = max(1, round(sound.size * 16000 / REFERENCE_RATE))
        heard = np.interp(np.linspace(0, max(0, sound.size - 1), length), np.arange(sound.size), sound)
        segments = engine.transcribe(
            heard.astype(np.float32), language=None, beam_size=5, vad_filter=True,
            progress_cb=ctx.status, segment_cb=None, progress_num_cb=ctx.progress,
        )
        return segments, segments[0]["language"] if segments else ""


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
            audio, rate = engine.synthesize(SAMPLE_TEXT[voice.language])
            with replacing(path) as pending:
                sf.write(pending, audio, rate, subtype="PCM_16")
        return TaskResult(success=True, input_path=self.config.input_path, output_files=[path])
