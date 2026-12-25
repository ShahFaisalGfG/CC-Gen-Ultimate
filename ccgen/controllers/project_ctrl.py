# project_ctrl.py - the open project: its player, its lines, and the user's edits
#
# Edits are saved in the project as they are made and marked as not yet in the finished files.
# "Update" runs the project again, which redoes only what the edits changed. While a project runs or
# waits it can be watched but not edited, because the running job owns its files.

import bisect
import logging
import os
from typing import Any, Optional

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, QObject, QPersistentModelIndex, Qt, QUrl, Signal, Slot

from ccgen.config.capabilities import language_name, scheme_name
from ccgen.controllers.studio_ctrl import StudioController
from ccgen.core import jobs
from ccgen.core.projects import (
    GOAL_TRANSLITERATE,
    IN_USE,
    STATUS_QUEUED,
    STATUS_RUNNING,
    Line,
    Project,
    ProjectStore,
    Speaker,
)
from ccgen.core.tasks.outputs import export_subtitles
from ccgen.utils.helpers import plain_value, plural

_log = logging.getLogger(__name__)
_UserRole = Qt.ItemDataRole.UserRole


class LinesModel(QAbstractListModel):
    """The open project's lines."""

    _ROLES = ("lineId", "start", "end", "original", "result", "speaker", "edited")

    countChanged = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.lines: list[Line] = []
        self._starts: list[float] = []

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:
        return len(self.lines)

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self.lines) or role <= _UserRole:
            return None
        line = self.lines[index.row()]
        return (line.id, line.start, line.end, line.text, line.result, line.speaker, line.edited)[role - _UserRole - 1]

    def roleNames(self) -> dict:
        return {_UserRole + 1 + i: name.encode() for i, name in enumerate(self._ROLES)}

    @Property(int, notify=countChanged)
    def count(self) -> int:
        """Number of lines."""
        return len(self.lines)

    def replace(self, lines: list[Line]) -> None:
        """Show other lines. The same number of lines is updated in place, so the list doesn't jump."""
        if lines and len(lines) == len(self.lines):
            self.lines = lines
            self.dataChanged.emit(self.index(0), self.index(len(lines) - 1))
        else:
            self.beginResetModel()
            self.lines = lines
            self.endResetModel()
            self.countChanged.emit()
        self._starts = [line.start for line in lines]

    def put(self, row: int, line: Line) -> None:
        """Show one line that was added or changed."""
        if row < len(self.lines):
            self.lines[row] = line
            self._starts[row] = line.start
            self.dataChanged.emit(self.index(row), self.index(row))
        elif row == len(self.lines):
            self.beginInsertRows(QModelIndex(), row, row)
            self.lines.append(line)
            self._starts.append(line.start)
            self.endInsertRows()
            self.countChanged.emit()

    def at(self, seconds: float) -> int:
        """The row being said at a time, or -1 between lines."""
        row = bisect.bisect_right(self._starts, seconds) - 1
        return row if row >= 0 and seconds < self.lines[row].end else -1


