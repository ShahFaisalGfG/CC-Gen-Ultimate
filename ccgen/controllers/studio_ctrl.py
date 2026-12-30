# studio_ctrl.py - the Home page: files to start on, what to do with them, and the queue of projects
#
# Dropped files wait in the draft until the user picks a goal and presses Start. Each file then
# becomes a project (ccgen/core/projects.py), and the projects run one after another as API jobs.
# A project remembers its own state, so one that was stopped, or cut off by a crash, is continued
# from here, and the queue survives closing the app.

import logging
import os
import time
from typing import Any, Optional

from PySide6.QtCore import Property, QObject, QThreadPool, QTimer, Signal, Slot

from ccgen.config import licences
from ccgen.config.capabilities import language_name, scheme_name
from ccgen.config.defaults import DubbingDefaults
from ccgen.controllers.api_client import ApiClient
from ccgen.controllers.job_runner import JobRunner
from ccgen.core import jobs
from ccgen.core.errors import describe, drive_gone_message
from ccgen.core.projects import (
    GOAL_CAPTIONS,
    GOAL_DUB,
    IN_USE,
    SPOKEN_GOALS,
    STATUS_FAILED,
    STATUS_NEW,
    STATUS_QUEUED,
    STATUS_RUNNING,
    STATUS_STOPPED,
    Project,
    ProjectStore,
)
from ccgen.core.subtitle_parser import subtitle_language
from ccgen.core.voice_library import LIBRARY_PREFIX, VoiceLibrary
from ccgen.services.folder_scanner import FolderScanWorker
from ccgen.utils.helpers import duration_text, plain_value, plural, to_local_path
from ccgen.utils.model_needs import download_note, missing_studio_models

_log = logging.getLogger(__name__)

_CLOCK_MS = 1000
# How often projects that something else runs are looked at again.
_ELSEWHERE_LOOK_MS = 3000
# The time left is only guessed once a project has gone this long and this far.
_ESTIMATE_AFTER_S = 15.0
_ESTIMATE_AFTER_PROGRESS = 0.03

# What Home asks for each goal; the last answers are there again at the next start.
_ANSWERS = ("target_language", "target_script", "voice", "background")

GOAL_CHOICES: list[dict[str, str]] = [
    {"code": "captions", "label": "Captions", "icon": "captions", "text": "Write down what is said"},
    {"code": "translate", "label": "Translate", "icon": "globe", "text": "Subtitles in another language"},
    {"code": "dub", "label": "Dub", "icon": "speaker", "text": "Speak it in another language"},
    {"code": "voice", "label": "Change voice", "icon": "mic", "text": "Same words, another voice"},
    {"code": "transliterate", "label": "Transliterate", "icon": "characters", "text": "Same words, another script"},
]
_GOAL_LABELS = {goal["code"]: goal["label"] for goal in GOAL_CHOICES}
_GOAL_ICONS = {goal["code"]: goal["icon"] for goal in GOAL_CHOICES}


def _voice_removed(voice: str) -> bool:
    """True for a saved voice that isn't in the library any more."""
    if not voice.startswith(LIBRARY_PREFIX):
        return False
    try:
        VoiceLibrary().get(voice)
        return False
    except (OSError, ValueError):
        return True


