# base.py - shared run contract for every task: cancellation, staged progress, and results
#
# A task runs in two calls, prepare() then run(), on a worker thread. Every callback it invokes
# goes through RunContext, which checks for cancellation first, so long engine loops stop at
# their next segment. run() never raises; failures and cancellations come back as a TaskResult.

import logging
import os
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Optional, TypeVar

from ccgen.core import AnySegment, Segment
from ccgen.core.audio import media_seconds
from ccgen.core.errors import describe
from ccgen.core.tasks.configs import TaskConfigBase
from ccgen.utils.callbacks import JobCancelled, emit_progress, emit_segment, emit_status
from ccgen.utils.download_progress import cancellable

_log = logging.getLogger(__name__)

CANCELLED_MESSAGE = "Cancelled by user."

# About how many seconds each stage takes for half a minute of speech on a four-core PC, so overall
# progress and the time left follow the work instead of the number of stages.
STAGE_SECONDS = {
    "load": 10, "transcribe": 25, "translate": 5, "transliterate": 1, "speakers": 6, "speak": 25, "separate": 80,
    "write": 3,
}
_SPEECH_S = 30.0
# A longer file changes nothing about this one.
_FIXED_STAGE = "load"

StatusCb = Optional[Callable[[str], None]]
ProgressCb = Optional[Callable[[int, int], None]]
SegmentCb = Optional[Callable[[AnySegment], None]]

_C = TypeVar("_C", bound=TaskConfigBase)


@dataclass
class Track:
    """Timed text handed between tasks.

    `cues` carry this track's own text in their "text" field (a translation's cues hold the
    translated text). `language` is the spoken language ("" when unknown) and `script` the
    writing system after transliteration ("" when the text uses its language's usual script).
    """

    cues: list[Segment]
    language: str = ""
    script: str = ""


@dataclass
class TaskResult:
    """Outcome of one task run on one input file."""

    success: bool
    input_path: str
    output_files: list[str] = field(default_factory=list)
    detected_language: str = ""
    # A plain sentence with the next step (ccgen/core/errors.py), and the original text for the log.
    error: str = ""
    error_detail: str = ""
    # Which kind of problem it was (ccgen/core/errors.py KIND_*), for scripts that act on it.
    error_kind: str = ""
    cancelled: bool = False
    warnings: list[str] = field(default_factory=list)
    # Language of the text in each written file, so another tab can take them over correctly.
    output_languages: dict[str, str] = field(default_factory=dict)
    # What a task found out, for the page that asked (CheckReadingTask, SpeakTask).
    report: dict[str, Any] = field(default_factory=dict)


class RunContext:
    """Callbacks for one task run, guarded by cancellation and tagged with the current stage."""

    def __init__(
        self,
        task: "Task",
        status_cb: StatusCb,
        progress_cb: ProgressCb,
        segment_cb: SegmentCb = None,
    ) -> None:
        self._task = task
        self._status_cb = status_cb
        self._progress_cb = progress_cb
        self._segment_cb = segment_cb
        self.warnings: list[str] = []

    def begin(self, stage: str, message: str) -> None:
        """Enter the next stage of the run and report its status message."""
        self._task.enter_stage(stage)
        self.status(message)

    def status(self, message: str) -> None:
        """Report a human-readable status message."""
        self.check_cancelled()
        emit_status(self._status_cb, message)

    def progress(self, done: int, total: int) -> None:
        """Report progress within the current stage."""
        self.check_cancelled()
        emit_progress(self._progress_cb, done, total)

    def skip(self) -> None:
        """Say that this stage has nothing to do, because its result is kept from an earlier run."""
        self._task.shorten_stage(0.0)

    def shorten(self, part: float) -> None:
        """Say that this stage has only a part of its work to do, from 0 to 1; the rest is kept."""
        self._task.shorten_stage(part)

    def segment(self, segment: AnySegment) -> None:
        """Stream one finished cue to the caller."""
        self.check_cancelled()
        emit_segment(self._segment_cb, segment)

    def warn(self, message: str) -> None:
        """Record a non-fatal problem the user should see in the run summary."""
        _log.warning(message)
        self.warnings.append(message)

    def check_cancelled(self) -> None:
        """Raise JobCancelled once the task has been cancelled."""
        if self._task.cancelled:
            raise JobCancelled()

    def is_cancelled(self) -> bool:
        """True once the task has been cancelled, for loops that stop on their own terms."""
        return self._task.cancelled