class ProjectController(QObject):
    """Shows one project and takes the user's edits."""

    projectChanged = Signal()
    notice = Signal(str)

    def __init__(self, studio: StudioController, store: ProjectStore, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._studio = studio
        self._store = store
        self._project: Optional[Project] = None
        self._lines = LinesModel(self)
        studio.projectUpdated.connect(self._on_updated)
        studio.lineMade.connect(self._on_line)
        studio.settingsChanged.connect(self.projectChanged)

    # ── What is shown ────────────────────────────────────────────────────────

    @Property(str, notify=projectChanged)
    def projectId(self) -> str:
        """The open project's id ("" when none is open)."""
        return self._project.id if self._project else ""

    @Property(QObject, constant=True)
    def lines(self) -> LinesModel:
        """The lines, in order."""
        return self._lines

    @Property("QVariantMap", notify=projectChanged)  # type: ignore[arg-type]
    def info(self) -> dict:
        """Everything the page shows of the project besides its lines."""
        project = self._project
        if project is None:
            return {"id": "", "options": {}, "speakers": [], "outputs": [], "warnings": []}
        new_media = project.outputs[0] if project.speaks and project.outputs else ""
        return {
            "id": project.id, "name": project.name, "goal": project.goal, "status": project.status,
            "error": project.error, "warnings": list(project.warnings), "options": dict(project.options),
            "speaks": project.speaks, "hasResult": project.has_result_text, "changed": project.changed,
            "language": language_name(project.language), "languageCode": project.language,
            "resultLanguage": (scheme_name(project.script) if project.goal == GOAL_TRANSLITERATE
                               else language_name(project.result_language)),
            "resultCode": project.result_language or project.language,
            "speakers": [{"id": s.id, "name": s.name, "voice": s.voice} for s in project.speakers],
            "outputs": list(project.outputs), "source": project.source,
            "sourceUrl": self._media_url(project.source), "newUrl": self._media_url(new_media),
            "hasVideo": jobs.ext_of(project.source) in jobs.VIDEO_EXTS,
            "elsewhere": project.status in (STATUS_RUNNING, STATUS_QUEUED) and not self._is_active(),
            "settingsDiffer": bool(jobs.settings_changes(project, self._studio.settings)),
        }

    @Property(bool, notify=projectChanged)
    def active(self) -> bool:
        """True while the project runs or waits, so it can't be edited."""
        return self._is_active()

    @Property(bool, notify=projectChanged)
    def editable(self) -> bool:
        """True when there are lines the user may change now."""
        return self._can_edit()

    @Slot(float, result=int)
    def lineAt(self, milliseconds: float) -> int:
        """The row being said at a position of the player, or -1."""
        return self._lines.at(milliseconds / 1000)

    @Slot(str, result=bool)
    def open(self, project_id: str) -> bool:
        """Show a project."""
        try:
            self._show(self._store.load(project_id))
        except ValueError as error:
            self.notice.emit(str(error))
            return False
        return True

    @Slot()
    def close(self) -> None:
        """Show no project."""
        self._project = None
        self._lines.replace([])
        self.projectChanged.emit()

    # ── Edits ────────────────────────────────────────────────────────────────

    @Slot(int, str, str, int)
    def setLine(self, row: int, original: str, result: str, speaker: int) -> None:
        """Take what was typed for a line. A corrected original is translated again, unless its
        result was written anew with it."""
        line = self._line(row)
        if line is None:
            return
        assert self._project is not None
        changed = line.set_text(original)
        if self._project.has_result_text:
            changed |= line.set_result(result)
        changed |= line.set_speaker(speaker)
        if changed:
            self._keep(row)

    @Slot(int)
    def sayAgain(self, row: int) -> None:
        """Have one line spoken anew, leaving every other line as it is."""
        line = self._line(row)
        if line is not None:
            line.take += 1
            self._keep(row)
            self.update()

    @Slot(int, str)
    def renameSpeaker(self, speaker: int, name: str) -> None:
        """Give a speaker a name."""
        name = " ".join(name.split())[:60]
        entry = self._speaker(speaker) if name else None
        if entry is not None and entry.name != name:
            entry.name = name
            self._save()

    @Slot(int, str)
    def setSpeakerVoice(self, speaker: int, voice: str) -> None:
        """Choose who speaks for one speaker ("" follows the project's voice)."""
        entry = self._speaker(speaker)
        if entry is not None and entry.voice != voice:
            entry.voice = voice
            self._save(edited=True)

    @Slot(str, "QVariant")
    def setOption(self, key: str, value: Any) -> None:
        """Change one of the project's options, for its next run."""
        project = self._current()
        if project is not None and jobs.set_project_option(project, key, plain_value(value)):
            self._save()

    @Slot()
    def useSettings(self) -> None:
        """Give the project the models, quality, and speed that Settings has now."""
        project = self._current()
        if project is not None and jobs.use_settings(project, self._studio.settings):
            self._save()

    # ── Actions ──────────────────────────────────────────────────────────────

    @Slot()
    def update(self) -> None:
        """Start, continue, or apply the edits."""
        project = self._current()
        if project is None:
            return
        problem = jobs.studio_problem(
            project.goal, project.options, [str(project.options.get("text_path") or "")],
            [s.voice for s in project.speakers],
        )
        if problem:
            self.notice.emit(problem)
        else:
            self._studio.run(project.id)

    @Slot(list, bool)
    def exportSubtitles(self, formats: list, original: bool) -> None:
        """Write the lines as subtitle files, in the original words or the new ones."""
        if self._project is None or not formats:
            return
        notes: list[str] = []
        try:
            files = export_subtitles(self._project, self._lines.lines, [str(f) for f in formats], notes.append, original)
        except (OSError, ValueError) as error:
            _log.warning("Export failed: %r", error)
            self.notice.emit("The subtitles couldn't be saved. Check that the folder can be written.")
            return
        if files:
            self.notice.emit(f"Saved {plural(len(files), 'file')} in {os.path.dirname(files[0])}.")
        elif notes:
            self.notice.emit(notes[0])

    # ── Internal ─────────────────────────────────────────────────────────────

    def _is_active(self) -> bool:
        return self._project is not None and self._studio.isActive(self._project.id)

    def _can_edit(self) -> bool:
        return self._is_free() and bool(self._lines.lines)

    def _is_free(self) -> bool:
        """True when a project is open that nothing works on, here or on the command line."""
        return self._project is not None and not self._is_active() and not self._store.in_use(self._project.id)

    def _current(self) -> Optional[Project]:
        """The open project as it is on disk, where the command line may have changed it since it was
        shown; None when it can't be changed now."""
        if self._project is None or self._is_active():
            return None
        if self._store.in_use(self._project.id):
            self.notice.emit(IN_USE)
            return None
        try:
            saved = self._store.load(self._project.id)
            if saved.updated != self._project.updated:
                self._show(saved)
        except ValueError as error:
            self.notice.emit(str(error))
            return None
        return self._project

    def _line(self, row: int) -> Optional[Line]:
        """The line a user's edit is for, or None when it can't be edited now."""
        shown = self._lines.lines[row] if 0 <= row < len(self._lines.lines) else None
        if shown is None or self._current() is None:
            return None
        line = self._lines.lines[row] if row < len(self._lines.lines) else None
        if line is None or (line.start, line.end) != (shown.start, shown.end):
            self.notice.emit("The project's text was made again meanwhile, so that change wasn't kept.")
            return None
        return line

    def _speaker(self, number: int) -> Optional[Speaker]:
        """The speaker a user's edit is for, or None when it can't be edited now."""
        project = self._current()
        return next((s for s in project.speakers if s.id == number), None) if project else None

    def _keep(self, row: int) -> None:
        """Save an edited line."""
        assert self._project is not None
        self._lines.put(row, self._lines.lines[row])
        try:
            self._store.save_lines(self._project, self._lines.lines)
        except OSError as error:
            _log.warning("Line %d couldn't be saved: %r", row, error)
            self.notice.emit("The change couldn't be saved. Check the free space on the drive.")
        self._save(edited=True)

    def _save(self, edited: bool = False) -> None:
        """Save the project; `edited` when a line or a speaker's voice changed."""
        assert self._project is not None
        if edited:
            self._project.mark_edited()
        try:
            self._store.save(self._project)
        except OSError as error:
            _log.warning("Project %s couldn't be saved: %r", self._project.id, error)
            self.notice.emit("The change couldn't be saved. Check the free space on the drive.")
        self.projectChanged.emit()

    def _show(self, project: Project) -> None:
        same = self._project is not None and self._project.id == project.id
        self._project = project
        lines = self._store.lines(project.id)
        if lines or not same:
            self._lines.replace(lines)
        self.projectChanged.emit()

    def _on_updated(self, project_id: str) -> None:
        """The open project's state changed on disk."""
        if project_id == self.projectId:
            self.open(project_id)

    def _on_line(self, project_id: str, line_id: int, text: str, kind: str, start: float, end: float) -> None:
        """Show a line of the running project as soon as it is made."""
        count = len(self._lines.lines)
        if self._project is None or project_id != self._project.id or not 0 <= line_id <= count:
            return
        if line_id == count:
            if kind != "transcript":
                return
            self._lines.put(line_id, Line(line_id, start, end, text))
        elif kind == "transcript":
            self._lines.lines[line_id].text = text
            self._lines.put(line_id, self._lines.lines[line_id])
        elif not self._lines.lines[line_id].edited:
            self._lines.lines[line_id].result = text
            self._lines.put(line_id, self._lines.lines[line_id])

    @staticmethod
    def _media_url(path: str) -> str:
        """The player's URL for a file, or "" when it isn't there or has no sound to play."""
        if not path or jobs.ext_of(path) not in jobs.MEDIA_EXTS or not os.path.isfile(path):
            return ""
        return QUrl.fromLocalFile(path).toString()
