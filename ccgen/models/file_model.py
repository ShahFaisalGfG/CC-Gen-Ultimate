# file_model.py - QAbstractListModel backing the QML file queue
#
# The queue shows what is happening first: the file being processed, then the files that failed,
# then the files still to come, then the finished ones, each group in the order the files were
# added. The rows stay sorted that way, so a file whose status changes group moves alone, as one
# row move found by bisection, and the list keeps its scroll position, current row, and hover.
#
# Built to stay responsive with thousands of rows: duplicate checks and row lookups use a
# path-key index, additions arrive as one batched insert, bulk removals rebuild the list in a
# single pass, and selection lives on each row so moving or removing rows never has to renumber
# a selection set.

import bisect
import logging
import os
from typing import Any, Optional

from PySide6.QtCore import (
    Property,
    QAbstractItemModel,
    QAbstractListModel,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    Signal,
    Slot,
)

from ccgen.config.capabilities import language_from_filename
from ccgen.core.jobs import (
    AUDIO_EXTS,
    SUBTITLE_EXTS,
    SUPPORTED_EXTS,
    VIDEO_EXTS,
    effective_language,
    has_text,
    kind_of,
)
from ccgen.utils.helpers import format_bytes

__all__ = [
    "AUDIO_EXTS", "MediaFileModel", "STATUS_CANCELLED", "STATUS_DONE", "STATUS_ERROR", "STATUS_PENDING",
    "STATUS_PROCESSING", "STATUS_SKIPPED", "SUBTITLE_EXTS", "SUPPORTED_EXTS", "VIDEO_EXTS", "effective_language",
    "has_text",
]

_log = logging.getLogger(__name__)

_UserRole = Qt.ItemDataRole.UserRole

STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_DONE = "done"
STATUS_ERROR = "error"
STATUS_CANCELLED = "cancelled"
# Not run because its results were already there and the user chose to keep them.
STATUS_SKIPPED = "skipped"

# The queue's groups, top first: the file being processed, the files that failed, the files still to
# come (a cancelled file runs again with the next run), and the finished ones (a skipped file kept
# the results it had). Each group keeps the order the files were added in.
_GROUPS = {
    STATUS_PROCESSING: 0, STATUS_ERROR: 1, STATUS_PENDING: 2, STATUS_CANCELLED: 2, STATUS_DONE: 3,
    STATUS_SKIPPED: 3,
}
_TO_COME = _GROUPS[STATUS_PENDING]
# More rows than this changing group at once (a new run over many failed or skipped files) are put
# in place with one layout change, where a move each would hold the window up.
_MAX_MOVES = 64
# The parameter types of the layout signals' overloads that carry a LayoutChangeHint.
_LAYOUT_SIGNATURE = ("QList<QPersistentModelIndex>", "QAbstractItemModel::LayoutChangeHint")


def _place(item: dict[str, Any]) -> tuple[int, int]:
    """Where a row sorts: its status group, then the order it was added in."""
    return _GROUPS.get(item["status"], _TO_COME), item["order"]


def _run_reset() -> dict[str, Any]:
    """A file's run state at the start of a run: pending, with no progress, messages, or results."""
    return {"status": STATUS_PENDING, "progress": 0.0, "message": "", "outputs": [], "detail": ""}


