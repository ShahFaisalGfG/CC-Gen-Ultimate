# test_zonos_engine.py - ZONOS3-Mini voice cloning, with stand-ins for its server and its files

import io
import os
import shutil
import subprocess
import sys
import tarfile
import wave
import zipfile

import numpy as np
import psutil
import pytest

from ccgen.config import licences
from ccgen.config.defaults import DubbingDefaults, ModelRepos
from ccgen.config.voices import ENGINE_ZONOS, resolve_voice
from ccgen.core.tasks import dubber
from ccgen.engines.speech import create_engine, speech_server, voice_files, zonos_engine
from ccgen.engines.speech.base import REFERENCE_RATE, ReferenceClip
from ccgen.engines.speech.speech_server import SpeechServer

_RATE = 44100
_FAKE_SERVER = os.path.join(os.path.dirname(__file__), "fake_speech_server.py")


class _FakeServer:
    """Remembers what it was asked to say and answers with 0.1 s of sound per character."""

    def __init__(self):
        self.asked = []
        self.silent_answers = 0

    def speak(self, text, language, voice_wav, max_frames):
        self.asked.append((text, language, voice_wav, max_frames))
        if self.silent_answers:
            self.silent_answers -= 1
            return np.full(_RATE, 0.00003, dtype=np.float32), _RATE
        seconds = 100.0 if "endless" in text else len(text) / 10
        return np.full(int(min(seconds, max_frames / 15) * _RATE), 0.5, dtype=np.float32), _RATE


@pytest.fixture
def engine_for(monkeypatch):
    """Builds a loaded engine for a language, with one speaker's voice registered."""
    def build(language="en", clip_seconds=(3.0,)):
        server = _FakeServer()
        monkeypatch.setattr(zonos_engine._servers, "get_or_load", lambda key, loader: server)
        engine = create_engine(resolve_voice(language, ENGINE_ZONOS)[0], "auto")
        engine.load()
        engine.set_speakers({0: [
            ReferenceClip(np.full(int(s * REFERENCE_RATE), 0.25, dtype=np.float32)) for s in clip_seconds
        ]})
        return engine, server
    return build


@pytest.fixture
def server_for(monkeypatch, tmp_path):
    """Starts a SpeechServer whose program is the fake one."""
    start, started = speech_server.start_beside, []

    def fake_start(command, output, extra_env):
        env = {**extra_env, "FAKE_SPEECH_CRASHED": str(tmp_path / "crashed")}
        started.append(start([sys.executable, _FAKE_SERVER, *command[1:]], output, env))
        return started[-1]

    def build(model="model.gguf"):
        servers.append(SpeechServer("llama-server.exe", model, "audio.gguf"))
        return servers[-1], started

    servers: list[SpeechServer] = []
    monkeypatch.setattr(speech_server, "start_beside", fake_start)
    yield build
    for server in servers:
        server.close()


