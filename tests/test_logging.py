# test_logging.py - unit tests for ccgen.utils.logging

import logging
import pickle

import pytest

import ccgen.utils.logging as log_module


@pytest.fixture(autouse=True)
def isolated_logs(tmp_path, monkeypatch):
    """Point the log file at a temp folder and detach the handler after each test."""
    log_module.configure_logging(enabled=False)
    monkeypatch.setattr(log_module, "get_logs_dir", lambda: str(tmp_path))
    yield tmp_path
    log_module.configure_logging(enabled=False)


class TestConfigureLogging:
    def test_enabled_writes_warnings_to_file(self, isolated_logs):
        log_module.configure_logging(True, "critical")
        logging.getLogger("ccgen.test").warning("disk is full")
        logging.getLogger("ccgen.test").info("routine detail")
        content = (isolated_logs / "ccgen.log").read_text(encoding="utf-8")
        assert "disk is full" in content
        assert "routine detail" not in content

    def test_all_level_records_debug(self, isolated_logs):
        log_module.configure_logging(True, "all")
        logging.getLogger("ccgen.test").debug("fine detail")
        assert "fine detail" in (isolated_logs / "ccgen.log").read_text(encoding="utf-8")

    def test_disabled_detaches_file_handler(self, isolated_logs):
        log_module.configure_logging(True, "all")
        log_module.configure_logging(False, "all")
        logging.getLogger("ccgen.test").error("after disable")
        log_file = isolated_logs / "ccgen.log"
        assert not log_file.exists() or "after disable" not in log_file.read_text(encoding="utf-8")


class TestClearLogs:
    def test_truncates_active_log(self, isolated_logs):
        log_module.configure_logging(True, "all")
        logging.getLogger("ccgen.test").error("old entry")
        assert log_module.clear_logs() is True
        assert (isolated_logs / "ccgen.log").read_text(encoding="utf-8") == ""


class TestTwoProcesses:
    """The engine process sends its records to the window's process, which writes the one log file."""

    @pytest.fixture
    def sent(self, monkeypatch):
        records: list[dict] = []
        choices: list[tuple[bool, str]] = []
        root = logging.getLogger()
        before = list(root.handlers)
        log_module.forward_logs(records.append, lambda *choice: choices.append(choice))
        yield records, choices
        root.handlers[:] = before
        log_module._forward_handler = None

    def test_the_engine_sends_what_the_choice_asks_for_and_writes_no_file(self, sent, isolated_logs):
        records, choices = sent
        log_module.configure_logging(True, "critical")
        logging.getLogger("ccgen.test").info("routine detail")
        try:
            raise ValueError("no such voice")
        except ValueError:
            logging.getLogger("ccgen.test").warning("Voice %s failed", "a", exc_info=True)
        assert choices == [(True, "critical")] and not (isolated_logs / "ccgen.log").exists()
        [record] = records
        assert "Voice a failed" in record["msg"] and "no such voice" in record["msg"]
        assert pickle.loads(pickle.dumps(record)) == record
        log_module.configure_logging(False, "critical")
        logging.getLogger("ccgen.test").critical("after disable")
        assert len(records) == 1

    def test_the_window_writes_them_at_its_own_level(self, isolated_logs):
        log_module.configure_logging(True, "critical")
        for level, text in ((logging.INFO, "routine detail"), (logging.ERROR, "engine trouble")):
            log_module.write_forwarded({"name": "ccgen.engines", "levelno": level, "levelname": "X", "msg": text})
        content = (isolated_logs / "ccgen.log").read_text(encoding="utf-8")
        assert "engine trouble" in content and "routine detail" not in content
