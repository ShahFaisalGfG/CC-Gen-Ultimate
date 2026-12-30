# projects.py - a project: one source file, what the user wants from it, and everything done so far
#
# A project is a folder holding project.json (what it is and how far it got), lines.json (the text,
# line by line), and the finished pieces: the background without voices, every spoken line, and the
# translations already made. Each stage records a fingerprint of what it was made from. A run skips
# a stage whose fingerprint still matches, so stopping, crashing, or closing the app costs only
# the piece that was being worked on, and an edit redoes only what it changes.

import logging
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import Any, Collection, ContextManager, Optional

from ccgen.core import Segment
from ccgen.utils.app_dirs import projects_dir
from ccgen.utils.files import WORK_PREFIX, digest, file_stamp, held, read_json, write_json

_log = logging.getLogger(__name__)

GOAL_CAPTIONS = "captions"
GOAL_TRANSLATE = "translate"
GOAL_DUB = "dub"
GOAL_VOICE = "voice"
GOAL_TRANSLITERATE = "transliterate"
GOALS = (GOAL_CAPTIONS, GOAL_TRANSLATE, GOAL_DUB, GOAL_VOICE, GOAL_TRANSLITERATE)
# Goals whose result is a new voice track.
SPOKEN_GOALS = frozenset({GOAL_DUB, GOAL_VOICE})

STATUS_NEW = "new"
# Waiting for its turn in the app's queue.
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_STOPPED = "stopped"
STATUS_REVIEW = "review"
STATUS_FAILED = "failed"
STATUS_DONE = "done"
_UNFINISHED = frozenset({STATUS_NEW, STATUS_QUEUED, STATUS_RUNNING, STATUS_STOPPED})

STAGE_TEXT = "text"
STAGE_RESULT = "result"
STAGE_SPEAKERS = "speakers"
STAGE_BACKGROUND = "background"

MAX_NAME_LENGTH = 120
_VERSION = 1
_PROJECT_FILE = "project.json"
_LINES_FILE = "lines.json"
_MEMORY_FILE = "translations.json"
# The projects running and waiting, in the order they run.
_QUEUE_FILE = "queue.json"
_LAST_FILE = "last.json"
# Held by the run that works on a project, in the app or on the command line.
_RUN_FILE = "run.lock"
IN_USE = "This project is running in another window or command. Wait for it to finish, or stop it there."
_GONE = "That project isn't on this PC any more."
_ID = re.compile(r"^[0-9a-f]{12}$")


@dataclass
class Line:
    """One subtitle line: when it is said, what was said, and what it became."""

    id: int
    start: float
    end: float
    text: str
    # The translated or transliterated text; "" until that stage ran, or for goals without one.
    result: str = ""
    speaker: int = 0
    # How many times the user asked for this line to be spoken again.
    take: int = 0
    # The user wrote this result, so a new run keeps it as long as the original text and the
    # result's language are the same.
    edited: bool = False
    # The user said who speaks this line, so a new run doesn't decide it again.
    speaker_set: bool = False
    words: list[dict[str, Any]] = field(default_factory=list)

    def set_result(self, text: str) -> bool:
        """Write what the line says in the result; True when that changed it."""
        text = text.strip()
        if text == self.result:
            return False
        self.result, self.edited = text, True
        return True

    def set_text(self, text: str) -> bool:
        """Correct what was heard, which makes the line's result again; True when that changed it."""
        text = text.strip()
        if text == self.text:
            return False
        self.text, self.edited = text, False
        return True

    def set_speaker(self, speaker: int) -> bool:
        """Say who speaks the line; True when that changed it."""
        if speaker == self.speaker:
            return False
        self.speaker, self.speaker_set = speaker, True
        return True


@dataclass
class Speaker:
    """One voice heard in the source, and who speaks for it in the result ("" follows the project)."""

    id: int
    name: str
    voice: str = ""


@dataclass
class Project:
    """What a project is and how far it got. Its lines are kept apart (see ProjectStore)."""

    id: str
    name: str
    source: str
    goal: str
    options: dict[str, Any] = field(default_factory=dict)
    created: str = ""
    updated: str = ""
    status: str = STATUS_NEW
    error: str = ""
    # Stage name -> fingerprint of what the saved result was made from.
    stages: dict[str, str] = field(default_factory=dict)
    # Language of the original text and of the result.
    language: str = ""
    result_language: str = ""
    # For changed scripts: the one the text was in, and the one it is in now.
    source_script: str = ""
    script: str = ""
    speakers: list[Speaker] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    line_count: int = 0
    # The user changed something the finished files don't show yet.
    changed: bool = False
    # The user has read the text, so a run goes on past "check the text first".
    text_checked: bool = False

    @property
    def speaks(self) -> bool:
        """True when the project makes a new voice track."""
        return self.goal in SPOKEN_GOALS

    @property
    def has_result_text(self) -> bool:
        """True when the lines are turned into other text before they are used."""
        return self.goal in (GOAL_TRANSLATE, GOAL_DUB, GOAL_TRANSLITERATE)

    def mark_edited(self) -> None:
        """Note that the user changed a line or a speaker, which the finished files don't show yet."""
        self.changed = True
        if self.status == STATUS_DONE:
            self.text_checked = True  # they are correcting a result they know

    def accept_text(self) -> None:
        """Note that the user goes on from "check the text first"; any other run leaves that as it is."""
        if self.status == STATUS_REVIEW:
            self.text_checked = True


