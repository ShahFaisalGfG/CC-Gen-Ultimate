# cli_studio.py - the voices and projects commands of `ccgen` (see ccgen/cli.py)
#
# They work on what the app's Home, Project, and Voices pages show: the same saved voices and the
# same projects, with the same rules for edits (ccgen/core/projects.py, ccgen/core/jobs.py). A project
# keeps every finished piece, so running it again continues a stopped run or redoes only what an edit
# changed. Listing and editing load no engine; the commands that run one import ccgen/cli_tasks.py,
# which takes seconds.

from __future__ import annotations

import argparse
import os
from dataclasses import asdict
from typing import Any, Optional

from ccgen.cli import EXIT_FAILED, EXIT_OK, Console, UsageError, chosen_options, speech_settings
from ccgen.config import licences
from ccgen.config.capabilities import language_name, scheme_name
from ccgen.config.defaults import DubbingDefaults, LanguageOptions, TransliterationDefaults
from ccgen.config.voices import ENGINE_LABELS, USE_LABELS, stock_voices, voice_by_key
from ccgen.core import jobs
from ccgen.core.errors import describe
from ccgen.core.projects import (
    GOAL_CAPTIONS,
    GOAL_DUB,
    GOAL_TRANSLATE,
    GOAL_TRANSLITERATE,
    IN_USE,
    STATUS_REVIEW,
    Line,
    Project,
    ProjectStore,
)
from ccgen.core.voice_file import VOICE_EXT
from ccgen.core.voice_library import LIBRARY_PREFIX, SavedVoice, VoiceLibrary
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.helpers import plural

_AUTOMATIC_VOICES = (DubbingDefaults.VOICE_AUTO, DubbingDefaults.VOICE_ORIGINAL, DubbingDefaults.VOICE_STOCK)


def voice_choice(text: str) -> str:
    """The voice an option names: an automatic choice, a stock voice's key, or a saved voice by its
    name or key. Raises UsageError when there is no such voice."""
    if text in _AUTOMATIC_VOICES or voice_by_key(text) is not None:
        return text
    try:
        return VoiceLibrary().get(text).key
    except ValueError as error:
        raise UsageError(f"There's no voice called {text}. `ccgen voices list` shows the voices.") from error


def outside_voice(name: str) -> SavedVoice:
    """A saved voice for use outside the app. Raises UsageError without its owner's spoken consent."""
    try:
        return VoiceLibrary().for_outside(name)
    except ValueError as error:
        raise UsageError(f"{error} `ccgen voices consent VOICE` shows the sentence, and in the app Voices > My voices > "
                         "Export records it.") from error


# ── Voices ────────────────────────────────────────────────────────────────────


def run_voices(args: argparse.Namespace, _settings: dict[str, Any], console: Console) -> int:
    """List, hear, save, export, import, rename, or delete voices and record consent, as the Voices page does."""
    action = args.voices_action
    try:
        if action == "list":
            return _list_voices(args, console)
        if action == "sample":
            return _sample_voice(args, console)
        if action == "save":
            return _save_voice(args, console)
        library = VoiceLibrary()
        if action == "consent":
            return _consent(args, library, console)
        if action == "rename":
            voice = library.rename(args.voice, args.name)
            console.result({"ok": True, "key": voice.key, "name": voice.name}, f"{voice.name} ({voice.key})")
            return EXIT_OK
        if action == "export":
            return _export_voice(args, library, console)
        if action == "import":
            return _import_voices(args, library, console)
        # Every voice is looked up before the first one is deleted, so a wrong name deletes nothing.
        found = [library.get(name) for name in args.voices]
        for voice in found:
            library.remove(voice.key)
    except ValueError as error:
        raise UsageError(str(error)) from error
    except OSError as error:
        raise UsageError(f"The saved voices can't be changed: {error}") from error
    console.result({"ok": True, "deleted": [v.key for v in found]}, "\n".join(f"Deleted {v.name}" for v in found))
    return EXIT_OK


