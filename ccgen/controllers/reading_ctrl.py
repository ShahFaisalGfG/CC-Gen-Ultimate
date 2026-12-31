# reading_ctrl.py - the guided recording: a person reads sentence after sentence, each is checked, and
# the clone made from them speaks beside the recording. A voice's owner also agrees here to its use
# outside the app.
#
# A sentence's sound is checked the moment it ends. Its words are checked by speech recognition in
# the background, so the next one can be read meanwhile; one that wasn't read as written comes back
# at the end. The voice is saved once every sentence is good. The same last page compares any saved
# voice with its clone.

import logging
import os
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import soundfile as sf
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from ccgen.config.reading_texts import QUICK_COUNT, READING_TEXTS, SAMPLE_TEXTS
from ccgen.controllers.api_client import ApiClient
from ccgen.controllers.job_runner import JobRunner
from ccgen.controllers.voices_ctrl import VoicesController
from ccgen.core.consent import LONGEST_S, ConsentQuestion
from ccgen.core.errors import describe
from ccgen.core.guided_reading import GuidedReading, ReadSentence
from ccgen.core.jobs import MEDIA_EXTS, ext_of, speak_job
from ccgen.core.recording_checks import level_db, room_level, room_problem, sentence_problem
from ccgen.services.microphone import Microphone, microphones
from ccgen.system import ON_WINDOWS
from ccgen.utils.app_dirs import voice_samples_dir
from ccgen.utils.helpers import to_local_path
from ccgen.utils.model_needs import speech_needs

_log = logging.getLogger(__name__)

STEP_NONE, STEP_ROOM, STEP_READ, STEP_COMPARE, STEP_CONSENT = "", "room", "read", "compare", "consent"
WAITING, CHECKING, GOOD, AGAIN = "waiting", "checking", "good", "again"

_ROOM_S = 3.0
# Sound from just before Record was pressed that belongs to the recording.
_LEAD_S = 0.25
# A sentence ends by itself once somebody spoke for this long and then stayed quiet for this long.
_SPOKEN_S = 0.8
_QUIET_S = 1.6
_LONGEST_S = 20.0
# Speech is at least this much louder than the room, and never quieter than this.
_ABOVE_ROOM_DB = 12.0
_QUIETEST_VOICE_DB = -48.0
# The level bar covers this many dB below full scale.
_METER_DB = 60.0
# How many of the least clear sentences are read again for a better clone.
_WEAKEST = 3
MICROPHONE_HINT = ("Check that Windows lets desktop apps use it." if ON_WINDOWS
                   else "Check that it is connected and chosen in the sound settings.")


@dataclass
class _Sentence:
    """One sentence of the text: how far it is, and what came of reading it."""

    text: str
    roman: str = ""
    state: str = WAITING
    problem: str = ""
    # The words weren't heard as written: the reader may know better and keep the sentence.
    doubtful: bool = False
    file: str = ""
    error: float = 0.0
    words: list[dict[str, Any]] = field(default_factory=list)


