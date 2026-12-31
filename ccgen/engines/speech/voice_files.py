# voice_files.py - where speech models live on disk, and fetching, checking, and removing them
#
# OmniVoice, ZONOS3-Mini, XTTS-v2, and the speaker-vector model come from the Hugging Face Hub and
# live in the shared Hugging Face cache, like the Whisper models. Piper voices, Kokoro's model, and
# the program that runs ZONOS3-Mini are kept under the app's local data folder, each in a folder of
# its own, so one can be removed without touching the others. Nothing here loads a model, so the
# Manage Models catalog can check and manage files without importing torch or ONNX.

import logging
import os
import re
import shutil
import tarfile
import zipfile
from typing import Callable, Optional

from huggingface_hub import hf_hub_download

from ccgen.config.defaults import AppInfo, ModelRepos
from ccgen.config.voices import ENGINE_KOKORO, ENGINE_OMNIVOICE, ENGINE_PIPER, ENGINE_XTTS, ENGINE_ZONOS, VoiceOption
from ccgen.system import PROGRAM_ENDING, local_folder
from ccgen.utils.download_progress import download_file, download_progress, retry_hf_load

_log = logging.getLogger(__name__)

ProgressCb = Optional[Callable[[int, int], None]]

# (repo, pinned revision, files) of each engine kept in the Hugging Face cache.
_XTTS = (ModelRepos.XTTS, ModelRepos.XTTS_REVISION, ModelRepos.XTTS_FILES)
_OMNIVOICE = (ModelRepos.OMNIVOICE, ModelRepos.OMNIVOICE_REVISION, ModelRepos.OMNIVOICE_FILES)
_ZONOS = (ModelRepos.ZONOS, ModelRepos.ZONOS_REVISION, ModelRepos.ZONOS_FILES)
_SPEAKER_VECTORS = (ModelRepos.SPEAKER_VECTORS, ModelRepos.SPEAKER_VECTORS_REVISION, ModelRepos.SPEAKER_VECTORS_FILES)
_VOICE_PRINT = (ModelRepos.VOICE_PRINT, ModelRepos.VOICE_PRINT_REVISION, ModelRepos.VOICE_PRINT_FILES)
_SEPARATOR = (ModelRepos.SEPARATOR, ModelRepos.SEPARATOR_REVISION, ModelRepos.SEPARATOR_FILES)
# The one program of the llama.cpp build that is needed, beside its libraries and licences.
_SPEECH_SERVER = f"llama-server{PROGRAM_ENDING}"
_SPEECH_SERVER_PART = re.compile(rf"{re.escape(_SPEECH_SERVER)}|.+\.dll|lib.+\.so[.\d]*|LICENSE.*")


def voices_root() -> str:
    """Folder holding downloaded Piper voices, the Kokoro model, and ZONOS3-Mini's program."""
    return os.path.join(local_folder(AppInfo.APP_NAME), "voices")


def voice_dir(voice: VoiceOption) -> str:
    """Folder holding one voice's files (Kokoro voices share the engine's model folder)."""
    if voice.engine == ENGINE_KOKORO:
        return os.path.join(voices_root(), ENGINE_KOKORO)
    return os.path.join(voices_root(), ENGINE_PIPER, voice.voice_id)


def piper_files(voice: VoiceOption) -> tuple[str, str]:
    """Repository paths of a Piper voice's ONNX model and its JSON config."""
    model = f"{voice.model_path}/{voice.voice_id}.onnx"
    return model, f"{model}.json"


def kokoro_paths() -> tuple[str, str]:
    """Local paths of Kokoro's ONNX model and voice bank."""
    directory = os.path.join(voices_root(), ENGINE_KOKORO)
    return tuple(os.path.join(directory, name) for name, _, _ in ModelRepos.KOKORO_FILES)  # type: ignore[return-value]