def _list_voices(args: argparse.Namespace, console: Console) -> int:
    library = VoiceLibrary()
    saved = [
        {"key": v.key, "name": v.name, "language": v.language, "seconds": v.seconds, "text": v.text,
         "fingerprint": library.fingerprint(v), "consent": bool(v.consent)}
        for v in library.voices()
    ]
    stock = [] if args.saved else [
        {"key": v.key, "name": v.name, "language": v.language, "detail": v.detail, "engine": v.engine, "use": v.use}
        for v in stock_voices(args.language)
    ]
    lines = [f"{v['key']:<34} {v['name']} (saved, {language_name(v['language'])}, {v['seconds']:g} s)" for v in saved]
    lines += [f"{v['key']:<34} {v['name']}, {v['detail']} ({ENGINE_LABELS[v['engine']]}, {USE_LABELS[v['use']]})"
              for v in stock]
    console.result({"saved": saved, "stock": stock}, "\n".join(lines) or "No voices match.")
    return EXIT_OK


def _sample_voice(args: argparse.Namespace, console: Console) -> int:
    """Name the recording of a voice; a stock voice speaks its sentence first."""
    voice = voice_choice(args.voice)
    if voice in _AUTOMATIC_VOICES:
        raise UsageError("Name one voice. `ccgen voices list` shows them.")
    if voice.startswith(LIBRARY_PREFIX):
        library = VoiceLibrary()
        path = library.sample_path(library.get(voice))
        console.result({"ok": True, "key": voice, "path": path}, path)
        return EXIT_OK
    from ccgen import cli_tasks

    body = {"task": "voice_sample", "input_path": voice, "voice": voice, "folder": voice_samples_dir()}
    return cli_tasks.run_bodies(args, "voices", [body], console)


def _save_voice(args: argparse.Namespace, console: Console) -> int:
    """Save a voice from a recording, or from a speaker of a project."""
    if not args.permission:
        raise UsageError("Ask the user whether this person agreed to their voice being used. If they did, run the "
                         "command again with --permission.")
    if bool(args.recording) == bool(args.project):
        raise UsageError("Name a recording, or a project with --project and --speaker.")
    body: dict[str, Any] = {"task": "save_voice", "name": args.name, "permission": True}
    if args.project:
        project = _load(ProjectStore(), args.project)
        body |= {"input_path": project.source, "source": "project", "project": project.id, "speaker": args.speaker - 1}
    else:
        body |= {"input_path": os.path.abspath(args.recording), "source": "file"}
    from ccgen import cli_tasks

    known = {v.id for v in VoiceLibrary().voices()}

    def saved() -> None:
        for voice in VoiceLibrary().voices():
            if voice.id not in known:
                console.note("voice", f"Saved {voice.name} ({voice.key})", key=voice.key, name=voice.name,
                             language=voice.language)

    return cli_tasks.run_bodies(args, "voices", [body], console, saved)


def _consent(args: argparse.Namespace, library: VoiceLibrary, console: Console) -> int:
    """Show the sentence of consent, or check a recording of it."""
    voice = library.get(args.voice)
    if args.recording and args.language:
        raise UsageError("--language chooses the sentence to read. Leave it out with --recording.")
    if args.recording is None:
        question = library.consent_question(voice.key, args.language or "")
        console.result({"ok": True, "key": voice.key, "name": voice.name, "consent": bool(voice.consent),
                        "language": question.language, "text": question.text, "roman": question.roman},
                       "\n".join(filter(None, [question.text, question.roman])))
        return EXIT_OK
    from ccgen import cli_tasks

    path = os.path.abspath(args.recording)

    def heard() -> None:
        if library.get(voice.key).consent.get("given") != voice.consent.get("given"):
            console.note("consent", f"{voice.name} can now be used outside CC-Gen-Ultimate.", key=voice.key, name=voice.name)

    return cli_tasks.run_bodies(args, "voices", [{"task": "check_consent", "input_path": path, "voice": voice.key}],
                                console, heard)


def _export_voice(args: argparse.Namespace, library: VoiceLibrary, console: Console) -> int:
    """Write one voice to a file."""
    path = os.path.abspath(args.out)
    if not path.lower().endswith(VOICE_EXT):
        path += VOICE_EXT
    voice = outside_voice(args.voice)
    if os.path.exists(path) and not args.replace:
        raise UsageError(f"{path} is already there. Use --replace to write over it.")
    library.export(voice.key, path)
    note = licences.non_commercial_note(voice.engines)
    console.result({"ok": True, "key": voice.key, "name": voice.name, "path": path, "engines": voice.engines, "note": note},
                   "\n".join(filter(None, [path, note])))
    return EXIT_OK


