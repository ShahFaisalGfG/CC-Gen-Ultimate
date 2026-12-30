# test_task_studio.py - unit tests for projects: saving, continuing, and applying edits

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import av
import numpy as np
import pytest

from ccgen.config import licences
from ccgen.config.profiles import whisper_model
from ccgen.core import jobs
from ccgen.core.projects import Line, ProjectStore, cues_of
from ccgen.core.tasks import studio
from ccgen.core.tasks.registry import create_task
from ccgen.core.tasks.base import Track
from ccgen.core.tasks.configs import StudioConfig
from ccgen.core.voice_library import VoiceLibrary
from tests.test_task_dub import FakeCloner, FakeEngine, FakeSeparator, _cue, _write_media

_SPOKEN = [_cue(0, 0.0, 1.0, "one."), _cue(1, 1.0, 2.0, "two."), _cue(2, 2.0, 3.0, "three.")]


class _World:
    """Every model a project uses, faked and counted."""

    def __init__(self, tmp_path):
        self.store = ProjectStore(str(tmp_path / "projects"))
        self.tmp_path = tmp_path
        self.speaker = FakeEngine()
        self.listened = 0
        self.translated: list[str] = []
        self.messages: list = []
        self.cues = [dict(cue, language="en") for cue in _SPOKEN]

    def transcribe(self, *args, **kwargs):
        self.listened += 1
        return Track([dict(cue) for cue in self.cues], "en")

    def translate_segments(self, segments, status, progress, on_unit):
        made = []
        for s in segments:
            self.translated.append(s["text"])
            made.append({"id": s["id"], "start": s["start"], "end": s["end"], "original": s["text"],
                         "translated": f"es {s['text']}", "language": "es"})
            on_unit(made[-1])
        return made

    def project(self, goal, **options):
        source = self.tmp_path / "movie.mp4"
        if not source.exists():
            _write_media(source)
        chosen = {**jobs.studio_options({}), "target_language": "es", "mode": "kokoro", "background": "remove", **options}
        return self.store.create(str(source), goal, chosen)

    def run(self, project, prepare=None):
        translator = MagicMock()
        translator.translate_segments.side_effect = self.translate_segments
        meaning = MagicMock()
        with (
            patch("ccgen.core.tasks.studio.create_caption_engine"),
            patch("ccgen.core.tasks.studio.load_audio", return_value=np.zeros(16000, np.float32)),
            patch("ccgen.core.tasks.studio.transcribe", side_effect=self.transcribe),
            patch("ccgen.core.tasks.studio.create_translator", return_value=(translator, meaning)),
            patch("ccgen.core.tasks.translate._report_doubtful"),
            patch("ccgen.core.tasks.dubber.create_engine", return_value=self.speaker),
            patch("ccgen.core.tasks.dubber.LineChecker", return_value=MagicMock(score=lambda *a: 0.0)),
            patch("ccgen.core.tasks.dubber.separation.create_separator", return_value=FakeSeparator()),
            patch("ccgen.engines.speech.speaker_vectors.speaker_vector", return_value=np.array([1.0, 0.0])),
        ):
            self.speaker.calls.clear()
            self.translated.clear()
            self.messages.clear()
            task = create_task(StudioConfig(input_path=project.source, project=project.id, store=self.store.folder))
            if prepare:
                prepare(task)
            result = task.run(self.messages.append)
        return result, self.store.load(project.id)

    def spoken(self):
        return [call[0] for call in self.speaker.calls]


@pytest.fixture
def world(tmp_path):
    return _World(tmp_path)


class TestGoals:
    def test_captions(self, world):
        result, project = world.run(world.project("captions"))
        assert result.success, result.error
        assert [p.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for p in result.output_files] == ["movie.srt"]
        assert (project.status, project.language, project.line_count) == ("done", "en", 3)

    def test_translate(self, world):
        result, project = world.run(world.project("translate"))
        assert result.success, result.error
        text = open(result.output_files[0], encoding="utf-8").read()
        assert result.output_files[0].endswith("movie_es.srt") and "es one." in text

    def test_dub_replaces_the_voice(self, world):
        result, project = world.run(world.project("dub"))
        assert result.success, result.error
        assert world.spoken() == ["es one.", "es two.", "es three."]
        assert result.output_files[0].endswith("movie_dub_es.mp4")
        with av.open(result.output_files[0]) as media:
            assert [s.type for s in media.streams] == ["video", "audio"]

    def test_change_voice_speaks_the_original_words(self, world):
        result, _ = world.run(world.project("voice", voice="kokoro:af_heart"))
        assert result.success, result.error
        assert world.spoken() == ["one.", "two.", "three."] and world.translated == []

    def test_a_dub_into_the_spoken_language_is_not_translated(self, world):
        result, _ = world.run(world.project("dub", target_language="en"))
        assert result.success and world.spoken() == ["one.", "two.", "three."] and world.translated == []

    def test_a_subtitle_file_is_used_instead_of_listening(self, world):
        text = world.tmp_path / "movie_en.srt"
        text.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
        result, _ = world.run(world.project("dub", text_path=str(text)))
        assert result.success, result.error
        assert world.listened == 0 and world.spoken() == ["es hello"]

    def test_no_speech_is_said_plainly(self, world):
        world.cues = []
        result, project = world.run(world.project("dub"))
        assert not result.success and "No speech was found" in result.error
        assert project.status == "failed" and project.error == result.error


