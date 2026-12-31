# voices_ctrl.py - the Voices page: the user's saved voices and the stock voices, heard and managed
#
# A saved voice comes from the microphone, a recording, or a speaker of a project, and every one of
# the three runs as the same API job. Stock voices speak one sentence the first time they are
# played, which downloads the voice when it isn't on this PC yet; the sound is kept for next time.

import logging
import os
from typing import Any, Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from ccgen.config.capabilities import language_name
from ccgen.config.defaults import DubbingDefaults
from ccgen.config.licences import non_commercial_note
from ccgen.config.voices import (
    ENGINE_LABELS,
    ENGINE_PIPER,
    KOKORO_LICENCE_URL,
    PIPER_CARD_URL,
    USE_LABELS,
    VoiceOption,
    stock_voices,
    voice_by_key,
)
from ccgen.controllers.api_client import ApiClient
from ccgen.controllers.file_work import FileWork
from ccgen.controllers.job_runner import JobRunner
from ccgen.core.errors import describe
from ccgen.core.jobs import MEDIA_EXTS, ext_of
from ccgen.core.projects import GOAL_DUB
from ccgen.core.voice_file import VOICE_EXT
from ccgen.core.voice_library import LIBRARY_PREFIX, VoiceLibrary
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.helpers import DOT, file_title, to_local_path

_log = logging.getLogger(__name__)