class TestZonosEngine:
    @pytest.mark.parametrize("language", [code for _, code in DubbingDefaults.LANGUAGES])
    def test_clones_in_every_dubbing_language_without_a_licence_to_accept(self, language):
        voice, warning = resolve_voice(language, ENGINE_ZONOS)
        assert (voice.engine, voice.model_path, warning) == (ENGINE_ZONOS, language, None)
        assert licences.pending({}, [ENGINE_ZONOS]) == ""

    def test_speaks_in_the_registered_voice(self, engine_for):
        engine, server = engine_for("es")
        audio, rate = engine.synthesize("Hola a todos")
        (text, language, voice_wav, _), = server.asked
        assert (text, language, rate) == ("Hola a todos.", "es", _RATE)
        assert audio.size == pytest.approx(len(text) / 10 * _RATE, abs=1)
        with wave.open(io.BytesIO(voice_wav)) as wav:
            assert (wav.getframerate(), wav.getnchannels(), wav.getnframes()) == (REFERENCE_RATE, 1, 3 * REFERENCE_RATE)

    def test_a_long_reference_is_cut_short(self, engine_for):
        engine, server = engine_for(clip_seconds=(8.0, 8.0))
        engine.synthesize("Hello")
        with wave.open(io.BytesIO(server.asked[0][2])) as wav:
            assert wav.getnframes() == 12 * REFERENCE_RATE

    def test_numbers_are_spelled_where_the_model_needs_it(self, engine_for):
        engine, server = engine_for("hi")
        engine.synthesize("5 लोग")
        assert server.asked[0][0] == "पाँच लोग।"

    def test_a_long_line_is_spoken_in_pieces(self, engine_for):
        engine, server = engine_for()
        engine.synthesize("One sentence that says something. " * 12)
        assert len(server.asked) > 1
        assert all(len(text) <= 200 for text, *_ in server.asked)

    def test_a_faster_line_reuses_the_take_that_was_heard(self, engine_for):
        engine, server = engine_for()
        natural, _ = engine.synthesize("Hello there everyone")
        faster, _ = engine.retime("Hello there everyone", 1.5)
        assert len(server.asked) == 1
        assert natural.size / faster.size == pytest.approx(1.5, rel=0.03)

    def test_another_line_is_spoken_before_it_is_made_faster(self, engine_for):
        engine, server = engine_for()
        engine.synthesize("First")
        engine.retime("Second", 1.2)
        assert [text for text, *_ in server.asked] == ["First.", "Second."]

    def test_speech_that_runs_on_is_reported(self, engine_for):
        engine, _ = engine_for()
        engine.synthesize("endless")
        assert engine.last_line_capped
        engine.synthesize("Hello")
        assert not engine.last_line_capped

    @pytest.mark.parametrize("silent_answers, asked, heard", [(2, 3, True), (99, 5, False)])
    def test_a_silent_answer_is_asked_for_again(self, engine_for, silent_answers, asked, heard):
        engine, server = engine_for()
        server.silent_answers = silent_answers
        audio, _ = engine.synthesize("Hello there")
        assert len(server.asked) == asked
        assert bool(audio.max() > 0.1) is heard

    def test_unregistered_speaker_is_an_error(self, engine_for):
        engine, _ = engine_for()
        with pytest.raises(RuntimeError, match="speaker 4"):
            engine.synthesize("Hello", speaker=4)

    def test_a_dub_expects_it_to_be_quicker_than_the_other_cloners(self):
        original = [DubbingDefaults.VOICE_ORIGINAL]
        light = dubber.dub_stage_seconds("speak", original, ENGINE_ZONOS, "light")
        assert dubber.dub_stage_seconds("speak", ["stock"], "auto", "light") < light
        assert light < dubber.dub_stage_seconds("speak", original, "omnivoice", "light")


class TestFaster:
    def test_keeps_the_pitch(self):
        tone = np.sin(np.arange(2 * _RATE) * 2 * np.pi * 200 / _RATE).astype(np.float32)
        spectrum = np.abs(np.fft.rfft(zonos_engine.faster(tone, _RATE, 1.4)[2000:2000 + _RATE]))
        assert int(spectrum.argmax()) == 200

    def test_normal_speed_changes_nothing(self):
        audio = np.ones(100, dtype=np.float32)
        assert zonos_engine.faster(audio, _RATE, 1.0) is audio