def engine_files_cached(engine: str, voice: Optional[VoiceOption] = None) -> bool:
    """True when every file the engine (and, for Piper, the given voice) needs is on disk."""
    if engine == ENGINE_XTTS:
        return _hub_paths(*_XTTS, local_only=True) is not None
    if engine == ENGINE_OMNIVOICE:
        return all(_hub_paths(*repo, local_only=True) is not None for repo in (_OMNIVOICE, _SPEAKER_VECTORS))
    if engine == ENGINE_ZONOS:
        return os.path.isfile(speech_server_path()) and _hub_paths(*_ZONOS, local_only=True) is not None
    if engine == ENGINE_KOKORO:
        return all(
            os.path.isfile(path) and os.path.getsize(path) == size
            for path, (_, size, _) in zip(kokoro_paths(), ModelRepos.KOKORO_FILES)
        )
    if voice is None:
        return False
    directory = voice_dir(voice)
    return all(os.path.isfile(os.path.join(directory, name)) for name in piper_files(voice))


def ensure_xtts(progress_num_cb: ProgressCb = None) -> str:
    """Download the XTTS-v2 checkpoint when needed; return its folder."""
    return _ensure_hub(_XTTS, progress_num_cb)


def ensure_omnivoice(progress_num_cb: ProgressCb = None) -> str:
    """Download OmniVoice (model and audio codec) when needed; return its folder."""
    return _ensure_hub(_OMNIVOICE, progress_num_cb)


def speech_server_path() -> str:
    """Where the program that runs ZONOS3-Mini is kept."""
    build = re.sub(r"\.zip$|\.tar\.gz$", "", ModelRepos.LLAMA_FILE[0])
    return os.path.join(voices_root(), ENGINE_ZONOS, build, _SPEECH_SERVER)


def ensure_zonos(progress_num_cb: ProgressCb = None) -> tuple[str, str, str]:
    """Download ZONOS3-Mini and the program that runs it when needed; return the paths of the
    program, the model, and its audio part."""
    program = speech_server_path()
    if not os.path.isfile(program):
        with download_progress(progress_num_cb):
            _download_speech_server(os.path.dirname(program))
    folder = _ensure_hub(_ZONOS, progress_num_cb)
    model, audio = ModelRepos.ZONOS_FILES
    return program, os.path.join(folder, model), os.path.join(folder, audio)


def _download_speech_server(folder: str) -> None:
    """Fetch the llama.cpp build and unpack what the server needs. The folder appears only once it is whole."""
    name, size, sha256 = ModelRepos.LLAMA_FILE
    archive = os.path.join(os.path.dirname(folder), name)
    download_file(f"{ModelRepos.LLAMA_RELEASE}/{name}", archive, size, sha256)
    unpacked = f"{folder}.part"
    shutil.rmtree(unpacked, ignore_errors=True)
    _unpack_speech_server(archive, unpacked)
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(unpacked, folder)
    os.unlink(archive)


def _unpack_speech_server(archive: str, folder: str) -> None:
    """Take the server, its libraries, and its licences out of a build: a flat .zip for Windows, and for
    Linux a .tar.gz with everything in one folder."""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as build:
            build.extractall(folder, [name for name in build.namelist() if _SPEECH_SERVER_PART.fullmatch(name)])
        return
    with tarfile.open(archive) as build:
        parts = []
        for member in build:
            member.name = member.name.partition("/")[2]
            if _SPEECH_SERVER_PART.fullmatch(member.name):
                parts.append(member)
        build.extractall(folder, parts, filter="data")


def ensure_speaker_vectors(progress_num_cb: ProgressCb = None) -> str:
    """Download the WavLM speaker-vector model when needed; return its folder."""
    return _ensure_hub(_SPEAKER_VECTORS, progress_num_cb)


def ensure_voice_print(progress_num_cb: ProgressCb = None) -> str:
    """Download the model that compares two people's voices when needed; return its path."""
    return os.path.join(_ensure_hub(_VOICE_PRINT, progress_num_cb), ModelRepos.VOICE_PRINT_FILES[0])