class TestContinuing:
    def test_a_finished_project_does_nothing_twice(self, world):
        project = world.project("dub")
        world.run(project)
        result, _ = world.run(project)
        assert result.success and (world.listened, world.translated, world.spoken()) == (1, [], [])

    def test_a_stopped_dub_continues_with_the_next_line(self, world):
        project = world.project("dub")
        say = world.speaker.synthesize

        def stop_after_two(task):
            def synthesize(text, speed=1.0, speaker=0):
                if len(world.speaker.calls) == 2:
                    task.cancel()
                return say(text, speed, speaker)
            world.speaker.synthesize = synthesize

        result, saved = world.run(project, prepare=stop_after_two)
        assert result.cancelled and saved.status == "stopped"
        world.speaker.synthesize = say
        result, saved = world.run(project)
        assert result.success and saved.status == "done"
        assert world.listened == 1 and world.translated == [] and len(world.spoken()) < 3

    def test_progress_follows_the_work_that_is_left(self, world):
        def watch(seen):
            def prepare(task):
                enter = task.enter_stage
                task.enter_stage = lambda stage: (enter(stage), seen.append((stage, *task.span)))
            return prepare

        project = world.project("dub", mode="omnivoice", voice="original", background="keep")
        first: list = []
        world.run(project, prepare=watch(first))
        assert [stage for stage, _, _ in first] == [
            "transcribe", "translate", "load", "speakers", "speak", "separate", "write"]
        shares = {stage: share for stage, _, share in first}
        assert shares["speak"] > shares["separate"] > 10 * shares["write"]
        assert [start for _, start, _ in first] == sorted(start for _, start, _ in first)

        lines = world.store.lines(project.id)
        lines[1].take += 1
        world.store.save_lines(project, lines)
        again: list = []
        world.run(world.store.load(project.id), prepare=watch(again))
        starts = {stage: start for stage, start, _ in again}
        assert starts["transcribe"] == starts["translate"] == starts["load"] == 0.0
        assert starts["write"] < 1.0

    def test_a_run_that_stops_for_the_check_ends_with_the_text(self, world):
        project = world.project("dub", review=True)
        config = StudioConfig(input_path=project.source, project=project.id, store=world.store.folder)
        assert create_task(config).stages == ["transcribe", "translate"]
        project.text_checked = True
        world.store.save(project)
        assert create_task(config).stages[-1] == "write"

    def test_a_crash_in_the_middle_is_recognised(self, world):
        project = world.project("dub")
        project.status = "running"
        world.store.save(project)
        assert [p.id for p in world.store.recover()] == [project.id]
        assert world.store.load(project.id).status == "stopped"

    def test_a_run_waits_for_the_one_before_it_to_end(self, world, monkeypatch):
        project = world.project("captions")
        monkeypatch.setattr(studio, "_LET_GO_S", 0.3)
        with world.store.claim(project.id):
            result = world.run(project)[0]
            assert not result.success and result.error.startswith("This project is running in another window")
        monkeypatch.setattr(studio, "_LET_GO_S", 30.0)
        with ThreadPoolExecutor() as pool:
            with world.store.claim(project.id):
                waiting = pool.submit(world.run, project)
                with pytest.raises(TimeoutError):
                    waiting.result(0.5)
            assert waiting.result(30)[0].success

    def test_a_run_goes_on_from_what_the_one_before_it_saved(self, world):
        project = world.project("captions")
        result, _ = world.run(project, prepare=lambda _task: world.run(project))
        assert result.success and world.listened == 1

    def test_a_project_deleted_before_its_run_says_so(self, world):
        project = world.project("captions")
        task = create_task(StudioConfig(input_path=project.source, project=project.id, store=world.store.folder))
        world.store.remove(project.id)
        result = task.run()
        assert not result.success and "isn't on this PC any more" in result.error

    def test_a_run_that_just_ended_is_not_called_stopped(self, world, monkeypatch):
        project = world.project("dub")
        project.status = "running"
        world.store.save(project)

        def in_use(_store, project_id):
            ended = world.store.load(project_id)
            ended.status = "done"
            world.store.save(ended)
            return False

        monkeypatch.setattr(ProjectStore, "in_use", in_use)
        assert world.store.recover() == [] and world.store.load(project.id).status == "done"

    def test_the_rest_of_the_queue_keeps_its_order(self, world):
        first, second, done, third = (world.project("dub") for _ in range(4))
        for project, status in ((first, "stopped"), (second, "queued"), (done, "done"), (third, "queued")):
            project.status = status
            world.store.save(project)
        world.store.save_queue([third.id, first.id, done.id, second.id, "gone"])
        assert [p.id for p in world.store.recover()] == [third.id, first.id, second.id]
        assert {world.store.load(p.id).status for p in (first, second, third)} == {"stopped"}

    def test_half_written_files_of_a_crash_are_deleted(self, world):
        project = world.project("dub")
        project.status = "running"
        world.store.save(project)
        folder = world.tmp_path / "projects" / project.id
        (folder / "lines").mkdir(exist_ok=True)
        for name in (".ccgen-a.flac", "lines/.ccgen-b.json", "lines/kept.flac"):
            (folder / name).write_bytes(b"x")
        world.store.recover()
        assert [p.name for p in folder.rglob("*") if p.name.startswith(".")] == []
        assert (folder / "lines" / "kept.flac").exists()

    def test_an_edited_line_is_the_only_one_spoken_again(self, world):
        project = world.project("dub")
        world.run(project)
        lines = world.store.lines(project.id)
        lines[1].result, lines[1].edited = "otra cosa.", True
        world.store.save_lines(project, lines)
        result, _ = world.run(project)
        assert result.success and world.spoken() == ["otra cosa."] and world.translated == []
        assert "Speaking 1 of 3 lines..." in world.messages

    def test_say_it_again(self, world):
        project = world.project("dub")
        world.run(project)
        lines = world.store.lines(project.id)
        lines[2].take += 1
        world.store.save_lines(project, lines)
        assert world.run(project)[0].success and world.spoken() == ["es three."]

    def test_an_edited_original_is_translated_again_alone(self, world):
        project = world.project("dub")
        world.run(project)
        lines = world.store.lines(project.id)
        lines[0].text = "first."
        world.store.save_lines(project, lines)
        assert world.run(project)[0].success
        assert world.translated == ["first."] and world.spoken() == ["es first."]

    def test_a_new_run_replaces_its_own_file(self, world):
        project = world.project("dub")
        first, _ = world.run(project)
        again, _ = world.run(project)
        assert again.output_files == first.output_files

    def test_the_background_is_separated_once(self, world):
        project = world.project("dub", background="keep")
        FakeSeparator.runs = 0
        world.run(project)
        world.run(project)
        assert FakeSeparator.runs == 1