class TestSpeechServer:
    def test_speaks_with_its_own_key(self, server_for):
        server, _ = server_for()
        audio, rate = server.speak("Hello", "en", b"wav", 100)
        assert (audio.dtype, audio.size, rate) == (np.float32, 5 * _RATE // 10, _RATE)

    def test_a_server_that_ended_is_started_again(self, server_for):
        server, started = server_for()
        assert server.speak("crash once", "en", b"wav", 100)[0].size
        assert [p.poll() for p in started] == [3, None]

    def test_a_refused_line_says_why(self, server_for):
        server, started = server_for()
        with pytest.raises(RuntimeError, match="no such voice"):
            server.speak("refuse this", "en", b"wav", 100)
        assert len(started) == 1

    def test_a_model_that_does_not_load_says_why(self, server_for):
        with pytest.raises(RuntimeError, match="this model is broken"):
            server_for("broken.gguf")

    def test_ends_when_nothing_uses_it(self, server_for):
        server, started = server_for()
        server.close()
        assert started[0].poll() is not None

    def test_a_helper_ends_with_the_program_that_started_it(self):
        _end_a_starter().wait(20)

    @pytest.mark.skipif(sys.platform == "win32", reason="Windows ends helpers through a job object")
    def test_a_helper_ends_even_when_that_program_goes_first(self, tmp_path):
        slow = tmp_path / "setpriv"
        slow.write_text(f'#!/bin/sh\nsleep 1\nexec {shutil.which("setpriv")} "$@"\n', encoding="utf-8")
        slow.chmod(0o755)
        _end_a_starter(PATH=f"{tmp_path}{os.pathsep}{os.environ['PATH']}").wait(20)


def _end_a_starter(**environment: str) -> psutil.Process:
    """The helper of a program that was killed as soon as it had started the helper."""
    code = ("import sys, tempfile, time; from ccgen.utils.child_process import start_beside; "
            "p = start_beside([sys.executable, '-c', 'import time; time.sleep(60)'], tempfile.TemporaryFile()); "
            "print(p.pid, flush=True); time.sleep(60)")
    parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                              env={**os.environ, **environment})
    assert parent.stdout is not None
    helper = psutil.Process(int(parent.stdout.readline()))
    parent.kill()
    parent.communicate()
    return helper


_SERVER = "llama-server.exe" if sys.platform == "win32" else "llama-server"
_KEPT = ("LICENSE", "ggml.dll", "LICENSE-curl", _SERVER) if sys.platform == "win32" else (
    "LICENSE", "libggml.so", "libggml.so.1", "libggml.so.1.3.0", _SERVER)


def _write_build(path: str) -> None:
    """A llama.cpp build as its releases pack it for this system, with a program nothing here needs."""
    if path.endswith(".zip"):
        with zipfile.ZipFile(path, "w") as build:
            for name in (*_KEPT, "llama-cli.exe"):
                build.writestr(name, name)
        return
    with tarfile.open(path, "w:gz") as build:
        for name, link in (("LICENSE", ""), ("libggml.so", "libggml.so.1"), ("libggml.so.1", "libggml.so.1.3.0"),
                           ("libggml.so.1.3.0", ""), (_SERVER, ""), ("llama-cli", "")):
            member = tarfile.TarInfo(f"llama-b1/{name}")
            member.mode = 0o755
            member.type, member.linkname = (tarfile.SYMTYPE, link) if link else (tarfile.REGTYPE, "")
            build.addfile(member)


class TestFiles:
    @pytest.fixture(autouse=True)
    def _own_folder(self, monkeypatch, tmp_path):
        monkeypatch.setattr(voice_files, "voices_root", lambda: str(tmp_path / "voices"))
        monkeypatch.setattr(voice_files, "_hub_paths", lambda repo, revision, files, local_only:
                            [str(tmp_path / "hub" / name) for name in files])

    def test_downloads_the_program_once_and_keeps_only_what_it_needs(self, monkeypatch):
        fetched = []

        def download(url, path, size, sha256):
            fetched.append((url, size, sha256))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _write_build(path)

        monkeypatch.setattr(voice_files, "download_file", download)
        assert not voice_files.engine_files_cached(ENGINE_ZONOS)
        program, model, audio = voice_files.ensure_zonos()
        assert voice_files.ensure_zonos()[0] == program
        assert [os.path.basename(p) for p in (program, model, audio)] == [_SERVER, *ModelRepos.ZONOS_FILES]
        assert len(fetched) == 1 and fetched[0][1:] == ModelRepos.LLAMA_FILE[1:]
        assert sorted(os.listdir(os.path.dirname(program))) == sorted(_KEPT)
        assert os.listdir(os.path.dirname(os.path.dirname(program))) == [os.path.basename(os.path.dirname(program))]
        assert voice_files.engine_files_cached(ENGINE_ZONOS)

        voice_files.remove_engine_files(ENGINE_ZONOS)
        assert not voice_files.engine_files_cached(ENGINE_ZONOS)
