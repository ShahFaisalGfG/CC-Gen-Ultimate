# speak_ctrl.py - Voices > Speak: any text in any voice, heard, corrected, and saved as WAV or MP3
#
# The text, the voice, and what was spoken stay on this PC until the user clears them, also over a
# restart. A text is spoken a sentence at a time and every sentence is kept (ccgen/core/takes.py), so
# speaking again after a change makes only the new ones.

import logging
import os
import shutil
from typing import Any, Optional

import av
from PySide6.QtCore import Property, QObject, QRunnable, QThreadPool, QUrl, Signal, Slot

from ccgen.config.capabilities import language_name, script_for_language, script_of_text
from ccgen.config.defaults import DubbingDefaults
from ccgen.config.voices import stock_voices, voice_by_key
from ccgen.controllers.api_client import ApiClient
from ccgen.controllers.job_runner import JobRunner
from ccgen.controllers.voices_ctrl import VoicesController
from ccgen.core.cues import text_sentences
from ccgen.core.errors import describe
from ccgen.core.jobs import speak_job
from ccgen.core.muxing import write_sound
from ccgen.core.tasks.configs import SPEECH_EXTS
from ccgen.core.text_language import guess_language
from ccgen.utils.app_dirs import speaking_dir
from ccgen.utils.files import read_json, write_json
from ccgen.utils.helpers import to_local_path
from ccgen.utils.model_needs import speech_needs

_log = logging.getLogger(__name__)

_LANGUAGES = frozenset(code for _, code in DubbingDefaults.LANGUAGES)
# The start of a text tells its language.
_TELLING = 2000