class TestEdits:
    """What the user wrote, named, and chose survives a new run while it still fits."""

    def _edit(self, world, project, **options):
        saved, lines = world.store.load(project.id), world.store.lines(project.id)
        lines[1].set_result("otra cosa.")
        world.store.save_lines(saved, lines)
        saved.options.update(options)
        world.store.save(saved)

    def test_an_edited_line_stays_when_another_line_is_translated_again(self, world):
        project = world.project("dub")
        world.run(project)
        self._edit(world, project)
        lines = world.store.lines(project.id)
        lines[0].set_text("first.")
        world.store.save_lines(project, lines)
        result, _ = world.run(project)
        assert world.spoken() == ["es first.", "otra cosa."] and result.warnings == []

    def test_another_language_makes_edited_lines_again_and_says_so(self, world):
        project = world.project("dub")
        world.run(project)
        self._edit(world, project, target_language="fr")
        result, saved = world.run(project)
        assert world.spoken() == ["es one.", "es two.", "es three."] and saved.result_language == "fr"
        assert any("1 line you had changed got new text" in note for note in result.warnings)

    def test_speakers_keep_their_names_when_they_are_heard_in_another_order(self, world, monkeypatch):
        heard = [[0, 1, 0], [0, 1, 1]]
        monkeypatch.setattr("ccgen.core.tasks.dubber.assign_speakers", lambda *args: heard.pop(0))
        project = world.project("dub")
        _, saved = world.run(project)
        saved.speakers[1].name = "Amina"
        saved.options["max_speakers"] = 3
        world.store.save(saved)
        lines = world.store.lines(project.id)
        lines[2].set_speaker(1)
        lines[0].set_speaker(1)
        world.store.save_lines(saved, lines)
        _, saved = world.run(project)
        assert [line.speaker for line in world.store.lines(project.id)] == [1, 1, 1]
        assert [(s.id, s.name) for s in saved.speakers] == [(1, "Amina")]

    @pytest.mark.parametrize("heard, known, numbers", [
        ([(0, 1), (1, 0), (1, 0)], {0, 1}, {0: 1, 1: 0}),
        ([(0, 0), (1, 0), (0, 0)], {0}, {0: 0, 1: 1}),
        ([(0, 2), (1, 5)], {2}, {0: 2, 1: 5}),
    ])
    def test_a_speaker_is_who_said_most_of_their_lines(self, heard, known, numbers):
        assert studio._same_speakers(heard, known) == numbers

    def test_one_voice_speaks_when_speakers_cannot_be_told_apart_for_now(self, world):
        def offline(*args):
            raise ConnectionError("no network")

        project = world.project("dub")
        with patch("ccgen.core.tasks.dubber.assign_speakers", side_effect=offline):
            result, saved = world.run(project)
        assert result.success and any("one voice speaks every line" in note for note in result.warnings)
        with patch("ccgen.core.tasks.dubber.assign_speakers", return_value=[0, 1, 0]):
            _, saved = world.run(project)  # they are looked for again
        assert [s.id for s in saved.speakers] == [0, 1]

    def test_a_note_names_the_line_the_user_sees(self, world):
        project = world.project("dub")
        world.run(project)
        lines = world.store.lines(project.id)
        lines[1].set_result("")
        lines[2].set_result("x" * 60 + ".")
        world.store.save_lines(project, lines)
        result, _ = world.run(project)
        assert any("(subtitle 3)" in note for note in result.warnings)


