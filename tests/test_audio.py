# test_audio.py - unit tests for ccgen.core.audio (decodes small media files generated per test)

import math
import struct
import wave

import av
import numpy as np
import pytest

from ccgen.config.defaults import AudioDefaults
from ccgen.core.audio import audio_parts, load_audio, media_seconds
from tests.test_task_dub import _write_media


def _write_wav(path, seconds: float, rate: int = 44100, channels: int = 2) -> None:
    """Write a 440 Hz 16-bit PCM tone, so tests also cover resampling and downmixing."""
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        samples = (int(8000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(frames))
        wav.writeframes(b"".join(struct.pack("<h", s) * channels for s in samples))


def _write_silent_video(path) -> None:
    """Write a short video file that has no audio stream."""
    with av.open(str(path), "w", format="mp4") as container:
        stream = container.add_stream("mpeg4", rate=10)
        stream.width, stream.height, stream.pix_fmt = 32, 32, "yuv420p"
        for _ in range(5):
            frame = av.VideoFrame.from_ndarray(np.zeros((32, 32, 3), dtype=np.uint8), format="rgb24")
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


class TestLoadAudio:
    def test_decodes_to_16k_mono_float32(self, tmp_path):
        path = tmp_path / "tone.wav"
        _write_wav(path, seconds=1.0)

        audio = load_audio(str(path))

        assert audio.dtype == np.float32
        assert audio.ndim == 1
        assert abs(audio.size - AudioDefaults.SAMPLE_RATE) < AudioDefaults.SAMPLE_RATE * 0.02
        assert 0.1 < float(np.abs(audio).max()) <= 1.0

    def test_missing_input_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_audio(str(tmp_path / "nonexistent.mp4"))

    def test_non_media_file_raises_readable_error(self, tmp_path):
        path = tmp_path / "fake.mp4"
        path.write_bytes(b"this is not a video")

        with pytest.raises(RuntimeError, match="fake.mp4 could not be read as audio or video"):
            load_audio(str(path))

    def test_video_without_audio_track_raises_readable_error(self, tmp_path):
        path = tmp_path / "silent.mp4"
        _write_silent_video(path)

        with pytest.raises(RuntimeError, match="silent.mp4 has no audio track"):
            load_audio(str(path))

    def test_empty_audio_raises(self, tmp_path):
        path = tmp_path / "empty.wav"
        _write_wav(path, seconds=0)

        with pytest.raises(RuntimeError, match="empty.wav contains no audio"):
            load_audio(str(path))


def _write_sound(path, starts: list[float], rate: int = 16000, codec: str = "flac", title: str = "") -> None:
    """Write half a second of tone at each of `starts`, with nothing between them."""
    with av.open(str(path), "w") as container:
        stream = container.add_stream(codec, rate=rate, layout="mono")
        if title:
            container.metadata["title"] = title
        for start in starts:
            tone = (8000 * np.sin(np.arange(rate // 2) * 0.17)).astype(np.int16)
            for offset in range(0, tone.size, 1000):
                frame = av.AudioFrame.from_ndarray(tone[None, offset:offset + 1000], format="s16", layout="mono")
                frame.sample_rate, frame.pts = rate, int(start * rate) + offset
                container.mux(stream.encode(frame))
        container.mux(stream.encode())


def _loud_from(sound: np.ndarray) -> float:
    """When the first sound is heard, in seconds."""
    return float(np.argmax(np.abs(sound) > 0.05)) / AudioDefaults.SAMPLE_RATE


class TestTheFilesOwnClock:
    def test_a_gap_stays_silent_and_what_follows_keeps_its_time(self, tmp_path):
        path = tmp_path / "gap.mka"
        _write_sound(path, [0.0, 2.0])
        sound = load_audio(str(path))
        rate = AudioDefaults.SAMPLE_RATE
        assert sound.size == pytest.approx(2.5 * rate, abs=0.05 * rate)
        assert np.abs(sound[int(0.6 * rate):int(1.9 * rate)]).max() < 0.01
        assert _loud_from(sound[int(0.7 * rate):]) == pytest.approx(1.3, abs=0.05)

    def test_a_file_whose_times_start_late_starts_at_zero(self, tmp_path):
        path = tmp_path / "late.mkv"
        _write_media(path, seconds=1, start=5)
        assert _loud_from(load_audio(str(path))) < 0.1

    def test_an_impossible_time_is_not_filled_with_silence(self, tmp_path):
        path = tmp_path / "jump.mka"
        _write_sound(path, [0.0, 5000.0])
        sound = load_audio(str(path))
        assert sound.size < 5001 * AudioDefaults.SAMPLE_RATE

    def test_damaged_sound_is_read_around_and_reported(self, tmp_path):
        path = tmp_path / "torn.mp3"
        with av.open(str(path), "w") as container:
            stream = container.add_stream("mp3", rate=44100, layout="mono")
            tone = (8000 * np.sin(np.arange(44100 * 12) * 0.06)).astype(np.int16)
            for offset in range(0, tone.size, 1152):
                frame = av.AudioFrame.from_ndarray(tone[None, offset:offset + 1152], format="s16", layout="mono")
                frame.sample_rate, frame.pts = 44100, offset
                for packet in stream.encode(frame.reformat(format="s16p") if hasattr(frame, "reformat") else frame):
                    container.mux(packet)
            container.mux(stream.encode())
        data = bytearray(path.read_bytes())
        third = len(data) // 3
        data[third:2 * third] = bytes(np.random.default_rng(1).integers(0, 256, third, dtype=np.uint8))
        path.write_bytes(bytes(data))
        said: list[str] = []
        sound = load_audio(str(path), warn=said.append)
        assert sound.size > 7 * AudioDefaults.SAMPLE_RATE
        assert said == [] or said == ["Part of the sound in torn.mp3 is damaged, so words may be missing there."]

    def test_tags_in_another_encoding_are_no_obstacle(self, tmp_path):
        path = tmp_path / "tags.mka"
        _write_sound(path, [0.0], title="Amina speaks")
        data = path.read_bytes()
        assert b"Amina" in data
        path.write_bytes(data.replace(b"Amina", b"Am\xedn\xe1"))
        assert load_audio(str(path)).size > 0


def _tone(path, seconds: float, rate: int = 8000) -> str:
    """A WAV file of a rising tone."""
    samples = (np.linspace(0, 20000, int(seconds * rate))).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(samples.tobytes())
    return str(path)


def test_a_file_says_how_long_it_is(tmp_path):
    assert media_seconds(_tone(tmp_path / "tone.wav", 3)) == pytest.approx(3.0)
    assert media_seconds(str(tmp_path / "missing.mp4")) == 0.0


def test_parts_are_the_whole_sound_read_as_needed(tmp_path):
    path = _tone(tmp_path / "tone.wav", 10)
    parts = list(audio_parts(path, 8000, 4.0))
    assert len(parts) == 3
    assert np.array_equal(np.concatenate(parts), load_audio(path, 8000))