def _import_voices(args: argparse.Namespace, library: VoiceLibrary, console: Console) -> int:
    """Add the voice of every file; one that can't be used doesn't stop the others."""
    added, failed = [], []
    for file in args.files:
        path = os.path.abspath(file)
        try:
            voice = library.add_file(path)
            added.append({"key": voice.key, "name": voice.name, "language": voice.language, "path": path})
        except (OSError, ValueError) as error:
            failed.append({"path": path, "error": describe(error, path).message})
    lines = [f"Added {row['name']} ({row['key']})" for row in added] + [row["error"] for row in failed]
    console.result({"ok": not failed, "added": added, "failed": failed}, "\n".join(lines))
    return EXIT_FAILED if failed else EXIT_OK


# ── Projects ──────────────────────────────────────────────────────────────────


def run_projects(args: argparse.Namespace, settings: dict[str, Any], console: Console) -> int:
    """List, show, make, run, edit, export, or delete projects, as the app's pages do."""
    store = ProjectStore()
    action = args.projects_action
    if action == "list":
        rows = [_summary(p) for p in store.projects()]
        console.result({"projects": rows}, "\n".join(_row_text(r) for r in rows) or "There are no projects.")
        return EXIT_OK
    if action == "new":
        return _new_projects(args, settings, console, store)
    if action == "run":
        return _run(args, settings, console, store, [_load(store, i) for i in args.ids])
    if action == "delete":
        projects = [_free(store, _load(store, i)) for i in args.ids]
        try:
            for project in projects:
                store.remove(project.id)
        except OSError as error:
            raise UsageError(f"The project couldn't be deleted: {error}") from error
        console.result({"ok": True, "deleted": [p.id for p in projects]},
                       "\n".join(f"Deleted {p.name}" for p in projects))
        return EXIT_OK
    project = _load(store, args.id)
    lines = _lines(store, project)
    if action == "show":
        _show(project, lines, console)
        return EXIT_OK
    if action == "export":
        return _export(args, project, lines, console)
    return _edit(args, settings, _free(store, project), lines, console, store)


def _new_projects(args: argparse.Namespace, settings: dict[str, Any], console: Console, store: ProjectStore) -> int:
    """Make a project of every file and, unless told otherwise, run them."""
    files, unusable = jobs.expand_inputs(args.inputs, jobs.TASK_EXTS["dub"], console.say)
    for path in unusable:
        reason = "It isn't a video, audio, or subtitle file." if os.path.exists(path) else "It isn't there."
        console.note("skipped", f"Skipped {os.path.basename(path)}: {reason}", input=path, reason=reason)
    if not files:
        raise UsageError(f"There's no {jobs.TASK_NOUNS['dub']} to work on in {', '.join(args.inputs)}.")
    media, texts, alone = jobs.pair_for_dub(files)
    if args.subtitle:
        if len(media) != 1 or alone:
            raise UsageError("--subtitle goes with one video or audio file.")
        texts = {media[0]: os.path.abspath(args.subtitle)}
    if args.goal not in jobs.studio_goals(True, bool(alone)):
        raise UsageError(f"{os.path.basename(alone[0])} has no sound, so its goal can't be {args.goal}.")
    options = jobs.studio_options(speech_settings(args, settings))
    options.update(_given_options(args, args.goal))
    wanted = [(path, {**options, "text_path": "" if args.goal == GOAL_CAPTIONS else texts.get(path, "")})
              for path in media] + [(path, dict(options)) for path in alone]
    for path, chosen in wanted:
        text = path if path in alone else chosen["text_path"]
        _refuse(jobs.studio_problem(args.goal, chosen, [text]))
    projects = []
    for path, chosen in wanted:
        try:
            project = store.create(path, args.goal, chosen, args.name or "")
        except OSError as error:
            raise UsageError(f"The project couldn't be saved: {error}") from error
        console.note("project", f"Project {project.id}: {project.name}", id=project.id, name=project.name, input=path)
        projects.append(project)
    if args.no_run:
        console.note("done", f"{plural(len(projects), 'project')} made. `ccgen projects run ID` runs one.",
                     ok=True, exit_code=EXIT_OK, message=f"{plural(len(projects), 'project')} made.")
        return EXIT_OK
    return _run(args, settings, console, store, projects)