class SpeakController(QObject):
    """Speaks a text with a chosen voice and saves the result."""

    draftChanged = Signal()
    spokenChanged = Signal()
    busyChanged = Signal()
    notice = Signal(str)
    # The speech was saved in this file.
    exported = Signal(str)

    def __init__(self, base_url: str, voices: VoicesController, folder: str = "", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._voices = voices
        voices.voicesChanged.connect(self._on_voices)
        self._runner_api = ApiClient(base_url, self)
        self._runner = JobRunner(lambda: self._runner_api, self)
        self._runner.changed.connect(self.busyChanged)
        self._runner.segment.connect(self._on_sentence)
        self._runner.finished.connect(self._on_finished)
        self._folder = folder or speaking_dir()
        self._draft_file = os.path.join(self._folder, "draft.json")
        self._sound = os.path.join(self._folder, "speech.wav")
        self._takes = os.path.join(self._folder, "takes")
        self._exporting: Optional[_Export] = None
        self._reset()
        self._restore()

    def _reset(self) -> None:
        self._text = ""
        self._language, self._voice = "en", ""
        # The user picked the language; until then it follows the text.
        self._language_chosen = False
        # What the sentences below were spoken from: text, language, voice.
        self._spoken_from: dict[str, str] = {}
        self._sentences: list[dict[str, Any]] = []
        self._complete = False
        self._warnings: list[str] = []
        # How often another try was asked for, by sentence.
        self._tries: dict[str, int] = {}
        self._choose_voice()

    # ── The text and who speaks it ───────────────────────────────────────────

    @Property(str, notify=draftChanged)
    def text(self) -> str:
        """The text to speak."""
        return self._text

    @Property(str, notify=draftChanged)
    def language(self) -> str:
        """The language it is spoken in."""
        return self._language

    @Property(str, notify=draftChanged)
    def voice(self) -> str:
        """The key of the voice that speaks ("" when none speaks the language)."""
        return self._voice

    @Property(list, notify=draftChanged)
    def voiceOptions(self) -> list:
        """The user's voices, then the stock voices of the language, for a picker."""
        return [{"label": f"{v['name']} (saved)", "code": v["key"]} for v in self._voices.saved_rows()] + [
            {"label": f"{v.name} - {v.detail}", "code": v.key} for v in stock_voices(self._language)]

    @Property(str, notify=draftChanged)
    def problem(self) -> str:
        """Why the text can't be spoken well as it is ("" when it can)."""
        if script_of_text(self._language, self._text) != script_for_language(self._language):
            return f"This text is in Latin letters. The voice reads {language_name(self._language)} in its own script."
        return ""

    @Slot(str)
    def setText(self, text: str) -> None:
        """Take over what is typed; its language is recognised until the user chooses one."""
        if text == self._text:
            return
        self._text = text
        guess = "" if self._language_chosen else guess_language(text[:_TELLING])
        if guess in _LANGUAGES and guess != self._language:
            self._language = guess
            self._choose_voice()
        self.draftChanged.emit()

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        """Speak in this language, with another voice when the chosen one doesn't speak it."""
        if language in _LANGUAGES:
            self._language, self._language_chosen = language, True
            self._choose_voice()
            self.draftChanged.emit()

    @Slot(str)
    def setVoice(self, key: str) -> None:
        """Speak with this voice."""
        self._voice = key
        self.draftChanged.emit()

    @Slot(str)
    def speakWith(self, key: str) -> None:
        """Speak with this voice in its own language, unless there is a text in another one."""
        stock = voice_by_key(key)
        language = stock.language if stock else self._voices.languageOf(key)
        if language in _LANGUAGES and (stock or not self._text.strip()):
            self._language = language
        self.setVoice(key)

    def _choose_voice(self) -> None:
        """Keep the voice when it speaks the language, else take the first saved one or the best stock one."""
        stock = voice_by_key(self._voice)
        if stock.language == self._language if stock else self._voice and self._voices.languageOf(self._voice):
            return
        own = next((v["key"] for v in self._voices.saved_rows() if v["code"] == self._language), "")
        self._voice = own or next((v.key for v in stock_voices(self._language)), "")

    def _on_voices(self) -> None:
        self._choose_voice()
        self.draftChanged.emit()

    # ── Speaking ─────────────────────────────────────────────────────────────

    @Slot("QVariantMap", result="QVariantMap")
    def needs(self, settings: dict) -> dict:
        """What stands before speaking: a licence, a download, or an engine without the language."""
        return speech_needs(self._voice, self._language, settings) if self._voice else {}

    @Slot("QVariantMap")
    def speak(self, settings: dict) -> None:
        """Speak the text; sentences that are there from before aren't spoken again."""
        paragraphs = text_sentences(self._text, self._language)
        if self._runner.active or not self._voice or not paragraphs:
            return
        texts = [text for paragraph in paragraphs for text in paragraph]
        self._spoken_from = self._draft()
        self._sentences = [_sentence(text) for text in texts]
        self._tries = {text: count for text, count in self._tries.items() if text in texts}
        self._complete, self._warnings = False, []
        self.spokenChanged.emit()
        self.draftChanged.emit()
        self._runner.start(speak_job(
            self._text, self._voice, self._language, settings, self._sound, library=self._voices.library.folder,
            takes=self._takes, tries=[self._tries.get(text, 0) for text in texts],
        ))

    @Slot(int, "QVariantMap")
    def sayAgain(self, number: int, settings: dict) -> None:
        """Speak one sentence anew."""
        if self.busy or self.changed or not 0 <= number < len(self._sentences):
            return
        text = self._sentences[number]["text"]
        self._tries[text] = self._tries.get(text, 0) + 1
        self.speak(settings)

    @Slot()
    def stop(self) -> None:
        """Stop speaking. The finished sentences stay."""
        self._runner.cancel()

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        """True while a text is spoken."""
        return self._runner.active

    @Property(bool, notify=busyChanged)
    def exporting(self) -> bool:
        """True while the speech is written to the user's file."""
        return self._exporting is not None

    @Property(str, notify=busyChanged)
    def stage(self) -> str:
        """What the running job is doing."""
        return self._runner.stage if self._runner.active else ""

    @Property(float, notify=busyChanged)
    def progress(self) -> float:
        """How far the running job is, from 0 to 1."""
        return self._runner.fraction

    # ── What was spoken ──────────────────────────────────────────────────────

    @Property(list, notify=spokenChanged)
    def sentences(self) -> list:
        """Every sentence with where it plays, its sound ("" until it is spoken), and whether it is unclear."""
        return [{**s, "url": QUrl.fromLocalFile(s["file"]).toString() if s["file"] else ""} for s in self._sentences]

    @Property(str, notify=spokenChanged)
    def soundUrl(self) -> str:
        """The whole speech ("" until every sentence is spoken)."""
        return QUrl.fromLocalFile(self._sound).toString() if self._complete else ""

    @Property(list, notify=spokenChanged)
    def warnings(self) -> list:
        """What to know about the speech."""
        return self._warnings

    @Property(bool, notify=draftChanged)
    def changed(self) -> bool:
        """True when the text or the voice is no longer what was spoken."""
        return bool(self._spoken_from) and self._spoken_from != self._draft()

    def _on_sentence(self, event: dict[str, Any]) -> None:
        number = int(event.get("id", -1))
        if 0 <= number < len(self._sentences):
            self._sentences[number] = _sentence(
                str(event["text"]), float(event["start"]), float(event["end"]) - float(event["start"]),
                str(event["file"]), bool(event["unclear"]),
            )
            self.spokenChanged.emit()

    def _on_finished(self, event: dict[str, Any]) -> None:
        if event.get("success"):
            self._sentences = [_sentence(**s) for s in (event.get("report") or {}).get("sentences") or []]
            self._complete = True
            self._warnings = [str(warning) for warning in event.get("warnings") or []]
        elif not event.get("cancelled"):
            self.notice.emit(describe(str(event.get("error") or "Unknown error")).message)
        self._keep()
        self.spokenChanged.emit()
        self.busyChanged.emit()

    # ── Saving ───────────────────────────────────────────────────────────────

    @Property(str, notify=spokenChanged)
    def fileName(self) -> str:
        """What to call the saved file: the first words that were spoken."""
        words = "".join(char if char.isalnum() or char in "-_" else " "
                        for char in (self._sentences[0]["text"] if self._sentences else "")).split()
        name = ""
        for word in words:
            if len(name) + len(word) > 40:
                break
            name = f"{name} {word}".strip()
        return name or "speech"

    @Slot(str)
    def exportTo(self, url: str) -> None:
        """Save the whole speech as the WAV or MP3 file the user chose."""
        path = to_local_path(url)
        if not self._complete or self.busy or self._exporting:
            return
        if os.path.splitext(path)[1].lower() not in SPEECH_EXTS:
            path += SPEECH_EXTS[0]
        self._exporting = _Export(self._sound, path, self._spoken_from["language"])
        self._exporting.signals.ended.connect(self._on_exported)
        self.busyChanged.emit()
        QThreadPool.globalInstance().start(self._exporting)

    def _on_exported(self, path: str, error: str) -> None:
        self._exporting = None
        self.busyChanged.emit()
        if error:
            self.notice.emit(error)
        else:
            self.exported.emit(path)

    # ── Keeping it ───────────────────────────────────────────────────────────

    @Slot()
    def clear(self) -> None:
        """Forget the text and delete what was spoken of it."""
        if self.busy or self._exporting:
            return
        voice, language = self._voice, self._language
        shutil.rmtree(self._folder, ignore_errors=True)
        self._reset()
        self._voice, self._language = voice, language
        self.draftChanged.emit()
        self.spokenChanged.emit()

    def _draft(self) -> dict[str, str]:
        return {"text": self._text, "language": self._language, "voice": self._voice}

    def _keep(self) -> None:
        """Save the text and what was spoken for the next start."""
        try:
            write_json(self._draft_file, {
                **self._draft(), "chosen": self._language_chosen, "spoken_from": self._spoken_from,
                "sentences": self._sentences, "complete": self._complete, "warnings": self._warnings, "tries": self._tries,
            })
        except OSError as error:
            _log.warning("The text to speak couldn't be kept: %r", error)

    def _restore(self) -> None:
        """Take over what was kept, as far as its files are still there."""
        try:
            kept = read_json(self._draft_file)
            sentences = [_sentence(**s) for s in kept["sentences"]]
            self._text, self._language = str(kept["text"]), str(kept["language"])
            self._voice, self._language_chosen = str(kept["voice"]), bool(kept["chosen"])
            self._spoken_from, self._tries = dict(kept["spoken_from"]), dict(kept["tries"])
            self._warnings = list(kept["warnings"])
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            _log.warning("The text of the last time can't be read: %r", error)
            self._reset()
            return
        self._sentences = [s if os.path.isfile(s["file"]) else _sentence(s["text"]) for s in sentences]
        self._complete = bool(kept.get("complete")) and os.path.isfile(self._sound)
        self._choose_voice()

    def shutdown(self) -> None:
        """Stop speaking and keep the text."""
        self._runner.cancel()
        if self._text or os.path.isfile(self._draft_file):
            self._keep()


def _sentence(text: str, start: float = 0.0, seconds: float = 0.0, file: str = "", unclear: bool = False) -> dict[str, Any]:
    """One row of the page's list."""
    return {"text": text, "start": start, "seconds": seconds, "file": file, "unclear": unclear}


class _ExportSignals(QObject):
    # (the file, what went wrong or "").
    ended = Signal(str, str)


class _Export(QRunnable):
    """Writes the speech to the user's file on a pool thread: an MP3 takes a moment to encode."""

    def __init__(self, sound: str, path: str, language: str) -> None:
        super().__init__()
        self.setAutoDelete(False)  # the controller owns the worker
        self._sound, self._path, self._language = sound, path, language
        self.signals = _ExportSignals()

    @Slot()
    def run(self) -> None:
        """Write the file and say how it went."""
        try:
            write_sound(self._sound, self._path, self._language)
        except (OSError, ValueError, av.FFmpegError) as error:
            _log.warning("The speech couldn't be saved: %r", error)
            self.signals.ended.emit(self._path, describe(error, self._path).message)
        else:
            self.signals.ended.emit(self._path, "")