class MediaFileModel(QAbstractListModel):
    """List model that exposes media file metadata and processing status to QML."""

    NameRole      = _UserRole + 1
    PathRole      = _UserRole + 2
    SizeRole      = _UserRole + 3
    ExtRole       = _UserRole + 4
    SelectedRole  = _UserRole + 5
    StatusRole    = _UserRole + 6
    KindRole      = _UserRole + 7
    ProgressRole  = _UserRole + 8
    MessageRole   = _UserRole + 9
    FolderRole    = _UserRole + 10
    OutputsRole   = _UserRole + 11
    LanguageRole  = _UserRole + 12
    CompanionRole = _UserRole + 13
    ChosenLanguageRole = _UserRole + 14
    # The original error text of a failed file (or its warnings), for "Copy details".
    DetailRole    = _UserRole + 15

    countChanged      = Signal(int)
    totalSizeChanged  = Signal()
    selectionChanged  = Signal()
    statusCountsChanged = Signal()
    # A row's language or paired subtitle changed, which can change whether it can run.
    inputsChanged     = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._files: list[dict[str, Any]] = []
        # Path key -> row, kept in step with _files so lookups by path never scan the list.
        self._rows: dict[str, int] = {}
        self._total_bytes: int = 0
        self._selected_count = 0
        # The next row's place in the order files were added (each row's "order").
        self._next_order = 0

    # ── QAbstractListModel interface ─────────────────────────────────────────

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:
        return len(self._files)

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._files):
            return None
        item = self._files[index.row()]
        match role:
            case self.NameRole:     return item["name"]
            case self.PathRole:     return item["path"]
            case self.SizeRole:     return item["size"]
            case self.ExtRole:      return item["ext"]
            case self.StatusRole:   return item["status"]
            case self.SelectedRole: return item["selected"]
            case self.KindRole:     return item["kind"]
            case self.ProgressRole: return item["progress"]
            case self.MessageRole:  return item["message"]
            case self.FolderRole:   return item["folder"]
            case self.OutputsRole:  return item["outputs"]
            case self.LanguageRole: return item["language"]
            case self.CompanionRole: return item["companion"]
            case self.ChosenLanguageRole: return item["chosen_language"]
            case self.DetailRole: return item["detail"]
        if role == Qt.ItemDataRole.DisplayRole:
            return item["name"]
        return None

    def roleNames(self) -> dict:
        return {
            self.NameRole:     b"name",
            self.PathRole:     b"path",
            self.SizeRole:     b"size",
            self.ExtRole:      b"ext",
            self.SelectedRole: b"selected",
            self.StatusRole:   b"status",
            self.KindRole:     b"kind",
            self.ProgressRole: b"progress",
            self.MessageRole:  b"message",
            self.FolderRole:   b"folder",
            self.OutputsRole:  b"outputs",
            self.LanguageRole: b"language",
            self.CompanionRole: b"companion",
            self.ChosenLanguageRole: b"chosenLanguage",
            self.DetailRole: b"detail",
        }

    # ── Adding rows ──────────────────────────────────────────────────────────

    @Slot(list)
    def addFiles(self, paths: list) -> None:
        """Add files by path, skipping duplicates, missing files, and unreadable entries."""
        items = []
        seen: set[str] = set()
        for path in paths:
            norm = os.path.normpath(str(path))
            key = os.path.normcase(norm)
            if key in self._rows or key in seen or not os.path.isfile(norm):
                continue
            try:
                size = os.path.getsize(norm)
            except OSError:
                size = 0
            seen.add(key)
            items.append(self._make_item(norm, size))
        self._insert(items)

    def addScanned(self, entries: list) -> int:
        """Add (path, size) pairs from a folder scan in one insert. Returns how many were new."""
        items = []
        seen: set[str] = set()
        for path, size in entries:
            norm = os.path.normpath(path)
            key = os.path.normcase(norm)
            if key in self._rows or key in seen:
                continue
            seen.add(key)
            items.append(self._make_item(norm, int(size)))
        self._insert(items)
        return len(items)

    # ── Removing rows ────────────────────────────────────────────────────────

    @Slot(int)
    def removeAt(self, row: int) -> None:
        """Remove the item at the given row index (a file being processed is kept)."""
        if 0 <= row < len(self._files) and self._files[row]["status"] != STATUS_PROCESSING:
            self.beginRemoveRows(QModelIndex(), row, row)
            self._forget(self._files.pop(row))
            self._reindex()
            self.endRemoveRows()
            self._emit_all_changed()

    @Slot()
    def removeSelected(self) -> None:
        """Remove all selected items except one that is being processed."""
        self._remove_where(lambda item: item["selected"] and item["status"] != STATUS_PROCESSING)

    @Slot()
    def removeFinished(self) -> None:
        """Remove every file that finished successfully."""
        self._remove_where(lambda item: item["status"] == STATUS_DONE)

    @Slot()
    def clearAll(self) -> None:
        """Remove all items except one that is being processed."""
        self._remove_where(lambda item: item["status"] != STATUS_PROCESSING)

    # ── Selection ────────────────────────────────────────────────────────────

    @Slot(int)
    def toggleSelection(self, row: int) -> None:
        """Toggle the selected state of a single item."""
        if 0 <= row < len(self._files):
            self._set_selected(row, not self._files[row]["selected"])
            self.selectionChanged.emit()

    @Slot()
    def selectAll(self) -> None:
        """Select all items."""
        self._select_rows(set(range(len(self._files))))

    @Slot()
    def clearSelection(self) -> None:
        """Deselect all items."""
        self._select_rows(set())

    @Slot(int)
    def setSingle(self, row: int) -> None:
        """Deselect all, then select only the given row."""
        if 0 <= row < len(self._files):
            self._select_rows({row})

    @Slot(int, int)
    def selectRange(self, anchor: int, target: int) -> None:
        """Replace selection with all rows between anchor and target (inclusive)."""
        lo = max(0, min(anchor, target))
        hi = min(len(self._files) - 1, max(anchor, target))
        self._select_rows(set(range(lo, hi + 1)))

    # ── Run state ────────────────────────────────────────────────────────────

    @Slot(int, str)
    def setStatus(self, row: int, status: str) -> None:
        """Update the processing status of a single item."""
        if 0 <= row < len(self._files):
            self._update(row, status=status)

    def set_run_state(
        self,
        path: str,
        status: Optional[str] = None,
        progress: Optional[float] = None,
        message: Optional[str] = None,
        outputs: Optional[list[str]] = None,
        detail: Optional[str] = None,
    ) -> None:
        """Update one file's run state by path; unknown paths (removed rows) are ignored."""
        row = self._row_of(path)
        if row < 0:
            return
        fields: dict[str, Any] = {}
        if status is not None:
            fields["status"] = status
        if progress is not None:
            fields["progress"] = progress
        if message is not None:
            fields["message"] = message
        if outputs is not None:
            fields["outputs"] = outputs
        if detail is not None:
            fields["detail"] = detail
        self._update(row, **fields)

    @Slot(int, str)
    def setCompanion(self, row: int, path: str) -> None:
        """Pair a media row with the subtitle file it speaks ("" clears the pairing)."""
        if 0 <= row < len(self._files):
            companion = os.path.normpath(path) if path else ""
            # The row speaks the new subtitle, so its language comes from that file's name.
            self._update(
                row, companion=companion, language=language_from_filename(companion) if companion else "",
                chosen_language="",
            )

    @Slot(int, str)
    def setChosenLanguage(self, row: int, language: str) -> None:
        """Set the language the user picked for a row's text ("" goes back to the known one).

        When the row is part of a selection, every selected row with text gets it, so a folder
        of unlabelled subtitles is set in one go.
        """
        if not 0 <= row < len(self._files):
            return
        rows = [row]
        if self._files[row]["selected"] and self._selected_count > 1:
            rows = [r for r, item in enumerate(self._files) if item["selected"] and has_text(item)]
        changed = [r for r in rows if self._files[r]["chosen_language"] != language]
        for r in changed:
            self._files[r]["chosen_language"] = language
        if changed:
            self.dataChanged.emit(self.index(changed[0]), self.index(changed[-1]), [self.ChosenLanguageRole])
            self.inputsChanged.emit()

    def set_companion(self, path: str, companion: str, language: str = "") -> None:
        """Pair the row for `path` with a subtitle file, optionally recording its language."""
        row = self._row_of(path)
        if row >= 0:
            self.setCompanion(row, companion)
            if language:
                self._update(row, language=language)

    def set_language(self, path: str, language: str) -> None:
        """Record the language of a file's text (detected, or known from where it came from)."""
        row = self._row_of(path)
        if row >= 0 and language:
            self._update(row, language=language)

    def item(self, path: str) -> Optional[dict[str, Any]]:
        """A copy of the row for `path`, or None when it is no longer in the queue."""
        row = self._row_of(path)
        return dict(self._files[row]) if row >= 0 else None

    def runnable_paths(self) -> list[str]:
        """Paths a new run should process, in the order they were added: unfinished files, or every
        file when all are done."""
        added = sorted(self._files, key=lambda item: item["order"])
        unfinished = [f["path"] for f in added if f["status"] != STATUS_DONE]
        return unfinished or [f["path"] for f in added]

    def reset_for_run(self, paths: list[str]) -> None:
        """Mark the given files pending with cleared progress and messages, among the files still to come."""
        rows = [row for row in map(self._row_of, paths) if row >= 0]
        if sum(1 for row in rows if _place(self._files[row])[0] != _TO_COME) > _MAX_MOVES:
            self._regroup_all(rows)
            return
        for path in paths:
            # A row that moves shifts others, so each file is found again by its path.
            self.set_run_state(path, **_run_reset())

    # ── Query API ────────────────────────────────────────────────────────────

    @Property(int, notify=countChanged)
    def count(self) -> int:
        """Total number of files in the queue."""
        return len(self._files)

    @Property(str, notify=totalSizeChanged)
    def totalSize(self) -> str:
        """Formatted combined size of all files."""
        return format_bytes(float(self._total_bytes))

    @Property(int, notify=selectionChanged)
    def selectedCount(self) -> int:
        """Number of currently selected items."""
        return self._selected_count

    @Property(int, notify=statusCountsChanged)
    def doneCount(self) -> int:
        """Number of files that finished successfully."""
        return sum(1 for f in self._files if f["status"] == STATUS_DONE)

    @Property(int, notify=statusCountsChanged)
    def failedCount(self) -> int:
        """Number of files whose last run failed."""
        return sum(1 for f in self._files if f["status"] == STATUS_ERROR)

    @Property(int, notify=statusCountsChanged)
    def runnableCount(self) -> int:
        """How many files the next Start would process (see runnable_paths)."""
        unfinished = sum(1 for f in self._files if f["status"] != STATUS_DONE)
        return unfinished or len(self._files)

    @Slot(result=list)
    def getPaths(self) -> list:
        """Return a list of all file paths in the model."""
        return [f["path"] for f in self._files]

    @Slot(str, result=int)
    def rowOf(self, path: str) -> int:
        """The row of a file in the queue, or -1."""
        return self._row_of(path)

    @Slot(int, result="QVariantMap")
    def rowAt(self, row: int) -> dict:
        """The row's path, kind, outputs, and companion, for menus acting on one file."""
        if not 0 <= row < len(self._files):
            return {}
        item = self._files[row]
        return {
            key: item[key]
            for key in ("path", "kind", "status", "outputs", "companion", "language", "chosen_language", "message",
                        "detail")
        }

    # ── Internal helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _make_item(path: str, size_bytes: int) -> dict[str, Any]:
        """Build a file metadata dict for a given path."""
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        kind = kind_of(path)
        return {
            "name": name,
            "path": path,
            "folder": os.path.dirname(path),
            "size": format_bytes(float(size_bytes)),
            "bytes": size_bytes,
            "ext": ext.lstrip(".").upper() or "FILE",
            "kind": kind,
            "status": STATUS_PENDING,
            "progress": 0.0,
            "message": "",
            "outputs": [],
            "selected": False,
            # Language of the file's text: from its name (movie_en.srt), a detection, or a hand-off.
            "language": language_from_filename(path) if kind == "subtitle" else "",
            # The language the user picked for the text, overriding "language" ("" for Auto).
            "chosen_language": "",
            # For dubbing: the subtitle file a media row speaks.
            "companion": "",
            "detail": "",
            # Its place in the order files were added (set when it joins the queue).
            "order": 0,
        }

    def _insert(self, items: list[dict[str, Any]]) -> None:
        """Add prepared rows with a single model insert, after the files still to come."""
        if not items:
            return
        for item in items:
            item["order"] = self._next_order
            self._next_order += 1
        # New files are pending and come last in that group: above the finished files.
        first = bisect.bisect_left(self._files, _place(items[0]), key=_place)
        self.beginInsertRows(QModelIndex(), first, first + len(items) - 1)
        self._files[first:first] = items
        self._total_bytes += sum(item["bytes"] for item in items)
        self._index_rows(first, len(self._files))
        self.endInsertRows()
        self.countChanged.emit(len(self._files))
        self.totalSizeChanged.emit()
        self.statusCountsChanged.emit()

    def _remove_where(self, predicate) -> None:
        """Drop every row matching predicate in one pass and one model reset."""
        keep = [item for item in self._files if not predicate(item)]
        if len(keep) == len(self._files):
            return
        self.beginResetModel()
        self._files = keep
        self._reindex()
        self._total_bytes = sum(item["bytes"] for item in keep)
        self._selected_count = sum(1 for item in keep if item["selected"])
        self.endResetModel()
        self._emit_all_changed()

    def _forget(self, item: dict[str, Any]) -> None:
        """Update bookkeeping for one removed row (call _reindex() afterwards)."""
        self._total_bytes -= item["bytes"]
        if item["selected"]:
            self._selected_count -= 1

    def _emit_all_changed(self) -> None:
        """Notify QML that counts, size, selection, and status totals may have changed."""
        self.countChanged.emit(len(self._files))
        self.totalSizeChanged.emit()
        self.selectionChanged.emit()
        self.statusCountsChanged.emit()

    def _set_selected(self, row: int, selected: bool) -> None:
        """Set one row's selection flag and notify its delegate."""
        item = self._files[row]
        if item["selected"] != selected:
            item["selected"] = selected
            self._selected_count += 1 if selected else -1
            idx = self.index(row)
            self.dataChanged.emit(idx, idx, [self.SelectedRole])

    def _select_rows(self, rows: set[int]) -> None:
        """Make exactly `rows` selected, emitting one change range for the affected span."""
        changed = [
            row for row, item in enumerate(self._files) if item["selected"] != (row in rows)
        ]
        for row in changed:
            self._files[row]["selected"] = row in rows
        self._selected_count = len(rows)
        if changed:
            self.dataChanged.emit(self.index(changed[0]), self.index(changed[-1]), [self.SelectedRole])
        self.selectionChanged.emit()

    def _update(self, row: int, **fields: Any) -> None:
        """Apply field changes to one row and notify exactly the roles that changed."""
        role_for = {
            "status": self.StatusRole, "progress": self.ProgressRole,
            "message": self.MessageRole, "outputs": self.OutputsRole,
            "language": self.LanguageRole, "companion": self.CompanionRole,
            "chosen_language": self.ChosenLanguageRole, "detail": self.DetailRole,
        }
        item = self._files[row]
        roles = [role_for[k] for k, v in fields.items() if item.get(k) != v]
        if not roles:
            return
        group = _place(item)[0]
        item.update(fields)
        if _place(item)[0] != group:
            row = self._move_into_place(row)
        idx = self.index(row)
        self.dataChanged.emit(idx, idx, roles)
        if "status" in fields:
            self.statusCountsChanged.emit()
        if {self.LanguageRole, self.CompanionRole, self.ChosenLanguageRole} & set(roles):
            self.inputsChanged.emit()

    def _row_of(self, path: str) -> int:
        """Return the row of a path, or -1 when it is no longer in the queue."""
        return self._rows.get(os.path.normcase(os.path.normpath(path)), -1)

    def _reindex(self) -> None:
        """Rebuild the path-to-row index after rows were removed."""
        self._rows = {os.path.normcase(item["path"]): row for row, item in enumerate(self._files)}

    def _index_rows(self, start: int, stop: int) -> None:
        """Bring the path-to-row index up to date for rows start to stop (exclusive) after they moved."""
        for row in range(start, stop):
            self._rows[os.path.normcase(self._files[row]["path"])] = row

    def _move_into_place(self, row: int) -> int:
        """Move a row whose status changed group to its place, as one row move; returns its new row.

        The other rows are still in order, so the place is found by bisection on either side of it.
        """
        key = _place(self._files[row])
        if row > 0 and key < _place(self._files[row - 1]):
            target = bisect.bisect_left(self._files, key, 0, row, key=_place)
        elif row + 1 < len(self._files) and _place(self._files[row + 1]) < key:
            # Counted once the row has left its place.
            target = bisect.bisect_left(self._files, key, row + 1, len(self._files), key=_place) - 1
        else:
            return row
        # Qt names the row the moved one goes in front of, counted before the move.
        destination = target if target < row else target + 1
        if not self.beginMoveRows(QModelIndex(), row, row, QModelIndex(), destination):
            _log.error("Qt refused to move queue row %d to %d", row, target)
            return row
        self._files.insert(target, self._files.pop(row))
        self._index_rows(min(row, target), max(row, target) + 1)
        self.endMoveRows()
        return target

    def _regroup_all(self, rows: list[int]) -> None:
        """Mark many rows pending for a new run and sort the queue again with one layout change.

        Not a reset: views keep their scroll position, and the rows' persistent indexes follow them.
        """
        # The overloads that carry a hint: a sort hint lets a QML view refresh its rows in place, where a
        # plain layout change makes it start over like a reset. (PySide's stubs don't list a signal's
        # overloads, which PySide picks by parameter types.)
        hint = QAbstractItemModel.LayoutChangeHint.VerticalSortHint
        self.layoutAboutToBeChanged[_LAYOUT_SIGNATURE].emit([], hint)  # type: ignore[index]
        before = list(self._files)
        persistent = self.persistentIndexList()
        for row in rows:
            self._files[row].update(_run_reset())
        self._files.sort(key=_place)
        self._reindex()
        new_row = {id(item): row for row, item in enumerate(self._files)}
        self.changePersistentIndexList(
            persistent, [self.index(new_row[id(before[index.row()])]) for index in persistent]
        )
        self.layoutChanged[_LAYOUT_SIGNATURE].emit([], hint)  # type: ignore[index]
        self.statusCountsChanged.emit()