class TestFiles:
    @pytest.mark.parametrize("default", [True, False])
    def test_a_second_track_plays_first_only_when_it_should(self, world, default):
        result, _ = world.run(world.project("dub", audio="track", default_track=default))
        with av.open(result.output_files[0]) as media:
            old, new = media.streams.audio
            assert bool(new.disposition & av.stream.Disposition.default) is default

    def test_an_mkv_made_instead_does_not_replace_another_file(self, world):
        from ccgen.core.muxing import write_media

        other = world.tmp_path / "movie_dub_es.mkv"
        other.write_bytes(b"somebody else's")

        def refuse_mp4(source, audio, final, *rest):
            if final.endswith(".mp4"):
                raise av.error.InvalidDataError(1, "can't hold it")
            return write_media(source, audio, final, *rest)

        with patch("ccgen.core.tasks.dubber.write_media", side_effect=refuse_mp4):
            result, _ = world.run(world.project("dub", existing="skip"))
        assert result.output_files[0].endswith("movie_dub_es (2).mkv") and other.read_bytes() == b"somebody else's"
        assert "This video can't be saved as MP4, so it was saved as MKV." in result.warnings


class TestScripts:
    def _run(self, world, text, **options):
        source = world.tmp_path / "song_ur.srt"
        source.write_text(f"1\n00:00:00,000 --> 00:00:01,000\n{text}\n", encoding="utf-8")
        chosen = {**jobs.studio_options({}), "transliteration_engine": "rule", **options}
        project = world.store.create(str(source), "transliterate", chosen)
        return create_task(StudioConfig(input_path=str(source), project=project.id, store=world.store.folder)).run()

    def test_text_already_in_the_chosen_script_is_said(self, world):
        result = self._run(world, "mera naam", target_script="roman")
        assert not result.success and "already written in" in result.error

    def test_the_script_is_told_from_the_letters(self, world):
        result = self._run(world, "\u0645\u06cc\u0631\u0627 \u0646\u0627\u0645", target_script="roman")
        assert result.success, result.error
        assert result.output_files[0].endswith("song_tr_ur_roman.srt")


