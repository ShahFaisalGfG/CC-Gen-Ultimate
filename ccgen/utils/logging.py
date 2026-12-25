# logging.py - log file location and runtime configuration for CC-Gen-Ultimate
#
# The "logging" settings section decides whether a rotating log file is written and how much
# goes into it: "critical" keeps warnings and errors only, "all" records full debug detail.
# Console output (when a console exists) always stays at debug level for development.
#
# The app's window and its engines are two processes (ccgen/api/engine_process.py), and only the
# window's writes the file: two writers would get in each other's way when it rotates. The engine
# process hands its records, and a change of these settings, to forward_logs' callbacks instead.

import glob
import logging
import os
import sys
from logging.handlers import QueueHandler, RotatingFileHandler
from typing import Any, Callable, Optional

from ccgen.config.defaults import AppInfo, LoggingDefaults

_FORMAT = "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s"
_LEVELS = {"critical": logging.WARNING, "all": logging.DEBUG}
# Third-party libraries that log every HTTP request or tensor op at debug level. torio (torchaudio's
# FFmpeg bridge, unused here) logs a traceback for each FFmpeg version it doesn't find.
_NOISY_LOGGERS = (
    "urllib3", "httpx", "httpcore", "filelock", "huggingface_hub", "matplotlib", "PIL", "argostranslate", "stanza",
    "torio",
)

_file_handler: Optional[RotatingFileHandler] = None


class _ForwardHandler(QueueHandler):
    """Hands each finished record to another process, as plain values."""

    def __init__(self, send: Callable[[dict[str, Any]], None], choose: Callable[[bool, str], None]) -> None:
        super().__init__(queue=None)  # type: ignore[arg-type]
        self._send = send
        self.choose = choose

    def enqueue(self, record: logging.LogRecord) -> None:
        self._send(dict(record.__dict__))


_forward_handler: Optional[_ForwardHandler] = None


def forward_logs(send: Callable[[dict[str, Any]], None], choose: Callable[[bool, str], None]) -> None:
    """Give this process's records to `send` rather than the log file, and the logging choices
    (enabled, level) to `choose`. The other process passes them to write_forwarded and
    configure_logging."""
    global _forward_handler
    _forward_handler = _ForwardHandler(send, choose)
    logging.getLogger().addHandler(_forward_handler)


def write_forwarded(values: dict[str, Any]) -> None:
    """Write a record another process sent to the log file, when its level belongs there."""
    if _file_handler is not None and values["levelno"] >= _file_handler.level:
        _file_handler.handle(logging.makeLogRecord(values))


def get_logs_dir() -> str:
    """Return the logs directory path, creating it if needed."""
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        logs_dir = os.path.join(appdata, AppInfo.APP_NAME, "logs")
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        logs_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "logs")
    os.makedirs(logs_dir, exist_ok=True)
    return logs_dir


def get_log_file() -> str:
    """Return the path of the active log file."""
    return os.path.join(get_logs_dir(), LoggingDefaults.LOG_FILE_NAME)


def configure_logging(
    enabled: bool = LoggingDefaults.ENABLE_LOGS, level: str = LoggingDefaults.DEFAULT_LOG_LEVEL, console: bool = True,
) -> None:
    """Apply the logging preferences: attach, retune, or detach the rotating log file.

    Safe to call repeatedly; the settings service calls it again whenever a logging
    preference changes, so the new choice applies without restarting the app. `console` False
    leaves the console alone (the command line keeps it for its own words).
    """
    global _file_handler
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    has_console = any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
                      for h in root.handlers)
    if console and not has_console:
        if sys.stderr is not None:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
            root.addHandler(handler)
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)

    if _forward_handler is not None:
        # The process with the log file filters again by the same choice; this saves sending the rest.
        _forward_handler.setLevel(_LEVELS.get(level, logging.WARNING) if enabled else logging.CRITICAL + 1)
        _forward_handler.choose(enabled, level)
        return
    if not enabled:
        _detach_file_handler()
        return
    if _file_handler is None:
        try:
            _file_handler = RotatingFileHandler(
                get_log_file(),
                maxBytes=LoggingDefaults.MAX_LOG_BYTES,
                backupCount=LoggingDefaults.LOG_BACKUP_COUNT,
                encoding="utf-8",
                delay=True,
            )
            _file_handler.setFormatter(logging.Formatter(_FORMAT))
            root.addHandler(_file_handler)
        except OSError:
            logging.getLogger(__name__).warning("Could not open the log file", exc_info=True)
            _file_handler = None
            return
    _file_handler.setLevel(_LEVELS.get(level, logging.WARNING))


def configure_from_settings(settings: dict[str, Any], console: bool = True) -> None:
    """Apply the "logging" section of a settings dictionary (`console` as for configure_logging)."""
    prefs = settings.get("logging", {})
    configure_logging(
        bool(prefs.get("enable_logs", LoggingDefaults.ENABLE_LOGS)),
        str(prefs.get("log_level", LoggingDefaults.DEFAULT_LOG_LEVEL)),
        console,
    )


def clear_logs() -> bool:
    """Empty the current log file and delete rotated backups. Returns True on success."""
    try:
        if _file_handler is not None:
            _file_handler.acquire()
            try:
                if _file_handler.stream is not None:
                    _file_handler.stream.seek(0)
                    _file_handler.stream.truncate()
            finally:
                _file_handler.release()
        elif os.path.exists(get_log_file()):
            open(get_log_file(), "w", encoding="utf-8").close()
        for backup in glob.glob(f"{get_log_file()}.*"):
            os.remove(backup)
        return True
    except OSError:
        logging.getLogger(__name__).warning("Could not clear log files", exc_info=True)
        return False


def _detach_file_handler() -> None:
    """Remove and close the log file handler, if attached."""
    global _file_handler
    if _file_handler is not None:
        logging.getLogger().removeHandler(_file_handler)
        _file_handler.close()
        _file_handler = None
