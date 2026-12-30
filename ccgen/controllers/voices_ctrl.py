# voices_ctrl.py - the Voices page: the user's saved voices and the stock voices, heard and managed
#
# A saved voice comes from the microphone, a recording, or a speaker of a project, and every one of
# the three runs as the same API job. Stock voices speak one sentence the first time they are
# played, which downloads the voice when it isn't on this PC yet; the sound is kept for next time.

import logging
import os
from typing import Any, Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder

from ccgen.config.capabilities import language_name
from ccgen.config.defaults import DubbingDefaults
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
from ccgen.controllers.job_runner import JobRunner
from ccgen.core.errors import describe
from ccgen.core.jobs import MEDIA_EXTS, ext_of
from ccgen.core.projects import GOAL_DUB
from ccgen.core.voice_library import LIBRARY_PREFIX, VoiceLibrary
from ccgen.system import ON_WINDOWS
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.helpers import DOT, to_local_path

_log = logging.getLogger(__name__)
_MICROPHONE_HINT = ("Check that Windows lets desktop apps use it." if ON_WINDOWS
                    else "Check that it is connected and chosen in the sound settings.")

_RECORDING_FILE = "recording.wav"


class VoicesController(QObject):
    """Lists, plays, saves, renames, and removes voices."""

    voicesChanged = Signal()
    busyChanged = Signal()
    recordingChanged = Signal()
    notice = Signal(str)
    # A sound to play now, for the page's player: (voice key, file URL).
    playRequested = Signal(str, str)
    # A voice was added to the library: (its key).
    saved = Signal(str)
    # A voice couldn't be saved; its recording is still there for another try.
    saveFailed = Signal()

    def __init__(self, base_url: str, library: Optional[VoiceLibrary] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._library = library or VoiceLibrary()
        self._runner_api = ApiClient(base_url, self)
        self._runner = JobRunner(lambda: self._runner_api, self)
        self._runner.changed.connect(self.busyChanged)
        self._runner.finished.connect(self._on_finished)
        # What the running job is for: ("sample", voice key) or ("save", voice name).
        self._work = ("", "")
        self._saved = self._saved_rows()
        self._recorder: Optional[QMediaRecorder] = None
        self._session: Optional[QMediaCaptureSession] = None
        self._unwanted = False
        self.discardRecording()  # one that a crash left

    # ── Lists ────────────────────────────────────────────────────────────────

    @Property(list, notify=voicesChanged)
    def savedVoices(self) -> list:
        """The user's own voices by name."""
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

    # ── Saving a voice ───────────────────────────────────────────────────────

    @Property(list, constant=True)
    def acceptedExtensions(self) -> list:
        """File extensions a voice can be taken from, without dots, for the file picker."""
        return sorted(ext.lstrip(".") for ext in MEDIA_EXTS)

    @Slot(str, str, result=str)
    def nameProblem(self, name: str, key: str) -> str:
        """Why a voice can't be called this ("" when it can); `key` is the voice being renamed."""
        try:
            self._library.checked_name(name, key.removeprefix(LIBRARY_PREFIX))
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
        source = "microphone" if path == self._recording_path() else "file"
        self._start(("save", name), self._save_body(path, name, permission, source))

    @Slot(str, str, int, str, bool)
    def saveSpeaker(self, project_id: str, source: str, speaker: int, name: str, permission: bool) -> None:
        """Save the voice of one speaker of a project."""
        body = self._save_body(source, name, permission, "project")
        self._start(("save", name), {**body, "project": project_id, "speaker": speaker})

    @Slot(str, str, result=bool)
    def rename(self, key: str, name: str) -> bool:
        """Give a saved voice another name."""
        try:
            self._library.rename(key, name)
        except (OSError, ValueError) as error:
            self.notice.emit(describe(error).message)
            return False
        self._reload()
        return True

    @Slot(str)
    def remove(self, key: str) -> None:
        """Delete a saved voice. Finished files made with it stay as they are."""
        try:
            self._library.remove(key)
        except (OSError, ValueError) as error:
            _log.warning("Voice %s couldn't be removed: %r", key, error)
            self.notice.emit("The voice couldn't be removed. Stop playing it, then try again.")
        self._reload()

    # ── Microphone ───────────────────────────────────────────────────────────

    @Property(bool, notify=recordingChanged)
    def recording(self) -> bool:
        """True while the microphone is recorded."""
        return self._recorder is not None

    @Property(int, notify=recordingChanged)
    def recordedSeconds(self) -> int:
        """How long the recording is so far."""
        return int(self._recorder.duration() / 1000) if self._recorder else 0

    @Property(str, notify=recordingChanged)
    def recordingUrl(self) -> str:
        """The finished recording ("" while there is none)."""
        path = self._recording_path()
        return QUrl.fromLocalFile(path).toString() if self._recorder is None and os.path.isfile(path) else ""

    @Slot()
    def startRecording(self) -> None:
        """Record the default microphone until stopRecording."""
        if self._recorder is not None:
            return
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            self.notice.emit("No microphone was found. Connect one, then try again.")
            return
        self.discardRecording()
        os.makedirs(os.path.dirname(self._recording_path()), exist_ok=True)
        self._session = QMediaCaptureSession(self)
        self._session.setAudioInput(QAudioInput(device, self._session))
        recorder = QMediaRecorder(self._session)
        media_format = QMediaFormat(QMediaFormat.FileFormat.Wave)
        media_format.setAudioCodec(QMediaFormat.AudioCodec.Wave)
        recorder.setMediaFormat(media_format)
        recorder.setQuality(QMediaRecorder.Quality.VeryHighQuality)
        recorder.setOutputLocation(QUrl.fromLocalFile(self._recording_path()))
        recorder.durationChanged.connect(self.recordingChanged)
        recorder.errorOccurred.connect(self._on_recorder_error)
        recorder.recorderStateChanged.connect(self._on_recorder_state)
        self._session.setRecorder(recorder)
        self._recorder = recorder
        recorder.record()
        self.recordingChanged.emit()

    @Slot()
    def stopRecording(self) -> None:
        """Finish the recording; recordingUrl then names it."""
        if self._recorder is not None:
            self._recorder.stop()

    @Slot()
    def discardRecording(self) -> None:
        """Delete the last recording, or the one being made."""
        if self._recorder is not None:
            self._unwanted = True
            self._recorder.stop()
            return
        try:
            os.remove(self._recording_path())
        except FileNotFoundError:
            pass
        except OSError as error:
            _log.warning("The old recording couldn't be deleted: %r", error)
        self.recordingChanged.emit()

    def _on_recorder_state(self, state: QMediaRecorder.RecorderState) -> None:
        if state == QMediaRecorder.RecorderState.StoppedState:
            self._end_recording()

    def _on_recorder_error(self, _error: QMediaRecorder.Error, text: str) -> None:
        _log.warning("Recording failed: %s", text)
        self.notice.emit("The microphone couldn't be recorded. " + _MICROPHONE_HINT)
        self._end_recording()

    def _end_recording(self) -> None:
        session, self._session, self._recorder = self._session, None, None
        if session is not None:
            session.deleteLater()
        if self._unwanted:
            self._unwanted = False
            self.discardRecording()
        else:
            self.recordingChanged.emit()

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
        kind, name = self._work
        self._work = ("", "")
        self.busyChanged.emit()
        if not event.get("success"):
            if not event.get("cancelled"):
                self.notice.emit(describe(str(event.get("error") or "Unknown error")).message)
                if kind == "save":
                    self.saveFailed.emit()
            elif kind == "save":
                self.discardRecording()
            return
        if kind == "sample":
            self.play(name)
            return
        self.discardRecording()
        self._reload()
        wanted = " ".join(name.split()).casefold()
        self.saved.emit(next((v["key"] for v in self._saved if v["name"].casefold() == wanted), ""))

    def _save_body(self, path: str, name: str, permission: bool, source: str) -> dict[str, Any]:
        return {"task": "save_voice", "input_path": path, "name": name, "permission": permission,
                "source": source, "library": self._library.folder}

    # ── Rows ─────────────────────────────────────────────────────────────────

    def _reload(self) -> None:
        self._saved = self._saved_rows()
        self.voicesChanged.emit()

    def _saved_rows(self) -> list[dict[str, Any]]:
        return [
            {"key": v.key, "name": v.name, "language": language_name(v.language), "seconds": v.seconds,
             "path": self._library.sample_path(v), "text": v.text}
            for v in self._library.voices()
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

    @staticmethod
    def _recording_path() -> str:
        return os.path.join(voice_samples_dir(), _RECORDING_FILE)

    def shutdown(self) -> None:
        """Let go of the microphone, delete its recording, and stop a running voice job."""
        self.discardRecording()
        self._runner.cancel()