class TestReview:
    def test_the_text_can_be_checked_before_it_is_spoken(self, world):
        project = world.project("dub", review=True)
        result, saved = world.run(project)
        assert result.success and saved.status == "review" and world.spoken() == []
        assert world.run(project)[1].status == "review"  # only the user's own go-ahead counts
        saved.accept_text()
        world.store.save(saved)
        result, saved = world.run(project)
        assert saved.status == "done" and len(world.spoken()) == 3

    def test_a_dub_stopped_after_the_check_goes_on_speaking(self, world):
        project = world.project("dub", review=True)
        _, saved = world.run(project)
        saved.accept_text()
        world.store.save(saved)
        say = world.speaker.synthesize

        def stop_at_once(task):
            world.speaker.synthesize = lambda *args: (task.cancel(), say(*args))[1]

        assert world.run(project, prepare=stop_at_once)[1].status == "stopped"
        world.speaker.synthesize = say
        saved = world.store.load(project.id)
        saved.accept_text()  # Continue says the same as Start; a stopped project has nothing to accept
        assert world.run(project)[1].status == "done"


class TestVoices:
    def test_a_saved_voice_speaks_in_two_projects(self, world, monkeypatch):
        library = VoiceLibrary(str(world.tmp_path / "voices"))
        audio = np.sin(np.arange(4 * 24000) * 0.05) * 0.3
        voice = library.save("Amina", audio, 24000, [{"word": " hi", "start": 0.1, "end": 0.5}], "es", "file", True)
        monkeypatch.setattr("ccgen.core.voice_library.saved_voices_dir", lambda: library.folder)
        world.speaker = FakeCloner()
        for _ in range(2):
            result, _ = world.run(world.project("dub", mode="omnivoice", voice=voice.key, existing="keep_both"))
            assert result.success, result.error
            assert [w["word"] for w in world.speaker.references[0][0].words] == [" hi"]

    def test_a_voice_that_is_gone_is_reported_before_anything_is_spoken(self, world, monkeypatch):
        monkeypatch.setattr("ccgen.core.voice_library.saved_voices_dir", lambda: str(world.tmp_path / "none"))
        result, _ = world.run(world.project("dub", mode="omnivoice", voice="library:0123456789ab"))
        assert "saved voice isn't on this PC" in result.error


class TestStore:
    def test_only_a_projects_own_id_opens_a_folder(self, world):
        for name in ("..", "../../x", "", "ABCDEF012345"):
            with pytest.raises(ValueError):
                world.store.path(name)

    def test_remove_keeps_the_source(self, world):
        project = world.project("captions")
        world.store.remove(project.id)
        assert world.store.projects() == [] and (world.tmp_path / "movie.mp4").exists()

    def test_a_damaged_project_is_left_out_of_the_list(self, world):
        project = world.project("captions")
        open(world.store.path(project.id, "project.json"), "w").write("{")
        assert world.store.projects() == []


def test_a_line_its_translation_left_empty_extends_the_one_before():
    lines = [Line(0, 0, 1, "a", "whole"), Line(1, 1, 2, "b", ""), Line(2, 2, 3, "c", "", edited=True)]
    assert [(c["text"], c["end"]) for c in cues_of(lines, "es", result=True)] == [("whole", 2)]


class TestJobs:
    def test_the_job_names_its_project(self, world):
        project = world.project("dub")
        assert jobs.studio_job(project) == {"task": "studio", "input_path": project.source, "project": project.id}

    def test_a_project_takes_new_settings_but_keeps_its_text(self, world):
        project = world.project("dub", mode="auto")
        settings = {"model": {"name": "large-v3"}, "performance": {"profile": "light"}, "dubbing": {"max_speedup": 1.8}}
        assert jobs.settings_changes(project, {}) == {}
        project.stages["text"] = "made"
        listened_with = whisper_model(project.options["model_name"], project.options["profile"])
        assert jobs.use_settings(project, settings) and project.changed
        assert (project.options["profile"], project.options["max_speedup"]) == ("light", 1.8)
        assert whisper_model(project.options["model_name"], "light") == listened_with
        assert not jobs.use_settings(project, settings)

    @pytest.mark.parametrize("voice, models", [
        ("kokoro:af_heart", []), ("original", ["omnivoice"]), ("library:0123456789ab", ["omnivoice"]),
    ])
    def test_a_licence_is_only_needed_for_the_voice_in_use(self, voice, models):
        options = {**jobs.studio_options({}), "voice": voice, "mode": "kokoro", "spoken_language": "en"}
        used = jobs.studio_models("voice", options)
        assert [m for m in used if m in licences.TERMS] == models

    def test_a_speakers_own_voice_counts_too(self):
        options = {**jobs.studio_options({}), "voice": "kokoro:af_heart"}
        assert jobs.studio_models("voice", options, voices=["original"]) == ["kokoro", "omnivoice"]