def _run(
    args: argparse.Namespace, settings: dict[str, Any], console: Console, store: ProjectStore, projects: list[Project],
) -> int:
    """Start, continue, or update projects, one after another."""
    from ccgen import cli_tasks

    settings = cli_tasks.accept_terms(args.accept_terms, settings, console)
    for project in projects:
        _free(store, project).accept_text()
        voices = [s.voice for s in project.speakers]
        languages = (project.language,) if project.language else ()
        cli_tasks.refuse_licence(
            licences.pending(settings, jobs.studio_models(project.goal, project.options, voices, languages)))
        _refuse(jobs.studio_problem(project.goal, project.options, [str(project.options.get("text_path") or "")], voices)
                if not project.language else "")
        if not os.path.isfile(project.source):
            raise UsageError(f"{project.source} isn't there any more. Put it back to run {project.name}.")
    for project in projects:
        _save(store, project)
    bodies = [jobs.studio_job(project) for project in projects]

    def waiting() -> None:
        for project in projects:
            if _load(store, project.id).status == STATUS_REVIEW:
                message = (f"Check the text with `ccgen projects show {project.id}`, then speak it with "
                           f"`ccgen projects run {project.id}`.")
                console.note("review", f"{project.name}: {message}", id=project.id, name=project.name, message=message)

    return cli_tasks.run_bodies(args, "projects", bodies, console, waiting)


def _edit(
    args: argparse.Namespace, settings: dict[str, Any], project: Project, lines: list[Line], console: Console,
    store: ProjectStore,
) -> int:
    """Change a line, a speaker, or the project's options for its next run."""
    given = _given_options(args, project.goal)
    if args.line is not None or args.speaker is not None:
        # A speaker's own voice comes as --voice too.
        extra = set(given) - ({"voice"} if args.line is None else set())
        if extra or args.current_settings:
            raise UsageError("Change a line or a speaker in one command, and the project's options in another.")
    if args.line is not None:
        changed = _edit_line(args, project, lines)
        if changed:
            project.mark_edited()
    elif args.speaker is not None:
        changed = _edit_speaker(args, project)
    else:
        if args.text is not None or args.heard is not None or args.again:
            raise UsageError("Name the line to change with --line N.")
        changed = args.current_settings and jobs.use_settings(project, settings)
        changed |= any([jobs.set_project_option(project, key, value) for key, value in given.items()])
        if changed:
            _refuse(jobs.studio_problem(project.goal, project.options, [], [s.voice for s in project.speakers]))
        if args.name:
            project.name, changed = args.name, True
    _save(store, project, lines if args.line is not None else None)
    text = f"Saved. `ccgen projects run {project.id}` applies it." if project.changed else "Saved."
    console.result({"ok": True, "id": project.id, "edited": changed, "changed": project.changed},
                   text if changed else "Nothing was different.")
    return EXIT_OK


def _edit_line(args: argparse.Namespace, project: Project, lines: list[Line]) -> bool:
    if not 1 <= args.line <= len(lines):
        raise UsageError(f"There is no line {args.line}. {project.name} has {plural(len(lines), 'line')}.")
    line = lines[args.line - 1]
    changed = False
    if args.heard is not None:
        changed |= line.set_text(args.heard)
    if args.text is not None:
        changed |= line.set_result(args.text) if project.has_result_text else line.set_text(args.text)
    if args.speaker is not None:
        changed |= line.set_speaker(_speaker(args, project))
    if args.again:
        line.take, changed = line.take + 1, True
    return changed


def _edit_speaker(args: argparse.Namespace, project: Project) -> bool:
    speaker = next(s for s in project.speakers if s.id == _speaker(args, project))
    before = (speaker.name, speaker.voice)
    if args.name:
        speaker.name = args.name
    if args.voice:
        voice = voice_choice(args.voice)
        speaker.voice = "" if voice == DubbingDefaults.VOICE_AUTO else voice
        _refuse(jobs.studio_problem(project.goal, project.options, [], [speaker.voice]))
        if speaker.voice != before[1]:
            project.mark_edited()
    return before != (speaker.name, speaker.voice)


def _speaker(args: argparse.Namespace, project: Project) -> int:
    """The project's own number for the speaker named with --speaker (which counts from 1)."""
    if not any(s.id == args.speaker - 1 for s in project.speakers):
        raise UsageError(f"There is no speaker {args.speaker}. `ccgen projects show {project.id}` lists the speakers.")
    return args.speaker - 1


def _export(args: argparse.Namespace, project: Project, lines: list[Line], console: Console) -> int:
    """Write a project's lines as subtitle files."""
    from ccgen.core.tasks.outputs import export_subtitles

    if not lines:
        raise UsageError(f"{project.name} has no text yet. Run it first.")
    options = chosen_options(args)
    notes: list[str] = []
    try:
        files = export_subtitles(project, lines, options.get("formats") or project.options["formats"], notes.append,
                                 args.original)
    except OSError as error:
        raise UsageError(f"The subtitles couldn't be saved: {error}") from error
    console.result({"ok": True, "files": files, "warnings": notes}, "\n".join([*files, *notes]))
    return EXIT_OK