def ensure_separator(progress_num_cb: ProgressCb = None) -> str:
    """Download the voice separation model when needed; return its folder."""
    return _ensure_hub(_SEPARATOR, progress_num_cb)


def separator_cached() -> bool:
    """True when the voice separation model is on this PC."""
    return _hub_paths(*_SEPARATOR, local_only=True) is not None


def voice_print_cached() -> bool:
    """True when the model that compares two people's voices is on this PC."""
    return _hub_paths(*_VOICE_PRINT, local_only=True) is not None


def speaker_vectors_cached() -> bool:
    """True when the model that tells voices apart is on this PC."""
    return _hub_paths(*_SPEAKER_VECTORS, local_only=True) is not None


def ensure_kokoro(progress_num_cb: ProgressCb = None) -> tuple[str, str]:
    """Download Kokoro's model and voice bank when needed; return (model path, voices path)."""
    paths = kokoro_paths()
    with download_progress(progress_num_cb):
        for path, (name, size, sha256) in zip(paths, ModelRepos.KOKORO_FILES):
            if not (os.path.isfile(path) and os.path.getsize(path) == size):
                download_file(f"{ModelRepos.KOKORO_RELEASE}/{name}", path, size, sha256)
    return paths


def ensure_piper(voice: VoiceOption, progress_num_cb: ProgressCb = None) -> tuple[str, str]:
    """Download a Piper voice when needed; return (model path, config path)."""
    directory = voice_dir(voice)
    if engine_files_cached(ENGINE_PIPER, voice):
        return tuple(os.path.join(directory, name) for name in piper_files(voice))  # type: ignore[return-value]
    with download_progress(progress_num_cb):
        paths = [
            retry_hf_load(lambda name=name: hf_hub_download(ModelRepos.PIPER_VOICES, name, local_dir=directory))
            for name in piper_files(voice)
        ]
    return paths[0], paths[1]


def remove_engine_files(engine: str, voice: Optional[VoiceOption] = None) -> None:
    """Delete Kokoro's model, ZONOS3-Mini's program, or a single Piper voice from the voices folder."""
    if engine in (ENGINE_KOKORO, ENGINE_ZONOS):
        target = os.path.join(voices_root(), engine)
    elif engine == ENGINE_PIPER and voice is not None:
        target = voice_dir(voice)
    else:
        raise ValueError(f"Cannot remove files for {engine}.")
    root = os.path.realpath(voices_root())
    target = os.path.realpath(target)
    if os.path.commonpath((root, target)) != root or target == root:
        raise ValueError("Refusing to delete outside the voices folder.")
    if os.path.isdir(target):
        shutil.rmtree(target)


def folder_size(path: str) -> int:
    """Total size in bytes of every file under `path` (0 when it doesn't exist)."""
    return sum(
        os.path.getsize(os.path.join(base, name))
        for base, _, names in os.walk(path)
        for name in names
    )


def _ensure_hub(repo: tuple[str, str, tuple[str, ...]], progress_num_cb: ProgressCb) -> str:
    """Download a cached Hub model's files when needed; return the snapshot folder."""
    paths = _hub_paths(*repo, local_only=True)
    if paths is None:
        with download_progress(progress_num_cb):
            paths = _hub_paths(*repo, local_only=False)
    assert paths is not None
    # Every file sits under the snapshot folder; the first is always at its top level.
    return os.path.dirname(paths[0])


def _hub_paths(repo: str, revision: str, files: tuple[str, ...], local_only: bool) -> Optional[list[str]]:
    """Resolve every file of a model in the Hugging Face cache, or None when one is missing locally."""
    def fetch(name: str) -> str:
        return hf_hub_download(repo, name, revision=revision, local_files_only=local_only)

    try:
        if local_only:
            return [fetch(name) for name in files]
        return [retry_hf_load(lambda name=name: fetch(name)) for name in files]
    except OSError:
        if local_only:
            return None
        raise