class StudioController(QObject):
    """The draft of new projects, the list of saved ones, and the queue that runs them."""

    busyChanged = Signal()
    draftChanged = Signal()
    # The saved preferences were read again, so accepted licences are known.
    settingsChanged = Signal()
    projectsChanged = Signal()
    runChanged = Signal()
    scanChanged = Signal()
    notice = Signal(str)
    # A project should be shown: a new one, or one a run just finished while it was on screen.
    openRequested = Signal(str)
    # A project's files or state changed on disk; the open page reads it again.
    projectUpdated = Signal(str)
    # One line of the running project, as it is made: (project, line, text, kind, start, end).
    lineMade = Signal(str, int, str, str, float, float)
    # A project can't run before this model's licence is accepted: (model, project).
    licenceNeeded = Signal(str, str)
    # The queue ran empty: (summary, projects done, projects failed, seconds, cancelled).
    runFinished = Signal(str, int, int, float, bool)

    def __init__(
        self, base_url: str, store: Optional[ProjectStore] = None, parent: Optional[QObject] = None,
        settings: Optional[dict[str, Any]] = None,
    ) -> None:
        """`settings` are the saved ones, used until the engines answer."""
        super().__init__(parent)
        self._api = ApiClient(base_url, self)
        self._store = store or ProjectStore()
        self._settings: dict[str, Any] = settings or {}
        self._files: list[dict[str, Any]] = []
        self._last = self._store.last_choices()
        self._goal = self._last["goal"] or GOAL_CAPTIONS
        self._edited: set[str] = set()
        self._options: dict[str, Any] = {}
        self._take_defaults()
        self._download_note = ""

        self._runner = JobRunner(lambda: self._api, self)
        self._runner.changed.connect(self.runChanged)
        self._runner.segment.connect(self._on_segment)
        self._runner.finished.connect(self._on_finished)
        self._queue: list[str] = []
        self._current = ""
        self._done = self._failed = 0
        self._batch_started = self._project_started = 0.0
        self._stopped_all = False
        self._closing = False
        self._clock = QTimer(self)
        self._clock.setInterval(_CLOCK_MS)
        self._clock.timeout.connect(self.runChanged)

        self._scans: list[FolderScanWorker] = []
        self._unfinished = [p.id for p in self._store.recover()]
        self._projects: list[dict[str, Any]] = []
        self._elsewhere = QTimer(self)
        self._elsewhere.setInterval(_ELSEWHERE_LOOK_MS)
        self._elsewhere.timeout.connect(self.refresh)
        self._refresh()
        self.draftChanged.connect(self._update_note)
        self.reloadDefaults()

    # ── Draft: files and what to do with them ────────────────────────────────

    @Property(list, constant=True)
    def acceptedExtensions(self) -> list:
        """File extensions a project can start from, without dots, for the file picker."""
        return sorted(ext.lstrip(".") for ext in jobs.SUPPORTED_EXTS)

    @Property(list, notify=draftChanged)
    def files(self) -> list:
        """The files waiting for Start: [{path, name, textName, subtitle, language}], the language of
        their text ("" when it can't be told)."""
        return [
            {"path": f["path"], "name": os.path.basename(f["path"]), "textName": os.path.basename(f["text"]),
             "subtitle": f["subtitle"], "language": language_name(subtitle_language(f["text"]))}
            for f in self._files
        ]

    @Property(list, notify=draftChanged)
    def goals(self) -> list:
        """Every goal with its label, icon, and whether it suits the waiting files."""
        usable = self._usable_goals()
        return [{**goal, "enabled": not self._files or goal["code"] in usable} for goal in GOAL_CHOICES]

    @Property(str, notify=draftChanged)
    def goal(self) -> str:
        """The chosen goal."""
        return self._goal

    @Property("QVariantMap", notify=draftChanged)  # type: ignore[arg-type]
    def options(self) -> dict:
        """The options new projects get."""
        return self._options

    @Property(bool, notify=draftChanged)
    def needsTextLanguage(self) -> bool:
        """True when a waiting subtitle's language can't be told, so it has to be chosen."""
        return any(f["text"] and not subtitle_language(f["text"]) for f in self._files)

    @property
    def settings(self) -> dict[str, Any]:
        """The saved preferences, as last read."""
        return self._settings

    @Property(str, notify=draftChanged)
    def blocker(self) -> str:
        """Why Start is unavailable right now ("" when it is ready)."""
        if not self._files:
            return "Add a video, audio, or subtitle file."
        problem = jobs.studio_problem(self._goal, self._options, [f["text"] for f in self._files])
        return problem or licences.blocker(self._settings, jobs.studio_models(self._goal, self._options))

    @Property(str, notify=draftChanged)
    def pendingLicence(self) -> str:
        """The model whose licence Start waits for ("" when none)."""
        if not self._files:
            return ""
        return licences.pending(self._settings, jobs.studio_models(self._goal, self._options))

    @Property(str, notify=draftChanged)
    def downloadNote(self) -> str:
        """What Start downloads before it works ("" when nothing)."""
        return self._download_note

    @Slot(list)
    def addFiles(self, urls: list) -> None:
        """Add dropped or picked files; folders among them are searched in the background."""
        paths = [p for p in map(to_local_path, urls) if p]
        folders = [p for p in paths if os.path.isdir(p)]
        usable = [p for p in paths if p not in folders and jobs.ext_of(p) in jobs.SUPPORTED_EXTS]
        skipped = len(paths) - len(folders) - len(usable)
        self._add(usable)
        if folders:
            self._start_scan(folders)
        if skipped:
            self.notice.emit(f"Skipped {plural(skipped, 'file')} that can't be used.")

    def _add(self, paths: list[str]) -> None:
        """Put files in the draft, each subtitle beside the media it belongs to."""
        known = [f["path"] for f in self._files]
        media, companions, alone = jobs.pair_for_dub(paths, known)
        for path in dict.fromkeys([*media, *alone]):
            if path not in known:
                subtitle = jobs.ext_of(path) in jobs.SUBTITLE_EXTS
                self._files.append({"path": path, "text": path if subtitle else "", "subtitle": subtitle})
        for file in self._files:
            if file["path"] in companions:
                file["text"] = companions[file["path"]]
        usable = self._usable_goals()
        if usable and self._goal not in usable:
            self._goal = usable[0]
        self.draftChanged.emit()

    @Slot(str)
    def removeFile(self, path: str) -> None:
        """Take one file out of the draft."""
        self._files = [f for f in self._files if f["path"] != path]
        self.draftChanged.emit()

    @Slot()
    def clearFiles(self) -> None:
        """Empty the draft."""
        self.cancelScan()
        self._files = []
        self.draftChanged.emit()

    @Slot(str)
    def setGoal(self, goal: str) -> None:
        """Choose what to do with the files."""
        if goal in _GOAL_LABELS and goal != self._goal:
            self._goal = goal
            self.draftChanged.emit()

    @Slot(str, "QVariant")
    def setOption(self, key: str, value: Any) -> None:
        """Change one option for new projects; it stays for this session."""
        value = plain_value(value)
        if key in self._options and self._options[key] != value:
            self._edited.add(key)
            self._options[key] = value
            if key == "target_language" and jobs.voice_misfit(self._options["voice"], value):
                self._options["voice"] = DubbingDefaults.VOICE_AUTO
            self.draftChanged.emit()

    @Slot()
    def start(self) -> None:
        """Make a project of every waiting file and run them."""
        if self.blocker:
            self.notice.emit(self.blocker)
            return
        made: list[Project] = []
        for file in list(self._files):
            text = "" if file["subtitle"] or self._goal == GOAL_CAPTIONS else file["text"]
            try:
                project = self._store.create(file["path"], self._goal, {**self._options, "text_path": text})
            except OSError as error:
                self.notice.emit(describe(str(error), file["path"]).message)
                continue
            made.append(project)
            self._files.remove(file)
        if not made:
            return
        self._remember()
        self.draftChanged.emit()
        self._begin(made)
        if len(made) == 1:
            self.openRequested.emit(made[0].id)

    def _usable_goals(self) -> list[str]:
        return jobs.studio_goals(bool(self._files), any(f["subtitle"] for f in self._files))

    def _update_note(self) -> None:
        """Say what Start would download first."""
        missing: dict[str, int] = {}
        for media, text in {(not f["subtitle"], bool(f["text"])) for f in self._files}:
            missing.update(missing_studio_models(self._goal, self._options, media, text))
        note = download_note(list(missing.items()))
        if note != self._download_note:
            self._download_note = note
            self.draftChanged.emit()

    def take_launch(self, paths: list[str], goal: str = "") -> None:
        """Add the files a start of the app was given, with the goal Explorer's menu named."""
        self.addFiles(paths)
        if goal and (not self._files or goal in self._usable_goals()):
            self.setGoal(goal)

    # ── Saved projects ───────────────────────────────────────────────────────

    @Property(list, notify=projectsChanged)
    def projects(self) -> list:
        """Every saved project, the one changed last first."""
        return self._projects

    @Property(int, notify=projectsChanged)
    def unfinishedCount(self) -> int:
        """How many projects were cut off when the app last closed."""
        return len(self._unfinished)

    @Slot()
    def refresh(self) -> None:
        """Read the projects again, which the command line may have changed. Runs that were cut off
        meanwhile (a stopped command, a crashed session's engines) are offered to continue."""
        if self._closing:
            return
        elsewhere = [row["id"] for row in self._projects if row["elsewhere"]]
        if elsewhere:
            self._unfinished = [*(p.id for p in self._store.recover(elsewhere)), *self._unfinished]
        before = {row["id"]: row["updated"] for row in self._projects}
        self._refresh()
        for row in self._projects:
            if not self.isActive(row["id"]) and before.get(row["id"], row["updated"]) != row["updated"]:
                self.projectUpdated.emit(row["id"])

    @Slot()
    def continueUnfinished(self) -> None:
        """Go on with every project the last session left unfinished."""
        self._begin([project for project in map(self._ready, self._unfinished) if project is not None])

    @Slot()
    def dismissUnfinished(self) -> None:
        """Leave them; each can still be continued from its own page."""
        self._unfinished = []
        self._save_queue()
        self.projectsChanged.emit()

    @Slot(str)
    def removeProject(self, project_id: str) -> None:
        """Delete a project's working files; its source and finished files stay."""
        if self.isActive(project_id):
            self.notice.emit("Stop this project before removing it.")
            return
        if self._store.in_use(project_id):
            self.notice.emit(IN_USE)
            return
        try:
            self._store.remove(project_id)
        except (OSError, ValueError) as error:
            _log.warning("Project %s couldn't be removed: %r", project_id, error)
            self.notice.emit("The project couldn't be removed. Close programs that use its files, then try again.")
        self._refresh()
        self._save_queue()

    @Slot(str, str)
    def renameProject(self, project_id: str, name: str) -> None:
        """Give a project another name."""
        if self.isActive(project_id):
            return
        try:
            self._store.rename(project_id, name)
        except (OSError, ValueError) as error:
            self.notice.emit(describe(str(error)).message)
        self._refresh()
        self.projectUpdated.emit(project_id)

    # ── Queue ────────────────────────────────────────────────────────────────

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        """True while a project runs."""
        return bool(self._current)

    @Property(str, notify=runChanged)
    def currentId(self) -> str:
        """The running project ("" when idle)."""
        return self._current

    @Property(str, notify=runChanged)
    def stage(self) -> str:
        """What the running project is doing."""
        return self._runner.stage if self._current else ""

    @Property(float, notify=runChanged)
    def progress(self) -> float:
        """How far the running project is, from 0 to 1."""
        return self._fraction()

    @Property(float, notify=runChanged)
    def overallProgress(self) -> float:
        """How far the whole queue is, from 0 to 1."""
        total = self._done + self._failed + len(self._queue) + 1
        return min(1.0, (self._done + self._failed + self._fraction()) / total) if self._current else 0.0

    @Property(int, notify=runChanged)
    def runPosition(self) -> int:
        """1-based position of the running project in this batch."""
        return self._done + self._failed + 1 if self._current else 0

    @Property(int, notify=runChanged)
    def runTotal(self) -> int:
        """Projects in this batch."""
        return self._done + self._failed + len(self._queue) + 1 if self._current else 0

    @Property(str, notify=runChanged)
    def timeText(self) -> str:
        """Time spent on the running project, and about how much is left once that can be told."""
        if not self._current:
            return ""
        elapsed = max(0.0, time.monotonic() - self._project_started)
        text = f"{duration_text(elapsed)} so far"
        fraction = self._fraction()
        if elapsed >= _ESTIMATE_AFTER_S and fraction >= _ESTIMATE_AFTER_PROGRESS:
            text += f", about {duration_text(elapsed * (1 - fraction) / fraction)} left"
        return text

    @Slot(str, result=bool)
    def isActive(self, project_id: str) -> bool:
        """True while a project runs or waits; it can't be edited then."""
        return bool(project_id) and (project_id == self._current or project_id in self._queue)

    @Slot(str)
    def run(self, project_id: str) -> None:
        """Start, continue, or update a project."""
        project = self._ready(project_id)
        if project is not None:
            self._begin([project])

    def _ready(self, project_id: str) -> Optional[Project]:
        """A project that can run now, or None after saying why it can't."""
        if self.isActive(project_id):
            return None
        try:
            project = self._store.load(project_id)
        except ValueError as error:
            self.notice.emit(str(error))
            return None
        if self._store.in_use(project_id):
            self.notice.emit(IN_USE)
            return None
        project.accept_text()
        voices = [s.voice for s in project.speakers]
        languages = (project.language,) if project.language else ()
        model = licences.pending(self._settings, jobs.studio_models(project.goal, project.options, voices, languages))
        if model:
            self.licenceNeeded.emit(model, project_id)
            return None
        if not os.path.isfile(project.source):
            self.notice.emit(drive_gone_message(project.source)
                             or f"{os.path.basename(project.source)} isn't there any more. Put it back to continue.")
            return None
        return project

    @Slot(str)
    def stop(self, project_id: str) -> None:
        """Stop a running project at its next safe point, or take a waiting one out of the queue."""
        if project_id == self._current:
            self._runner.cancel()
        elif project_id in self._queue:
            self._take_out([project_id])

    @Slot()
    def stopAll(self) -> None:
        """Stop the running project and empty the queue; each can be continued later."""
        self._stopped_all = bool(self._current)
        self._take_out(list(self._queue))
        self._runner.cancel()

    def _take_out(self, project_ids: list[str]) -> None:
        """Take waiting projects out of the queue."""
        self._queue = [i for i in self._queue if i not in project_ids]
        self._save_queue()
        for project_id in project_ids:
            self._set_status(project_id, STATUS_STOPPED)
        self._refresh()
        for project_id in project_ids:
            self.projectUpdated.emit(project_id)
        self.runChanged.emit()

    def _fraction(self) -> float:
        return self._runner.fraction if self._current else 0.0

    def _begin(self, projects: list[Project]) -> None:
        """Put projects at the end of the queue, and run them when their turn comes."""
        for project in projects:
            project.status, project.error = STATUS_QUEUED, ""
            try:
                self._store.save(project)
            except OSError as error:
                self.notice.emit(describe(error, project.source).message)
                continue
            self._queue.append(project.id)
        self._refresh()
        self._save_queue()
        for project in projects:
            self.projectUpdated.emit(project.id)
        if self._queue:
            self._start_next()

    def _save_queue(self) -> None:
        """Remember what still has to run, for a session that ends before it did."""
        if self._closing:
            return
        left = [self._current] if self._current else []
        try:
            self._store.save_queue([*left, *self._queue, *self._unfinished])
        except OSError as error:
            _log.warning("The queue couldn't be saved: %r", error)

    def _start_next(self) -> None:
        """Run the next waiting project unless one is running."""
        if self._current:
            self.runChanged.emit()
            return
        if not self._done and not self._failed:
            self._batch_started = time.monotonic()
        while self._queue:
            project_id = self._queue.pop(0)
            try:
                project = self._store.load(project_id)
            except ValueError as error:
                self.notice.emit(str(error))
                self._failed += 1
                continue
            self._current = project_id
            self._project_started = time.monotonic()
            self._set_row_status(project_id, STATUS_RUNNING)
            self._clock.start()
            self.busyChanged.emit()
            self._runner.start({**jobs.studio_job(project), "store": self._store.folder})
            self.projectUpdated.emit(project_id)
            return
        self._finish_batch()

    def _on_segment(self, event: dict[str, Any]) -> None:
        self.lineMade.emit(self._current, int(event["id"]), str(event["text"]), str(event.get("kind", "")),
                           float(event["start"]), float(event["end"]))

    def _on_finished(self, event: dict[str, Any]) -> None:
        """Record how a project ended and go on with the next."""
        project_id, self._current = self._current, ""
        self._save_queue()
        if event.get("success"):
            self._done += 1
        elif not event.get("cancelled"):
            self._failed += 1
            self._set_error(project_id, event)
        else:
            self._set_status(project_id, STATUS_STOPPED)
        self._refresh()
        self.projectUpdated.emit(project_id)
        self._start_next()

    def _finish_batch(self) -> None:
        """The queue is empty: sum up and let the models go."""
        done, failed = self._done, self._failed
        # A queue that ends without a result was stopped, however the user stopped it.
        cancelled = self._stopped_all or not (done or failed)
        seconds = time.monotonic() - self._batch_started
        self._done = self._failed = 0
        self._stopped_all = False
        self._clock.stop()
        self.busyChanged.emit()
        self.runChanged.emit()
        self._api.post("/jobs/release-models")
        summary = f"{plural(done, 'project')} finished" + (f", {failed} failed" if failed else "")
        self.runFinished.emit("Stopped." if cancelled else summary + ".", done, failed, seconds, cancelled)

    def _set_status(self, project_id: str, status: str) -> None:
        """Record a state the job itself couldn't (it never started, or lost its connection)."""
        try:
            project = self._store.load(project_id)
            if project.status in (STATUS_QUEUED, STATUS_RUNNING, STATUS_NEW):
                project.status = status
                self._store.save(project)
        except (OSError, ValueError) as error:
            _log.warning("Project %s couldn't be marked as %s: %r", project_id, status, error)

    def _set_error(self, project_id: str, event: dict[str, Any]) -> None:
        """Keep why a project failed, in words for the user."""
        try:
            project = self._store.load(project_id)
            project.status = STATUS_FAILED
            project.error = describe(str(event.get("error") or "Unknown error"), project.source).message
            self._store.save(project)
        except (OSError, ValueError) as error:
            _log.warning("The error of project %s couldn't be saved: %r", project_id, error)

    # ── Rows ─────────────────────────────────────────────────────────────────

    def _refresh(self) -> None:
        self._projects = [self._row(p) for p in self._store.projects()]
        waiting = {row["id"] for row in self._projects if row["status"] in (STATUS_NEW, STATUS_STOPPED)}
        self._unfinished = [i for i in dict.fromkeys(self._unfinished) if i in waiting]
        if any(row["elsewhere"] for row in self._projects):
            self._elsewhere.start()
        else:
            self._elsewhere.stop()
        self.projectsChanged.emit()

    def _set_row_status(self, project_id: str, status: str) -> None:
        self._projects = [{**row, "status": status} if row["id"] == project_id else row for row in self._projects]
        self.projectsChanged.emit()

    def _row(self, project: Project) -> dict[str, Any]:
        """What the project list shows of one project."""
        target = ""
        if project.goal in ("translate", "dub"):
            target = language_name(str(project.options.get("target_language", "")))
        elif project.goal == "transliterate":
            target = scheme_name(str(project.options.get("target_script", "")))
        what = _GOAL_LABELS.get(project.goal, project.goal) + (f" to {target}" if target else "")
        return {
            "id": project.id, "name": project.name, "goal": project.goal, "what": what,
            "icon": _GOAL_ICONS.get(project.goal, "page"), "error": project.error,
            # The engines take a moment to save that they work on it.
            "status": STATUS_RUNNING if project.id == self._current else project.status,
            "changed": project.changed, "updated": project.updated, "speaks": project.goal in SPOKEN_GOALS,
            "outputs": list(project.outputs),
            # The command line runs it, or a crashed session's engines are still ending.
            "elsewhere": project.status in (STATUS_RUNNING, STATUS_QUEUED) and not self.isActive(project.id),
        }

    # ── Folder scan ──────────────────────────────────────────────────────────

    @Property(bool, notify=scanChanged)
    def scanning(self) -> bool:
        """True while a folder is searched for files."""
        return bool(self._scans)

    @Slot(str)
    def addFolder(self, url: str) -> None:
        """Search a folder and its subfolders for usable files."""
        folder = to_local_path(url)
        if folder and os.path.isdir(folder):
            self._start_scan([folder])

    @Slot()
    def cancelScan(self) -> None:
        """Stop the folder searches; files already found stay."""
        for worker in self._scans:
            worker.cancel()

    def _start_scan(self, folders: list[str]) -> None:
        worker = FolderScanWorker(folders, jobs.SUPPORTED_EXTS)
        worker.signals.batchFound.connect(lambda entries, w=worker: self._on_found(w, entries))
        worker.signals.error.connect(self.notice)
        worker.signals.finished.connect(lambda found, cancelled, w=worker: self._on_scanned(w, found, cancelled))
        self._scans.append(worker)
        self.scanChanged.emit()
        QThreadPool.globalInstance().start(worker)

    def _on_found(self, worker: FolderScanWorker, entries: list[tuple[str, int]]) -> None:
        if not worker.cancelled:
            self._add([path for path, _size in entries])

    def _on_scanned(self, worker: FolderScanWorker, found: int, cancelled: bool) -> None:
        if worker in self._scans:
            self._scans.remove(worker)
            self.scanChanged.emit()
        if not cancelled and not found:
            self.notice.emit("No usable files in that folder.")

    # ── Preferences ──────────────────────────────────────────────────────────

    @Slot()
    def reloadDefaults(self) -> None:
        """Take the saved preferences for every option not changed in this session."""
        self._api.get("/settings", self._on_settings)

    def _on_settings(self, settings: Any, error: str) -> None:
        if error or not isinstance(settings, dict):
            return
        self._settings = settings
        self._take_defaults()
        self.draftChanged.emit()
        self.settingsChanged.emit()

    def _take_defaults(self) -> None:
        """Fill in every option not changed in this session: the last answer to what Home asks, or
        the preference. A preference changed since then wins over the answer."""
        defaults = jobs.studio_options(self._settings)
        for key, default in defaults.items():
            if key not in self._edited:
                answer = self._last["answers"].get(key)
                self._options[key] = answer[0] if answer and answer[1] == default else default
        if _voice_removed(self._options["voice"]) or (
            self._goal == GOAL_DUB and jobs.voice_misfit(self._options["voice"], self._options["target_language"])
        ):
            self._options["voice"] = defaults["voice"]

    def _remember(self) -> None:
        """Keep the goal and the answers for the next start, each with the preference it replaced."""
        defaults = jobs.studio_options(self._settings)
        self._last = {"goal": self._goal, "answers": {
            key: [self._options[key], defaults[key]] for key in _ANSWERS if self._options[key] != defaults[key]
        }}
        try:
            self._store.save_last_choices(self._last)
        except OSError as error:  # a convenience only; the run goes on
            _log.warning("The last choices couldn't be saved: %r", error)

    def shutdown(self) -> None:
        """Stop the folder searches. Running jobs are cancelled by the app itself (see app.py), and
        stay in the saved queue so the next start offers to continue them."""
        self._closing = True
        self.cancelScan()
        self._clock.stop()
        self._elsewhere.stop()
