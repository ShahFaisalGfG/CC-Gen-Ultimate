# model_needs.py - the models a run will download before it starts working, and how long that takes
#
# A first run downloads its models (a first dub with voice cloning: 3.7 GB), which looks like a hang
# when nobody says so. The tabs show this note beside Start. It covers the speech recognition and
# voice models, the large ones; translation and transliteration models are smaller and per language
# pair, and are left to the run's own status messages.

from typing import Any, Iterable, Optional

from ccgen.config.defaults import AUTO, DubbingDefaults, ModelDefaults, ModelRepos
from ccgen.config.licences import pending
from ccgen.config.profiles import effective_profile, voice_engine, whisper_model
from ccgen.config.voices import engine_supports
from ccgen.core import jobs
from ccgen.core.errors import format_size
from ccgen.core.projects import SPOKEN_GOALS
from ccgen.engines.speech import voice_files
from ccgen.utils import model_status

# The connection the estimate assumes, in bytes per second (50 Mbit/s).
ASSUMED_BYTES_PER_SECOND = 50_000_000 / 8
_VOICE_BYTES = {
    DubbingDefaults.MODE_OMNIVOICE: ModelRepos.OMNIVOICE_SIZE_BYTES + ModelRepos.SPEAKER_VECTORS_SIZE_BYTES,
    DubbingDefaults.MODE_ZONOS: ModelRepos.ZONOS_SIZE_BYTES + ModelRepos.LLAMA_FILE[1],
    DubbingDefaults.MODE_XTTS: ModelRepos.XTTS_SIZE_BYTES,
    DubbingDefaults.MODE_KOKORO: sum(size for _, size, _ in ModelRepos.KOKORO_FILES),
}
_VOICE_NAMES = {
    DubbingDefaults.MODE_OMNIVOICE: "OmniVoice voice cloning",
    DubbingDefaults.MODE_ZONOS: "ZONOS3-Mini voice cloning",
    DubbingDefaults.MODE_XTTS: "XTTS-v2 voice cloning",
    DubbingDefaults.MODE_KOKORO: "Kokoro voices",
}


def missing_models(
    task: str, options: dict[str, Any], settings: dict[str, Any], has_media: bool,
    steps: Optional[list[dict[str, Any]]] = None,
) -> list[tuple[str, int]]:
    """(name, size in bytes) of each large model a run would download first.

    `has_media` says whether the queue holds video or audio, which is transcribed first.
    """
    profile = effective_profile(settings)
    whisper: list[str] = []
    dubs: list[dict[str, Any]] = [options] if task == "dub" else []
    if task == "generate":
        whisper.append(str(options["model_name"]))
    elif task == "workflow":
        whisper += [str(step["model_name"]) for step in steps or [] if step["kind"] == "generate"]
        dubs = [step for step in steps or [] if step["kind"] == "dub"]
    elif has_media:
        whisper.append(str(jobs.generate_step_options(settings)["model_name"]))
    voices = [jobs.dub_model(dub, settings) for dub in dubs]
    background = has_media and any(_keeps_background(dub) for dub in dubs)
    # Stock voices need the speaker detector too, to give each speaker a voice.
    detector = has_media and any(dub.get("speakers") != DubbingDefaults.SPEAKERS_SINGLE for dub in dubs)
    return _missing([whisper_model(name, profile) for name in whisper], voices, background, detector)


def missing_studio_models(
    goal: str, options: dict[str, Any], has_media: bool, has_text: bool = False, voices: Iterable[str] = (),
) -> list[tuple[str, int]]:
    """missing_models() for a project; `voices` are its speakers' own voice choices and `has_text`
    says that its text comes from a subtitle file."""
    listens = has_media and not has_text
    whisper = [whisper_model(options["model_name"], options["profile"])] if listens else []
    if goal not in SPOKEN_GOALS:
        return _missing(whisper, [], False, False)
    choices = [options["voice"], *(voice for voice in voices if voice)]
    engines = [voice_engine(choice, options["mode"], options["profile"]) for choice in choices]
    detector = has_media and options["speakers"] != DubbingDefaults.SPEAKERS_SINGLE
    return _missing(whisper, engines, has_media and _keeps_background(options), detector)


def missing_voice(engine: str) -> str:
    """The voice model an engine downloads before it first speaks, with its size ("" when it is here)."""
    return ", ".join(f"{name} ({format_size(size)})" for name, size in _missing([], [engine], False, False))


def speech_needs(voice: str, language: str, settings: dict[str, Any]) -> dict[str, Any]:
    """What stands before speaking a text with a voice: a licence to accept, a download, or a voice
    engine that doesn't speak the language."""
    engine = voice_engine(voice, str((settings.get("dubbing") or {}).get("mode") or AUTO), effective_profile(settings))
    return {"licence": pending(settings, [engine]), "download": missing_voice(engine),
            "silent": not engine_supports(engine, language)}


def _keeps_background(options: dict[str, Any]) -> bool:
    return options.get("background", DubbingDefaults.DEFAULT_BACKGROUND) != DubbingDefaults.BACKGROUND_REMOVE


def _missing(whisper: list[str], voices: list[str], background: bool, detector: bool) -> list[tuple[str, int]]:
    """The models among these that aren't on this PC yet."""
    missing = [
        (f"Whisper {name}", ModelDefaults.MODEL_SIZES_MB.get(name, 0) * 1_000_000)
        for name in dict.fromkeys(whisper) if not model_status.whisper_cached(name)
    ]
    for engine in dict.fromkeys(voices):
        if engine in _VOICE_BYTES and not voice_files.engine_files_cached(engine):
            missing.append((_VOICE_NAMES[engine], _VOICE_BYTES[engine]))
    if detector and DubbingDefaults.MODE_OMNIVOICE not in voices and not voice_files.speaker_vectors_cached():
        missing.append(("the speaker detector", ModelRepos.SPEAKER_VECTORS_SIZE_BYTES))
    if background and not voice_files.separator_cached():
        missing.append(("the background sound model", ModelRepos.SEPARATOR_SIZE_BYTES))
    return missing


def download_note(missing: list[tuple[str, int]]) -> str:
    """One sentence for the run bar: what Start downloads first, and about how long it takes."""
    if not missing:
        return ""
    total = sum(size for _, size in missing)
    minutes = max(1, round(total / ASSUMED_BYTES_PER_SECOND / 60))
    names = ", ".join(f"{name} ({format_size(size)})" for name, size in missing)
    return f"Start downloads {names} first: about {minutes} min at 50 Mbit/s. It runs offline after that."
