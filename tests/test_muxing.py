# test_muxing.py - unit tests for writing the media with its new voice

import wave

import av
import numpy as np
import pytest

from ccgen.core.muxing import TRACK_RATE, NewAudio, output_ext, write_media
from ccgen.utils.callbacks import JobCancelled
from tests.test_task_dub import _write_media

_DEFAULT = av.stream.Disposition.default


@pytest.fixture
def new_audio(tmp_path):
    """One second of a steady new voice."""
    path = tmp_path / "new.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(TRACK_RATE)
        wav.writeframes((np.sin(np.arange(TRACK_RATE) * 0.05) * 8000).astype("<i2").tobytes())
    return str(path)


def _audio(new_audio, **kwargs):
    return NewAudio(new_audio, "Kokoro (es)", "es", **kwargs)


class TestReplace:
    @pytest.mark.parametrize("name", ["in.mp4", "in.mkv", "in.mov"])
    def test_the_video_keeps_its_format_and_has_only_the_new_voice(self, tmp_path, new_audio, name):
        source = tmp_path / name
        _write_media(source)
        out = tmp_path / f"out{output_ext(str(source), True)}"
        write_media(str(source), _audio(new_audio), str(out))
        assert out.suffix == source.suffix
        with av.open(str(out)) as media:
            assert [s.type for s in media.streams] == ["video", "audio"]
            assert media.streams.audio[0].metadata["language"] == "spa"
            frames = sum(1 for _ in media.decode(media.streams.video[0]))
        assert frames == 30

    def test_a_format_that_cannot_be_kept_becomes_mkv(self, tmp_path):
        _write_media(tmp_path / "in.ts")
        assert output_ext(str(tmp_path / "in.ts"), True) == ".mkv"

    @pytest.mark.parametrize("ext", [".m4a", ".mp3", ".flac", ".ogg"])
    def test_an_audio_file_keeps_its_format(self, tmp_path, new_audio, ext):
        _write_media(tmp_path / "in.m4a", video=False)
        out = tmp_path / f"out{ext}"
        write_media(str(tmp_path / "in.m4a"), _audio(new_audio), str(out))
        with av.open(str(out)) as media:
            sound = np.concatenate([f.to_ndarray().astype(np.float32).ravel() for f in media.decode(audio=0)])
        assert np.abs(sound).max() > 0

    def test_the_new_voice_is_what_plays(self, tmp_path, new_audio):
        _write_media(tmp_path / "in.mp4")
        write_media(str(tmp_path / "in.mp4"), _audio(new_audio), str(tmp_path / "out.mp4"))
        with av.open(str(tmp_path / "out.mp4")) as media:
            sound = np.concatenate([f.to_ndarray()[0] for f in media.decode(audio=0)])
        # The source's tone runs for 3 s and the new voice for 1 s, so the rest has to be silent.
        assert np.abs(sound[: TRACK_RATE // 2]).max() > 0.1
        assert np.abs(sound[int(1.5 * TRACK_RATE): int(2.5 * TRACK_RATE)]).max() < 0.01


class TestAdd:
    def test_adds_a_tagged_track_and_keeps_the_originals(self, tmp_path, new_audio):
        _write_media(tmp_path / "in.mp4")
        write_media(str(tmp_path / "in.mp4"), _audio(new_audio, replace=False, make_default=True), str(tmp_path / "out.mkv"))
        with av.open(str(tmp_path / "out.mkv")) as out:
            dub = out.streams.audio[1]
            assert [s.type for s in out.streams] == ["video", "audio", "audio"]
            assert dub.metadata["title"] == "Kokoro (es)" and dub.metadata["language"] == "spa"
            assert dub.disposition & _DEFAULT and not out.streams.audio[0].disposition & _DEFAULT
            samples = sum(frame.samples for frame in out.decode(dub))
        # Padded with silence to the source's length.
        assert abs(samples / TRACK_RATE - 3.0) < 0.1

    def test_the_dub_starts_where_the_source_timestamps_start(self, tmp_path, new_audio):
        # MPEG-TS files start their timestamps well after zero; the dub must start there too.
        _write_media(tmp_path / "in.ts", start=2)
        write_media(str(tmp_path / "in.ts"), _audio(new_audio, replace=False), str(tmp_path / "out.mkv"))
        with av.open(str(tmp_path / "in.ts")) as source:
            assert source.start_time / av.time_base > 1.5
        with av.open(str(tmp_path / "out.mkv")) as out:
            first, original = (
                next(p for p in out.demux(stream) if p.pts is not None)
                for stream in (out.streams.audio[1], out.streams.audio[0])
            )
            assert abs(float(first.pts * first.time_base) - float(original.pts * original.time_base)) < 0.1

    def test_an_audio_file_becomes_matroska_audio(self, tmp_path):
        _write_media(tmp_path / "in.m4a", video=False)
        assert output_ext(str(tmp_path / "in.m4a"), False) == ".mka"


@pytest.mark.parametrize("name", ["in.mp4", "in.m4a"])
def test_writing_tells_how_far_it_is(tmp_path, new_audio, name):
    _write_media(tmp_path / name, video=name.endswith(".mp4"))
    seen: list = []
    write_media(str(tmp_path / name), _audio(new_audio), str(tmp_path / f"out{name[2:]}"),
                progress=lambda done, total: seen.append(done / total))
    assert seen == sorted(set(seen)) and len(seen) > 20 and seen[-1] == 1.0


def test_cancel_leaves_no_output(tmp_path, new_audio):
    _write_media(tmp_path / "in.mp4")
    with pytest.raises(JobCancelled):
        write_media(str(tmp_path / "in.mp4"), _audio(new_audio), str(tmp_path / "out.mp4"), cancelled=lambda: True)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["in.mp4", "new.wav"]