class Task(ABC, Generic[_C]):
    """One unit of work on one input file, run as prepare() then run()."""

    # False for a task that makes its result from nothing but its options.
    reads_input = True

    def __init__(self, config: _C) -> None:
        self.config = config
        self._cancel_event = threading.Event()
        self._stage = ""
        self._step = -1
        # The stages with less to do than usual, as the part that is left of their work.
        self._parts: dict[int, float] = {}
        self._ctx: Optional[RunContext] = None
        # How many times STAGE_SECONDS' half minute the input holds.
        self._length = 1.0

    @property
    @abstractmethod
    def stages(self) -> list[str]:
        """Names of the stages this run goes through, in order, for overall progress."""

    @property
    def stage(self) -> str:
        """Name of the stage currently running ("" before the first one)."""
        return self._stage

    @property
    def step(self) -> int:
        """Zero-based index of the current stage within `stages`."""
        return max(self._step, 0)

    def enter_stage(self, stage: str) -> None:
        """Advance to `stage`; progress events report it so the caller can track overall progress."""
        self._stage = stage
        self._step = min(self._step + 1, len(self.stages) - 1)

    def shorten_stage(self, part: float) -> None:
        """Count only a part of the current stage in overall progress: this run has less to do in it."""
        self._parts[self.step] = part

    def stage_seconds(self, stage: str) -> float:
        """About how long a stage takes, compared with the others."""
        return STAGE_SECONDS[stage]

    @property
    def span(self) -> tuple[float, float]:
        """Where the current stage starts in the whole run and its share of it, both from 0 to 1."""
        seconds = [
            self._parts.get(i, 1.0) * self.stage_seconds(s) * (1.0 if s == _FIXED_STAGE else self._length)
            for i, s in enumerate(self.stages)
        ]
        total = sum(seconds) or 1.0
        return sum(seconds[: self.step]) / total, seconds[self.step] / total

    def cancel(self) -> None:
        """Ask a running prepare()/run() to stop at the next segment or download chunk."""
        self._cancel_event.set()

    @property
    def cancelled(self) -> bool:
        """True once cancel() has been called."""
        return self._cancel_event.is_set()

    def prepare(self, status_cb: StatusCb = None, progress_cb: ProgressCb = None) -> None:
        """Load the models this task needs, downloading them on first use.

        Raises RuntimeError on load failure and JobCancelled when cancelled mid-download.
        """
        self._ctx = RunContext(self, status_cb, progress_cb)
        self._measure()
        with cancellable(self._cancel_event.is_set):
            self._prepare(self._ctx)

    def run(
        self,
        status_cb: StatusCb = None,
        segment_cb: SegmentCb = None,
        progress_cb: ProgressCb = None,
    ) -> TaskResult:
        """Execute the task. Never raises; returns a TaskResult on success, failure, or cancel."""
        input_path = self.config.input_path
        _log.info("%s starting: %s", type(self).__name__, os.path.basename(input_path))
        ctx = RunContext(self, status_cb, progress_cb, segment_cb)
        if self._ctx is not None:
            ctx.warnings.extend(self._ctx.warnings)
        try:
            if self.reads_input and not os.path.isfile(input_path):
                raise FileNotFoundError(2, "File not found", input_path)
            self._measure()
            with cancellable(self._cancel_event.is_set):
                result = self._run(ctx)
            result.warnings = ctx.warnings + result.warnings
            # Unguarded: the outputs are written, so a late cancel must not turn this into a failure.
            emit_status(status_cb, "Done.")
            return result
        except JobCancelled:
            _log.info("%s cancelled: %s", type(self).__name__, input_path)
            return cancelled_result(input_path)
        except Exception as e:
            if self.cancelled:
                return cancelled_result(input_path)
            _log.error("%s failed for %s: %r", type(self).__name__, input_path, e, exc_info=True)
            return failed_result(input_path, e, ctx.warnings)

    def _measure(self) -> None:
        """Note how long the input is, for a true picture of how far the run is."""
        if self.reads_input:
            self._length = max(1.0, media_seconds(self.config.input_path) / _SPEECH_S)

    def _prepare(self, ctx: RunContext) -> None:
        """Load models before run(); tasks without models keep this no-op."""

    @abstractmethod
    def _run(self, ctx: RunContext) -> TaskResult:
        """Do the work; may raise, run() turns exceptions into a failed result."""


def failed_result(input_path: str, error: BaseException, warnings: Optional[list[str]] = None) -> TaskResult:
    """The result of a run that raised: the error in plain words, its original text kept as detail."""
    problem = describe(error, input_path)
    return TaskResult(
        success=False, input_path=input_path, error=problem.message, error_detail=problem.detail,
        error_kind=problem.kind, warnings=list(warnings or []),
    )


def cancelled_result(input_path: str = "") -> TaskResult:
    """Build the result reported for a task cancelled before or during its run."""
    return TaskResult(success=False, input_path=input_path, error=CANCELLED_MESSAGE, cancelled=True)


def segment_event(seg: AnySegment, stage: str, step: int) -> dict[str, Any]:
    """Describe one streamed cue for the UI: which text it carries and the stage that made it."""
    if "file" in seg:
        return {"event": "segment", "kind": "speech", "stage": stage, "step": step, **seg}
    if "transliterated" in seg:
        kind, text = "transliteration", seg["transliterated"]  # type: ignore[typeddict-item]
    elif "translated" in seg:
        kind, text = "translation", seg["translated"]  # type: ignore[typeddict-item]
    else:
        kind, text = "transcript", seg.get("text", "")
    return {
        "event": "segment", "kind": kind, "stage": stage, "step": step,
        "id": seg["id"], "start": seg["start"], "end": seg["end"], "text": text,
    }