class VoicesController(QObject):
    """Lists, plays, saves, renames, and removes voices."""

    voicesChanged = Signal()
    busyChanged = Signal()
    notice = Signal(str)
    # A sound to play now, for the page's player: (voice key, file URL).
    playRequested = Signal(str, str)
    # A voice was added to the library: (its key, where it came from, what to know about it).
    saved = Signal(str, str, list)
    # A voice couldn't be saved; what was entered is still there for another try.
    saveFailed = Signal()

    def __init__(self, base_url: str, library: Optional[VoiceLibrary] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.library = library or VoiceLibrary()
        self._runner_api = ApiClient(base_url, self)
        self._runner = JobRunner(lambda: self._runner_api, self)
        self._runner.changed.connect(self.busyChanged)
        self._runner.finished.connect(self._on_finished)
        # What the running job is for: ("sample", voice key) or ("save", its source).
        self._work = ("", "")
        self._filing: Optional[FileWork] = None
        self._saved = self._read_saved()

    # ── Lists ────────────────────────────────────────────────────────────────

    @Property(list, notify=voicesChanged)
    def savedVoices(self) -> list:
        """The user's own voices by name."""
        return self._saved

    def saved_rows(self) -> list[dict[str, Any]]:
        """savedVoices for other controllers."""
        return self._saved

    @Slot(str, result=list)
    def stockVoices(self, language: str) -> list:
        """The stock voices that speak a language, the most natural first."""
        return [self._stock_row(v) for v in stock_voices(language)]

    @Slot(str, result=str)
    def nameOf(self, key: str) -> str:
        """What to call a voice named in a project or in settings."""
        if key.startswith(LIBRARY_PREFIX):
            return next((v["name"] for v in self._saved if v["key"] == key), "A voice you removed")
        option = voice_by_key(key)
        return option.name if option else ""

    def languageOf(self, key: str) -> str:
        """The language a saved voice was recorded in ("" for a voice that is gone)."""
        return next((v["code"] for v in self._saved if v["key"] == key), "")

    def has_consent(self, key: str) -> bool:
        """True when a saved voice's owner agreed aloud to its use outside the app."""
        return any(v["consent"] for v in self._saved if v["key"] == key)

    @Slot(str, str, bool, result=list)
    def choices(self, goal: str, language: str, for_speaker: bool) -> list:
        """The voices to offer for a goal: automatic ones, the user's own, then the language's stock
        voices. `for_speaker` offers a single speaker the project's voice in place of Automatic."""
        rows = [("Same as the project", "")] if for_speaker else []
        if goal == GOAL_DUB:
            rows += [] if for_speaker else [("Automatic", DubbingDefaults.VOICE_AUTO)]
            rows.append(("The original speaker's voice", DubbingDefaults.VOICE_ORIGINAL))
        rows.append(("Best stock voice", DubbingDefaults.VOICE_STOCK))
        rows += [(f"{v['name']} (saved)", v["key"]) for v in self._saved]
        rows += [(f"{v.name} - {v.detail}", v.key) for v in stock_voices(language)]
        return [{"label": label, "code": code} for label, code in rows]

    # ── Playing ──────────────────────────────────────────────────────────────

    @Slot(str)
    def play(self, key: str) -> None:
        """Play a voice; a stock voice speaks its sentence first if it never did."""
        if key.startswith(LIBRARY_PREFIX):
            path = next((v["path"] for v in self._saved if v["key"] == key), "")
        else:
            path = self._sample_path(key)
        if path and os.path.isfile(path):
            self.playRequested.emit(key, QUrl.fromLocalFile(path).toString())
        elif voice_by_key(key) is not None:
            self._start(("sample", key), {"task": "voice_sample", "voice": key})
        else:
            self.notice.emit("That voice's recording is missing.")

    @Slot(str, result=str)
    def sampleUrl(self, key: str) -> str:
        """A saved voice's recording as a URL ("" for a voice that is gone)."""
        path = next((v["path"] for v in self._saved if v["key"] == key), "")
        return QUrl.fromLocalFile(path).toString() if path else ""

    # ── Saving a voice ───────────────────────────────────────────────────────

    @Property(str, constant=True)
    def recordingFilter(self) -> str:
        """The files a voice can be taken from, for a file picker."""
        return f"Video and audio ({' '.join(f'*{ext}' for ext in sorted(MEDIA_EXTS))})"

    @Slot(str, str, result=str)
    def nameProblem(self, name: str, key: str) -> str:
        """Why a voice can't be called this ("" when it can); `key` is the voice being renamed."""
        try:
            self.library.checked_name(name, key.removeprefix(LIBRARY_PREFIX))
        except ValueError as error:
            return str(error)
        return ""

    @Slot(str, str, bool)
    def saveFromFile(self, url: str, name: str, permission: bool) -> None:
        """Save the voice in a recording."""
        path = to_local_path(url)
        if ext_of(path) not in MEDIA_EXTS or not os.path.isfile(path):
            self.notice.emit("Choose a video or audio file.")
            return
        self._start(("save", "file"), self._save_body(path, name, permission, "file"))

    @Slot(str, str, int, str, bool)
    def saveSpeaker(self, project_id: str, source: str, speaker: int, name: str, permission: bool) -> None:
        """Save the voice of one speaker of a project."""
        body = self._save_body(source, name, permission, "project")
        self._start(("save", "project"), {**body, "project": project_id, "speaker": speaker})

    @Slot(str, str, result=bool)
    def rename(self, key: str, name: str) -> bool:
        """Give a saved voice another name."""
        try:
            self.library.rename(key, name)
        except (OSError, ValueError) as error:
            self.notice.emit(describe(error).message)
            return False
        self.reload()
        return True

    @Slot(str)
    def remove(self, key: str) -> None:
        """Delete a saved voice. Finished files made with it stay as they are."""
        try:
            self.library.remove(key)
        except (OSError, ValueError) as error:
            _log.warning("Voice %s couldn't be removed: %r", key, error)
            self.notice.emit("The voice couldn't be removed. Stop playing it, then try again.")
        self.reload()

    # ── Voices as files ──────────────────────────────────────────────────────

    @Slot(str, result=str)
    def fileName(self, key: str) -> str:
        """What to call a saved voice's file."""
        return file_title(self.nameOf(key), "voice") + VOICE_EXT

    @Slot(str, str)
    def exportTo(self, key: str, url: str) -> None:
        """Save one voice, with its recording, words, and consent, as the file the user chose."""
        path = to_local_path(url)
        if not path.lower().endswith(VOICE_EXT):
            path += VOICE_EXT
        name = self.nameOf(key)

        def write() -> str:
            self.library.export(key, path)
            note = non_commercial_note(self.library.get(key).engines)
            return " ".join(filter(None, [f"{name} is saved as {os.path.basename(path)}. Whoever has the file can speak "
                                          "with this voice.", note]))

        self._start_filing(FileWork(write, path))

    @Slot(list)
    def importFiles(self, urls: list) -> None:
        """Add the voices in files that exportTo or `ccgen voices export` wrote."""
        paths = [to_local_path(url) for url in urls]

        def read() -> str:
            added, problems = [], []
            for path in paths:
                try:
                    added.append(self.library.add_file(path).name)
                except (OSError, ValueError) as error:
                    _log.warning("The voice in %s couldn't be added: %r", path, error)
                    problems.append(describe(error, path).message)
            return " ".join([f"{', '.join(added)} added to your voices."] * bool(added) + problems)

        if paths:
            self._start_filing(FileWork(read, paths[0]))

    @Property(bool, notify=busyChanged)
    def filing(self) -> bool:
        """True while a voice's file is written or read."""
        return self._filing is not None

    def _start_filing(self, work: FileWork) -> None:
        if self._filing:
            return
        self._filing = work
        work.signals.ended.connect(self._on_filed)
        self.busyChanged.emit()
        work.start()

    @Slot(object, str)
    def _on_filed(self, message: Any, error: str) -> None:
        self._filing = None
        self.busyChanged.emit()
        self.reload()
        self.notice.emit(error or message)

    # ── Jobs ─────────────────────────────────────────────────────────────────

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        """True while a voice is being saved or made ready to play."""
        return self._runner.active

    @Property(str, notify=busyChanged)
    def busyKey(self) -> str:
        """The stock voice being made ready to play ("" when none is)."""
        return self._work[1] if self._runner.active and self._work[0] == "sample" else ""

    @Property(bool, notify=busyChanged)
    def saving(self) -> bool:
        """True while a voice is being saved."""
        return self._runner.active and self._work[0] == "save"

    @Property(str, notify=busyChanged)
    def stage(self) -> str:
        """What the running job is doing."""
        return self._runner.stage if self._runner.active else ""

    @Slot()
    def cancel(self) -> None:
        """Stop saving or preparing a voice."""
        self._runner.cancel()

    def _start(self, work: tuple[str, str], body: dict[str, Any]) -> None:
        if self._runner.active:
            self.notice.emit("Another voice is still being prepared.")
            return
        self._work = work
        self._runner.start(body)

    def _on_finished(self, event: dict[str, Any]) -> None:
        kind, about = self._work
        self._work = ("", "")
        self.busyChanged.emit()
        if not event.get("success"):
            if not event.get("cancelled"):
                self.notice.emit(describe(str(event.get("error") or "Unknown error")).message)
                if kind == "save":
                    self.saveFailed.emit()
            return
        if kind == "sample":
            self.play(about)
            return
        self.reload()
        self.saved.emit(str((event.get("report") or {}).get("voice") or ""), about, list(event.get("warnings") or []))

    def _save_body(self, path: str, name: str, permission: bool, source: str) -> dict[str, Any]:
        return {"task": "save_voice", "input_path": path, "name": name, "permission": permission,
                "source": source, "library": self.library.folder}

    # ── Rows ─────────────────────────────────────────────────────────────────

    def reload(self) -> None:
        """Read the saved voices again."""
        self._saved = self._read_saved()
        self.voicesChanged.emit()

    def _read_saved(self) -> list[dict[str, Any]]:
        return [
            {"key": v.key, "name": v.name, "code": v.language, "language": language_name(v.language), "seconds": v.seconds,
             "path": self.library.sample_path(v), "text": v.text, "consent": bool(v.consent)}
            for v in self.library.voices()
        ]

    @staticmethod
    def _stock_row(voice: VoiceOption) -> dict[str, Any]:
        url = KOKORO_LICENCE_URL if voice.engine != ENGINE_PIPER else PIPER_CARD_URL.format(path=voice.model_path)
        return {"key": voice.key, "name": voice.name, "detail": f"{voice.detail}{DOT}{ENGINE_LABELS[voice.engine]}",
                "use": voice.use, "useText": USE_LABELS[voice.use],
                "licenceUrl": url}

    @staticmethod
    def _sample_path(key: str) -> str:
        return os.path.join(voice_samples_dir(), key.replace(":", "-") + ".wav")

    def shutdown(self) -> None:
        """Stop a running voice job."""
        self._runner.cancel()