class ProjectStore:
    """Every saved project, one folder each."""

    def __init__(self, folder: Optional[str] = None) -> None:
        self.folder = folder or projects_dir()

    def create(self, source: str, goal: str, options: dict[str, Any], name: str = "") -> Project:
        """Start a project for a file. Raises ValueError for an unknown goal or a missing file."""
        if goal not in GOALS:
            raise ValueError(f"Unknown goal: {goal}.")
        if not os.path.isfile(source):
            raise FileNotFoundError(2, "File not found", source)
        now = _now()
        project = Project(
            id=uuid.uuid4().hex[:12], name=_clean_name(name) or os.path.splitext(os.path.basename(source))[0],
            source=os.path.abspath(source), goal=goal, options=dict(options), created=now, updated=now,
        )
        os.makedirs(self.path(project.id))
        self.save(project)
        return project

    def path(self, project_id: str, *names: str) -> str:
        """A project's folder, or a file in it. Raises ValueError for anything but a project's id."""
        if not _ID.match(project_id):
            raise ValueError("That isn't a project.")
        return os.path.join(self.folder, project_id, *names)

    def claim(self, project_id: str, patience: float = 0.0) -> ContextManager[bool]:
        """Work on a project until the block ends; False when another run still has it after
        `patience` seconds. Raises ValueError when the project is gone."""
        if not os.path.isdir(self.path(project_id)):
            raise ValueError(_GONE)
        return held(self.path(project_id, _RUN_FILE), patience)

    def in_use(self, project_id: str) -> bool:
        """True while a run works on the project, in this process or in another."""
        if not os.path.isfile(self.path(project_id, _RUN_FILE)):
            return False  # it never ran
        with self.claim(project_id) as free:
            return not free

    def load(self, project_id: str) -> Project:
        """Read one project. Raises ValueError when it is gone or damaged."""
        path = self.path(project_id, _PROJECT_FILE)
        try:
            data = read_json(path)
            known = {f.name for f in fields(Project)}
            values = {k: v for k, v in data.items() if k in known}
            values["speakers"] = [Speaker(**s) for s in values.get("speakers", [])]
            return Project(**values)
        except FileNotFoundError as error:
            raise ValueError(_GONE) from error
        except (OSError, ValueError, TypeError, AttributeError) as error:
            _log.warning("Project %s can't be read: %r", project_id, error)
            raise ValueError("That project's file is damaged and can't be opened.") from error

    def save(self, project: Project) -> None:
        """Write the project, marking it as changed now."""
        project.updated = _now()
        write_json(self.path(project.id, _PROJECT_FILE), {"version": _VERSION, **asdict(project)})

    def lines(self, project_id: str) -> list[Line]:
        """The project's lines, in order ([] before its first stage finished)."""
        path = self.path(project_id, _LINES_FILE)
        try:
            return [Line(**row) for row in read_json(path)]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError) as error:
            _log.warning("The lines of project %s can't be read: %r", project_id, error)
            raise ValueError("That project's text is damaged and can't be opened.") from error

    def save_lines(self, project: Project, lines: list[Line]) -> None:
        """Write the project's lines."""
        write_json(self.path(project.id, _LINES_FILE), [asdict(line) for line in lines])
        project.line_count = len(lines)

    def memory(self, project_id: str) -> dict[str, str]:
        """Translations already made in this project: fingerprint of a sentence -> its translation."""
        try:
            data = read_json(self.path(project_id, _MEMORY_FILE))
            return {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def save_memory(self, project_id: str, memory: dict[str, str]) -> None:
        """Write the translations made so far."""
        write_json(self.path(project_id, _MEMORY_FILE), memory)

    def projects(self) -> list[Project]:
        """Every readable project, the one changed last first."""
        if not os.path.isdir(self.folder):
            return []
        found = []
        for name in os.listdir(self.folder):
            if _ID.match(name):
                try:
                    found.append(self.load(name))
                except ValueError:
                    continue  # load() has logged why
        return sorted(found, key=lambda p: p.updated, reverse=True)

    def rename(self, project_id: str, name: str) -> Project:
        """Give a project another name."""
        project = self.load(project_id)
        project.name = _clean_name(name) or project.name
        self.save(project)
        return project

    def remove(self, project_id: str) -> None:
        """Delete a project's working files. Its source and its finished files stay where they are."""
        folder = self.path(project_id)
        if os.path.isdir(folder):
            shutil.rmtree(folder)

    def size(self, project_id: str) -> int:
        """How much disk space a project's working files take, in bytes."""
        total = 0
        for folder, _, names in os.walk(self.path(project_id)):
            for name in names:
                try:
                    total += os.path.getsize(os.path.join(folder, name))
                except OSError:
                    continue  # removed meanwhile
        return total

    def save_queue(self, project_ids: list[str]) -> None:
        """Remember the projects that run and wait, first the one that runs."""
        write_json(os.path.join(self.folder, _QUEUE_FILE), project_ids)

    def last_choices(self) -> dict[str, Any]:
        """What the last project was asked for: its goal ("" when unknown) and the answers, each
        with the preference it replaced: {key: [answer, preference]}."""
        try:
            saved = read_json(os.path.join(self.folder, _LAST_FILE))
            goal = saved["goal"] if saved["goal"] in GOALS else ""
            answers = {str(key): list(pair) for key, pair in saved["answers"].items() if len(pair) == 2}
            return {"goal": goal, "answers": answers}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):  # none yet, or not readable
            return {"goal": "", "answers": {}}

    def save_last_choices(self, choices: dict[str, Any]) -> None:
        """Keep what `last_choices` gives back."""
        write_json(os.path.join(self.folder, _LAST_FILE), choices)

    def recover(self, among: Optional[Collection[str]] = None) -> list[Project]:
        """What the last session left unfinished, in the order it was to run.

        Call at start, before any run, or for projects `among` which this session runs none: they
        can only still say "running" or "queued" because the app was closed or crashed in the
        middle of them. Those are marked as stopped. One that is in use is left alone: the command
        line works on it, or the last session's engines are still ending.
        """
        saved = {}
        for project in self.projects():
            if (among is not None and project.id not in among) or self.in_use(project.id):
                continue
            # Its run may have ended, and saved how, since it was read.
            saved[project.id] = self.load(project.id) if project.status == STATUS_RUNNING else project
        left = [saved[i] for i in self._saved_queue() if i in saved and saved[i].status in _UNFINISHED]
        for project in sorted(saved.values(), key=lambda p: p.created):
            if project.status not in (STATUS_RUNNING, STATUS_QUEUED):
                continue
            if project.status == STATUS_RUNNING:
                self._clear_work_files(project.id)
            project.status = STATUS_STOPPED
            self.save(project)
            if project not in left:
                left.append(project)
        return left

    def _saved_queue(self) -> list[str]:
        try:
            saved = read_json(os.path.join(self.folder, _QUEUE_FILE))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as error:
            _log.warning("The saved queue couldn't be read: %r", error)
            return []
        return list(dict.fromkeys(i for i in saved if isinstance(i, str))) if isinstance(saved, list) else []

    def _clear_work_files(self, project_id: str) -> None:
        """Delete what a cut-off run was writing in a project's folder."""
        for folder, _, names in os.walk(self.path(project_id)):
            for name in names:
                if name.startswith(WORK_PREFIX):
                    try:
                        os.unlink(os.path.join(folder, name))
                    except OSError as error:
                        _log.info("An unfinished file was left in a project: %r", error)


def cues_of(lines: list[Line], language: str, result: bool = False) -> list[Segment]:
    """The lines as subtitle cues, holding the original text or the result.

    A translation can need fewer lines than its sentence had. The lines left empty show the text
    before them for longer; one the user emptied shows nothing.
    """
    cues: list[Segment] = []
    for line in lines:
        text = line.result if result else line.text
        if result and not text.strip():
            if cues and not line.edited:
                cues[-1]["end"] = max(cues[-1]["end"], line.end)
            continue
        cues.append(Segment(
            id=line.id, start=line.start, end=line.end, text=text,
            words=[] if result else list(line.words), language=language,  # type: ignore[typeddict-item]
        ))
    return cues


def lines_from(cues: list[Segment]) -> list[Line]:
    """Lines for freshly made cues, numbered from 0."""
    return [
        Line(id=i, start=cue["start"], end=cue["end"], text=cue["text"].strip(), words=[dict(w) for w in cue["words"]])
        for i, cue in enumerate(cues)
    ]


def source_stamp(path: str) -> str:
    """Fingerprint of a source file; changes when the file is replaced or edited."""
    return digest(file_stamp(path))


def _clean_name(name: str) -> str:
    return " ".join(name.split())[:MAX_NAME_LENGTH]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