def _given_options(args: argparse.Namespace, goal: str) -> dict[str, Any]:
    """The project options named on the command line, as StudioOptions names them."""
    options = chosen_options(args)
    if "output" in options:
        options["audio"] = options.pop("output")
    if args.to:
        codes = {GOAL_TRANSLITERATE: TransliterationDefaults.SCHEMES, GOAL_TRANSLATE: LanguageOptions.TRANSLATION_TARGETS,
                 GOAL_DUB: DubbingDefaults.LANGUAGES}.get(goal)
        if codes is None:
            raise UsageError(f"--to doesn't go with the goal {goal}.")
        known = [code for _, code in codes]
        if args.to not in known:
            raise UsageError(f"--to takes one of: {', '.join(known)}.")
        options["target_script" if goal == GOAL_TRANSLITERATE else "target_language"] = args.to
    if args.source_script:
        if goal != GOAL_TRANSLITERATE:
            raise UsageError(f"--from doesn't go with the goal {goal}.")
        options["source_script"] = args.source_script
    if getattr(args, "subtitle_language", None):
        options["spoken_language"] = args.subtitle_language
    if args.review is not None:
        options["review"] = args.review
    if options.get("voice"):
        options["voice"] = voice_choice(options["voice"])
    return options


def _load(store: ProjectStore, project_id: str) -> Project:
    try:
        return store.load(project_id)
    except ValueError as error:
        raise UsageError(f"{project_id}: {error} `ccgen projects list` shows the projects.") from error


def _lines(store: ProjectStore, project: Project) -> list[Line]:
    try:
        return store.lines(project.id)
    except ValueError as error:
        raise UsageError(str(error)) from error


def _free(store: ProjectStore, project: Project) -> Project:
    """The project, once it is certain that no run is working on it."""
    if store.in_use(project.id):
        raise UsageError(f"{project.name}: {IN_USE}")
    return project


def _save(store: ProjectStore, project: Project, lines: Optional[list[Line]] = None) -> None:
    """Save a project, and its lines when they are given."""
    try:
        if lines is not None:
            store.save_lines(project, lines)
        store.save(project)
    except OSError as error:
        raise UsageError(f"{project.name} couldn't be saved: {error}") from error


def _refuse(problem: str) -> None:
    if problem:
        raise UsageError(problem)


def _summary(project: Project) -> dict[str, Any]:
    return {
        "id": project.id, "name": project.name, "goal": project.goal, "status": project.status,
        "error": project.error, "changed": project.changed, "source": project.source, "updated": project.updated,
        "outputs": list(project.outputs),
    }


def _row_text(row: dict[str, Any]) -> str:
    state = "changed" if row["changed"] else row["status"]
    return f"{row['id']}  {row['name']} ({row['goal']}, {state})"


def _show(project: Project, lines: list[Line], console: Console) -> None:
    """A project with its options, speakers, and lines; lines and speakers are numbered from 1."""
    speakers = [{**asdict(s), "id": s.id + 1} for s in project.speakers]
    rows = [
        {"line": line.id + 1, "start": line.start, "end": line.end, "speaker": line.speaker + 1, "text": line.text,
         "result": line.result, "edited": line.edited}
        for line in lines
    ]
    data = {**_summary(project), "language": project.language, "result_language": project.result_language,
            "script": project.script, "warnings": list(project.warnings), "options": dict(project.options),
            "speakers": speakers, "lines": rows}
    result = scheme_name(project.script) if project.script else language_name(project.result_language)
    head = [_row_text(_summary(project)), *([f"Error: {project.error}"] if project.error else []),
            f"Language: {language_name(project.language) or 'not known yet'}" + (f", result: {result}" if result else "")]
    head += [f"Speaker {s['id']}: {s['name']}" + (f" ({s['voice']})" if s["voice"] else "") for s in speakers]
    body = [_line_text(row, project.has_result_text) for row in rows]
    console.result(data, "\n".join([*head, *body, *project.outputs]))


def _line_text(row: dict[str, Any], has_result: bool) -> str:
    words = f"{row['text']}  ->  {row['result']}" if has_result else row["text"]
    return f"{row['line']:>4}  {row['start']:8.2f} s  {words}"