class ReadingController(QObject):
    """Leads through a guided recording and compares a saved voice with its clone."""

    stepChanged = Signal()
    sentencesChanged = Signal()
    recordingChanged = Signal()
    levelChanged = Signal()
    busyChanged = Signal()
    cloneChanged = Signal()
    consentChanged = Signal()
    notice = Signal(str)

    def __init__(self, base_url: str, voices: VoicesController, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._voices = voices
        self._runner_api = ApiClient(base_url, self)
        self._runner = JobRunner(lambda: self._runner_api, self)
        self._runner.changed.connect(self.busyChanged)
        self._runner.finished.connect(self._on_finished)
        self._work = ""
        self._microphone = Microphone(self)
        self._microphone.heard.connect(self._on_sound)
        self._microphone.failed.connect(self._on_microphone_failed)
        self._device = ""
        self._reading = GuidedReading(os.path.join(voice_samples_dir(), "reading"), "")
        self._clone_file = os.path.join(voice_samples_dir(), "clone.wav")
        self._consent_file = os.path.join(voice_samples_dir(), "consent.wav")
        # What a crash left.
        self._reading.discard()
        self._delete_sounds()
        self._reset()

    def _reset(self) -> None:
        self._step = STEP_NONE
        self._name = ""
        self._sentences: list[_Sentence] = []
        self._current = -1
        self._checks: deque[int] = deque()
        self._failure = ""
        self._room = np.zeros(0, dtype=np.float32)
        self._room_problem = ""
        self._quiet_db = -_METER_DB
        self._level = 0.0
        self._recording = False
        self._parts: list[np.ndarray] = []
        self._spoken = self._silent = 0.0
        self._voice = ""
        self._notes: list[str] = []
        self._clone = ""
        self._unclear = False
        self._question: Optional[ConsentQuestion] = None
        self._consent_problem = ""
        # The consent was asked for from the comparison, which comes back after it.
        self._from_compare = False

    # ── What the page shows ──────────────────────────────────────────────────

    @Property(str, notify=stepChanged)
    def step(self) -> str:
        """Where the recording is: "room", "read", "compare", "consent", or "" when none is under way."""
        return self._step

    @Property(str, notify=stepChanged)
    def name(self) -> str:
        """The voice being made or compared."""
        return self._name

    @Property(str, notify=stepChanged)
    def roomProblem(self) -> str:
        """What to do about a loud room ("" for a quiet one)."""
        return self._room_problem

    @Property(float, notify=levelChanged)
    def level(self) -> float:
        """How loud the microphone is now, from 0 to 1."""
        return self._level

    @Property(list, notify=sentencesChanged)
    def sentences(self) -> list:
        """Every sentence with its state and what was wrong with it."""
        return [{"text": s.text, "roman": s.roman, "state": s.state, "problem": s.problem} for s in self._sentences]

    @Property(int, notify=sentencesChanged)
    def current(self) -> int:
        """The sentence to read now (-1 when none is left)."""
        return self._current

    @Property("QVariantMap", notify=sentencesChanged)  # type: ignore[arg-type]
    def sentence(self) -> dict:
        """The sentence to read now ({} when none is left)."""
        if self._current < 0:
            return {}
        now = self._sentences[self._current]
        return {"text": now.text, "roman": now.roman, "problem": now.problem, "doubtful": now.doubtful}

    @Property(int, notify=sentencesChanged)
    def goodCount(self) -> int:
        """How many sentences are read well."""
        return self._good()

    @Property(bool, notify=sentencesChanged)
    def enough(self) -> bool:
        """True when what was read makes a voice, also with sentences left."""
        return self._good() >= QUICK_COUNT and self._current >= 0 and not self._checks

    @Property(str, notify=sentencesChanged)
    def failure(self) -> str:
        """Why the words can't be checked or the voice can't be saved ("" while all is well)."""
        return self._failure

    @Property(bool, notify=recordingChanged)
    def recording(self) -> bool:
        """True while a sentence is recorded."""
        return self._recording

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        """True while a sentence is checked, the voice is saved, or the clone speaks."""
        return self._runner.active

    @Property(bool, notify=busyChanged)
    def speaking(self) -> bool:
        """True while the clone is being made to speak."""
        return self._runner.active and self._work == "speak"

    @Property(str, notify=busyChanged)
    def stage(self) -> str:
        """What the running job is doing."""
        return self._runner.stage if self._runner.active else ""

    @Property(str, notify=stepChanged)
    def voice(self) -> str:
        """The key of the saved voice that is compared."""
        return self._voice

    @Property(list, notify=stepChanged)
    def notes(self) -> list:
        """What to know about the recording that was saved."""
        return self._notes

    @Property(bool, notify=stepChanged)
    def canImprove(self) -> bool:
        """True when the sentences are still here to be read again."""
        return bool(self._sentences)

    @Property(str, notify=cloneChanged)
    def cloneUrl(self) -> str:
        """The clone's sentence as a sound file ("" until it has spoken)."""
        return QUrl.fromLocalFile(self._clone).toString() if self._clone else ""

    @Property(bool, notify=cloneChanged)
    def cloneUnclear(self) -> bool:
        """True when the clone's sentence came out unclear."""
        return self._unclear

    @Property(str, notify=stepChanged)
    def cloneText(self) -> str:
        """What the clone says: a sentence that wasn't read."""
        return self._clone_text()

    @Property("QVariantMap", notify=consentChanged)  # type: ignore[arg-type]
    def consent(self) -> dict:
        """The sentence of consent, and what was wrong with how it was read."""
        question = self._question
        return {"text": question.text, "roman": question.roman, "language": question.language,
                "problem": self._consent_problem} if question else {}

    @Property(bool, notify=consentChanged)
    def agreed(self) -> bool:
        """True when the owner of the voice agreed to its use outside the app."""
        return self._voices.has_consent(self._voice)

    # ── Setting out ──────────────────────────────────────────────────────────

    @Slot(result=list)
    def microphoneOptions(self) -> list:
        """The connected microphones for a picker."""
        return microphones()

    @Slot(str, bool, str, str)
    def begin(self, language: str, best: bool, device: str, name: str) -> None:
        """Start a recording in a language, with the short or the long text."""
        self.close()
        texts = READING_TEXTS.get(language)
        if texts is None:
            return
        self._device, self._name = device, name
        self._reading.language = language
        self._sentences = [_Sentence(t.text, t.roman) for t in (texts if best else texts[:QUICK_COUNT])]
        self.sentencesChanged.emit()
        self.measureRoom()

    @Slot()
    def measureRoom(self) -> None:
        """Listen to the empty room for a moment."""
        self._room, self._room_problem = np.zeros(0, dtype=np.float32), ""
        self._show(STEP_ROOM)
        self._listen()

    @Slot()
    def startReading(self) -> None:
        """Go on to the sentences, or the one of consent, whatever the room is like."""
        self._failure = ""
        if self._question:
            self._show(STEP_CONSENT)
            self._listen()
            return
        self._show(STEP_READ)
        self._listen()
        self._next()

    @Slot(bool)
    def setShown(self, shown: bool) -> None:
        """The page came into view, or went out of it: the microphone is open only while it is seen."""
        if shown and self._step in (STEP_ROOM, STEP_READ, STEP_CONSENT) and not (self._question and self.agreed):
            self._listen()
        elif not shown:
            self._drop_recording()
            self._microphone.stop()

    @Slot()
    def close(self) -> None:
        """End the recording and forget what was read. A voice that was saved stays."""
        self._microphone.stop()
        self._runner.cancel()
        self._reading.discard()
        self._delete_sounds()
        self._reset()
        for signal in (self.stepChanged, self.sentencesChanged, self.recordingChanged, self.cloneChanged,
                       self.consentChanged):
            signal.emit()

    # ── Reading ──────────────────────────────────────────────────────────────

    @Slot()
    def toggleRecording(self) -> None:
        """Start recording the sentence, or end it."""
        if self._recording:
            self._end_recording()
        elif self._step == STEP_READ and self._current >= 0 or self._awaits_consent():
            if not self._microphone.open and not self._listen():
                return
            lead = np.concatenate(self._parts) if self._parts else np.zeros(0, dtype=np.float32)
            self._parts = [lead[-int(_LEAD_S * self._microphone.rate):]]
            self._spoken = self._silent = 0.0
            self._recording = True
            self.recordingChanged.emit()

    @Slot(int)
    def select(self, number: int) -> None:
        """Read another sentence now, also one that was good."""
        if not self._recording and self._step == STEP_READ and 0 <= number < len(self._sentences):
            if self._sentences[number].state != CHECKING:
                self._current = number
                self.sentencesChanged.emit()

    @Slot()
    def keepAnyway(self) -> None:
        """Keep the sentence although other words were heard: recognition isn't always right."""
        if self._current >= 0 and self._sentences[self._current].doubtful:
            now = self._sentences[self._current]
            now.state, now.problem, now.doubtful = GOOD, "", False
            self._next()

    @Slot()
    def finish(self) -> None:
        """Make the voice from what is read so far."""
        if self._runner.active or self._good() < QUICK_COUNT:
            return
        self._failure = ""
        self._reading.sentences = [
            ReadSentence(s.text, os.path.basename(s.file), s.error, s.words) for s in self._sentences if s.state == GOOD
        ]
        try:
            path = self._reading.save()
        except OSError as error:
            self._fail(error)
            return
        self._current = -1
        self.sentencesChanged.emit()
        self._microphone.stop()
        self._run("save", {
            "task": "save_voice", "input_path": path, "reading": True, "name": self._name, "permission": True,
            "source": "microphone", "library": self._voices.library.folder, "replaces": self._voice,
        })

    @Slot()
    def retry(self) -> None:
        """Try again what failed: a check, or saving the voice."""
        self._failure = ""
        self.sentencesChanged.emit()
        if self._checks:
            self._check_next()
        elif self._step == STEP_READ and self._current < 0:
            self.finish()

    def _good(self) -> int:
        return sum(s.state == GOOD for s in self._sentences)

    def _next(self) -> None:
        """Move on to a sentence that is still to be read, or to the voice once all are good."""
        order = range(len(self._sentences))
        left = [n for state in (WAITING, AGAIN) for n in order if self._sentences[n].state == state]
        self._current = left[0] if left else -1
        self.sentencesChanged.emit()
        if not left and not self._checks and not self._failure:
            self.finish()

    def _end_recording(self) -> None:
        """Check how the sentence sounds, and have its words checked while the next one is read."""
        self._recording = False
        rate = self._microphone.rate
        audio = np.concatenate(self._parts) if self._parts else np.zeros(0, dtype=np.float32)
        self._parts = []
        self.recordingChanged.emit()
        if self._question:
            self._take_consent(audio, rate)
            return
        number, now = self._current, self._sentences[self._current]
        problem = sentence_problem(audio, rate)
        if problem:
            # A sentence that was good before stays good: the earlier recording is still there.
            now.state, now.problem, now.doubtful = GOOD if now.state == GOOD else AGAIN, problem, False
            self.sentencesChanged.emit()
            return
        try:
            now.file = self._reading.write_take(number, audio, rate)
        except OSError as error:
            self._fail(error)
            return
        now.state, now.problem, now.doubtful = CHECKING, "", False
        self._checks.append(number)
        self._next()
        self._check_next()

    def _drop_recording(self) -> None:
        if self._recording:
            self._recording, self._parts = False, []
            self.recordingChanged.emit()

    def _check_next(self) -> None:
        """Have the oldest sentence that is waiting heard."""
        if self._checks and not self._runner.active and not self._failure:
            now = self._sentences[self._checks[0]]
            self._run("check", {"task": "check_reading", "input_path": now.file, "text": now.text,
                                "language": self._reading.language})

    # ── Microphone ───────────────────────────────────────────────────────────

    def _listen(self) -> bool:
        """Open the microphone; says so when that isn't possible."""
        if self._microphone.open or self._microphone.start(self._device):
            return True
        self._on_microphone_failed()
        return False

    def _on_microphone_failed(self) -> None:
        self._drop_recording()
        self._level = 0.0
        self.levelChanged.emit()
        if microphones():
            self.notice.emit("The microphone couldn't be recorded. " + MICROPHONE_HINT)
        else:
            self.notice.emit("No microphone was found. Connect one, then try again.")

    def _on_sound(self, sound: np.ndarray) -> None:
        """Take in new sound: for the level, the room, and the sentence being read."""
        rate, seconds, loud = self._microphone.rate, sound.size / self._microphone.rate, level_db(sound)
        self._level = min(1.0, max(0.0, 1.0 + loud / _METER_DB))
        self.levelChanged.emit()
        if self._step == STEP_ROOM and not self._room_problem:
            self._room = np.concatenate([self._room, sound])
            if self._room.size >= _ROOM_S * rate:
                # The click that opened the page is over by the first half second.
                self._judge_room(self._room[rate // 2:], rate)
            return
        if self._step not in (STEP_READ, STEP_CONSENT):
            return
        self._parts.append(sound)
        if not self._recording:
            kept = int(_LEAD_S * rate)
            while len(self._parts) > 1 and sum(p.size for p in self._parts[1:]) >= kept:
                self._parts.pop(0)
            return
        if loud > max(self._quiet_db + _ABOVE_ROOM_DB, _QUIETEST_VOICE_DB):
            self._spoken, self._silent = self._spoken + seconds, 0.0
        else:
            self._silent += seconds
        done = self._spoken >= _SPOKEN_S and self._silent >= _QUIET_S
        longest = _LONGEST_S if self._step == STEP_READ else LONGEST_S
        if done or sum(p.size for p in self._parts) >= longest * rate:
            self._end_recording()

    def _judge_room(self, sound: np.ndarray, rate: int) -> None:
        self._quiet_db = room_level(sound, rate)
        self._room_problem = room_problem(sound, rate)
        self._room = np.zeros(0, dtype=np.float32)
        if self._room_problem:
            self.stepChanged.emit()
        else:
            self.startReading()

    # ── The clone beside the recording ───────────────────────────────────────

    @Slot(str, str, list)
    def compare(self, key: str, name: str, notes: list) -> None:
        """Show a saved voice beside its clone."""
        self.close()
        self._voice, self._name, self._notes = key, name, [str(note) for note in notes]
        self._show(STEP_COMPARE)

    @Slot("QVariantMap", result="QVariantMap")
    def cloneNeeds(self, settings: dict) -> dict:
        """What stands before hearing the clone with these settings: a licence to accept, a download,
        or a voice engine that doesn't speak the language."""
        if not self._voice:
            return {}
        return speech_needs(self._voice, self._voice_language(), settings)

    @Slot("QVariantMap")
    def speakClone(self, settings: dict) -> None:
        """Have the clone say its sentence."""
        if self._runner.active or not self._voice:
            return
        self._clone, self._unclear = "", False
        self.cloneChanged.emit()
        self._run("speak", speak_job(self._clone_text(), self._voice, self._voice_language(), settings, self._clone_file,
                                     library=self._voices.library.folder))

    @Slot()
    def stop(self) -> None:
        """Stop the running job."""
        self._runner.cancel()

    @Slot()
    def readWeakest(self) -> None:
        """Go back to the sentences that were heard least clearly, for a better clone."""
        if self._runner.active or not self._sentences:
            return
        for now in sorted(self._sentences, key=lambda s: -s.error)[:_WEAKEST]:
            now.state, now.problem, now.doubtful = AGAIN, "", False
        self._clone = ""
        _delete(self._clone_file)
        self.cloneChanged.emit()
        self.startReading()

    def _clone_text(self) -> str:
        return SAMPLE_TEXTS.get(self._voice_language(), "")

    def _voice_language(self) -> str:
        return self._reading.language if self._sentences else self._voices.languageOf(self._voice)

    # ── Consent to use the voice outside the app ─────────────────────────────

    @Slot(str, str, str)
    def askConsent(self, key: str, name: str, device: str) -> None:
        """Have a saved voice's owner read their sentence. From the comparison, that comes back afterwards."""
        from_compare = self._step == STEP_COMPARE and key == self._voice
        if from_compare:
            self._runner.cancel()
        else:
            self.close()
        try:
            self._question = self._voices.library.consent_question(key)
        except (OSError, ValueError) as error:
            self.notice.emit(describe(error).message)
            return
        self._voice, self._name, self._from_compare = key, name, from_compare
        self._device = device or self._device
        self._consent_problem = ""
        self.consentChanged.emit()
        self.measureRoom()

    @Slot(str)
    def setConsentLanguage(self, language: str) -> None:
        """Show the sentence in the language its reader reads."""
        if self._awaits_consent() and not self._recording:
            try:
                self._question = self._voices.library.consent_question(self._voice, language)
            except (OSError, ValueError) as error:
                self.notice.emit(describe(error).message)
            self._consent_problem = ""
            self.consentChanged.emit()

    @Slot(str)
    def consentFromFile(self, url: str) -> None:
        """Check a recording of the sentence that its reader sent."""
        path = to_local_path(url)
        if ext_of(path) not in MEDIA_EXTS or not os.path.isfile(path):
            self.notice.emit("Choose a video or audio file.")
        elif self._awaits_consent():
            self._drop_recording()
            self._check_consent(path)

    @Slot(result=bool)
    def leaveConsent(self) -> bool:
        """Go back to the comparison; False when the consent wasn't asked for from there."""
        if not self._from_compare:
            return False
        self._drop_recording()
        self._microphone.stop()
        self._runner.cancel()
        self._question, self._from_compare = None, False
        _delete(self._consent_file)
        self.consentChanged.emit()
        self._show(STEP_COMPARE)
        return True

    def _awaits_consent(self) -> bool:
        return self._step == STEP_CONSENT and not self._runner.active and not self.agreed

    def _take_consent(self, audio: np.ndarray, rate: int) -> None:
        """Check the sound at once, then have the words and the voice checked."""
        self._consent_problem = sentence_problem(audio, rate, LONGEST_S)
        self.consentChanged.emit()
        if self._consent_problem:
            return
        try:
            os.makedirs(os.path.dirname(self._consent_file), exist_ok=True)
            sf.write(self._consent_file, audio, rate, subtype="PCM_16")
        except OSError as error:
            self._fail(error)
            return
        self._check_consent(self._consent_file)

    def _check_consent(self, path: str) -> None:
        self._consent_problem = ""
        self.consentChanged.emit()
        self._run("consent", {"task": "check_consent", "input_path": path, "voice": self._voice,
                              "library": self._voices.library.folder})

    def _on_consent(self, problem: str) -> None:
        """Say what to do about the recording, or that the voice may be used elsewhere now."""
        self._consent_problem = problem
        if not problem:
            self._microphone.stop()
            _delete(self._consent_file)
            self._voices.reload()
        self.consentChanged.emit()

    # ── Jobs ─────────────────────────────────────────────────────────────────

    def _run(self, work: str, body: dict[str, Any]) -> None:
        self._work = work
        self._runner.start(body)

    def _on_finished(self, event: dict[str, Any]) -> None:
        work, self._work = self._work, ""
        self.busyChanged.emit()
        if event.get("cancelled") or self._step == STEP_NONE:
            self._check_next()  # a recording that began while the last one's job was stopping
            return
        if not event.get("success"):
            self._fail(str(event.get("error") or "Unknown error"))
            return
        report = event.get("report") or {}
        if work == "check":
            self._take_check(report)
        elif work == "consent":
            self._on_consent(str(report.get("problem") or ""))
        elif work == "save":
            self._voice = str(report.get("voice") or "")
            self._voices.reload()
            self._show(STEP_COMPARE)
        else:
            self._clone = next(iter(event.get("output_files") or []), "")
            self._unclear = bool(report.get("unclear"))
            self.cloneChanged.emit()

    def _take_check(self, report: dict[str, Any]) -> None:
        """Note how a sentence was heard, and go on."""
        now = self._sentences[self._checks.popleft()]
        now.problem = str(report.get("problem") or "")
        now.error, now.words = float(report.get("error") or 0.0), list(report.get("words") or [])
        now.state, now.doubtful = (AGAIN, True) if now.problem else (GOOD, False)
        if self._current < 0:
            self._next()
        else:
            self.sentencesChanged.emit()
        self._check_next()

    def _fail(self, error: Any) -> None:
        self._failure = describe(error).message
        self.sentencesChanged.emit()
        if self._step in (STEP_COMPARE, STEP_CONSENT):
            self.notice.emit(self._failure)

    def _show(self, step: str) -> None:
        self._step = step
        self.stepChanged.emit()

    def _delete_sounds(self) -> None:
        _delete(self._clone_file)
        _delete(self._consent_file)

    def shutdown(self) -> None:
        """Let go of the microphone and delete what was read."""
        self.close()


def _delete(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as error:
        _log.warning("%s couldn't be deleted: %r", os.path.basename(path), error)
