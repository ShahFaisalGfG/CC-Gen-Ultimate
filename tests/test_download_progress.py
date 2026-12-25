# test_download_progress.py — unit tests for ccgen.utils.download_progress

import hashlib
import importlib
import io
import sys
import threading
import urllib.error
import zipfile
from email.message import Message
from unittest.mock import MagicMock, patch

import faster_whisper.utils as fw_utils
import pytest
from huggingface_hub import constants as hf_constants

from ccgen.utils import download_progress as download_module
from ccgen.utils.download_progress import (
    _HF_DOWNLOAD_CHUNK_SIZE,
    DownloadCancelled,
    _ReportingTqdm,
    _report_bytes,
    cancellable,
    download_archive,
    download_file,
    download_progress,
    retry_hf_load,
)

_hf_snapshot_module = importlib.import_module("huggingface_hub._snapshot_download")
# huggingface_hub.utils exports a class of the same name, which `import ... as` would give.
_hf_tqdm_module = sys.modules["huggingface_hub.utils.tqdm"]


def _monotonic_sequence(values):
    """Return a side_effect function that yields `values` then repeats the last one."""
    iterator = iter(values)

    def _next_value(*_args, **_kwargs):
        try:
            return next(iterator)
        except StopIteration:
            return values[-1]

    return _next_value


class TestDownloadProgressPatching:
    def test_patches_fw_disabled_tqdm(self):
        original = fw_utils.disabled_tqdm
        with download_progress(lambda done, total: None):
            assert fw_utils.disabled_tqdm is _ReportingTqdm
        assert fw_utils.disabled_tqdm is original

    def test_patches_hf_tqdm_module(self):
        original = _hf_tqdm_module.tqdm
        with download_progress(lambda done, total: None):
            assert _hf_tqdm_module.tqdm is _ReportingTqdm
        assert _hf_tqdm_module.tqdm is original

    def test_patches_hf_snapshot_module_hf_tqdm(self):
        # huggingface_hub._snapshot_download does `from .utils.tqdm import tqdm as hf_tqdm` at
        # import time and passes a caller's tqdm_class straight through for its aggregate
        # byte-progress bar - patching only huggingface_hub.utils.tqdm's own `tqdm` attribute
        # (test_patches_hf_tqdm_module above) never reaches this already-bound name, which is
        # exactly what left Whisper model downloads (routed through snapshot_download) with no
        # progress reporting at all.
        original = _hf_snapshot_module.hf_tqdm
        with download_progress(lambda done, total: None):
            assert _hf_snapshot_module.hf_tqdm is _ReportingTqdm
        assert _hf_snapshot_module.hf_tqdm is original

    def test_shrinks_hf_download_chunk_size(self):
        # huggingface_hub's http_get() fires exactly one tqdm.update() per chunk read, so its
        # 10 MB default can cover a large fraction of a small model in a single jump - showing
        # as "stuck" then leaping to 100%. Shrinking it while active makes real transfers
        # report much more often.
        original = hf_constants.DOWNLOAD_CHUNK_SIZE
        with download_progress(lambda done, total: None):
            assert hf_constants.DOWNLOAD_CHUNK_SIZE == _HF_DOWNLOAD_CHUNK_SIZE
            assert hf_constants.DOWNLOAD_CHUNK_SIZE < original
        assert hf_constants.DOWNLOAD_CHUNK_SIZE == original

    def test_restores_all_patches_on_exception(self):
        original_fw = fw_utils.disabled_tqdm
        original_hf = _hf_tqdm_module.tqdm
        original_hf_snapshot = _hf_snapshot_module.hf_tqdm
        original_chunk_size = hf_constants.DOWNLOAD_CHUNK_SIZE
        with pytest.raises(ValueError):
            with download_progress(lambda done, total: None):
                raise ValueError("boom")
        assert fw_utils.disabled_tqdm is original_fw
        assert _hf_tqdm_module.tqdm is original_hf
        assert _hf_snapshot_module.hf_tqdm is original_hf_snapshot
        assert hf_constants.DOWNLOAD_CHUNK_SIZE == original_chunk_size

    def test_leaves_out_a_library_that_is_not_loaded(self, monkeypatch):
        monkeypatch.delitem(sys.modules, "faster_whisper.utils")
        original = fw_utils.disabled_tqdm
        with download_progress(lambda done, total: None):
            assert fw_utils.disabled_tqdm is original
        assert "faster_whisper.utils" not in sys.modules

    def test_callback_none_is_complete_noop(self):
        original_fw = fw_utils.disabled_tqdm
        original_hf = _hf_tqdm_module.tqdm
        with download_progress(None):
            assert fw_utils.disabled_tqdm is original_fw
            assert _hf_tqdm_module.tqdm is original_hf

    def test_nested_context_restores_outer_callback(self):
        outer_calls = []
        inner_calls = []
        with download_progress(lambda done, total: outer_calls.append((done, total))):
            with download_progress(lambda done, total: inner_calls.append((done, total))):
                _report_bytes(1, 2)
            _report_bytes(3, 4)
        assert inner_calls == [(1, 2)]
        assert outer_calls == [(3, 4)]


class TestReportingTqdm:
    def test_forces_disable_true(self):
        with download_progress(lambda done, total: None):
            bar = _ReportingTqdm(total=100, disable=False)
            assert bar.disable is True
            bar.close()

    def test_update_throttles_within_interval_but_not_across_it(self):
        # bar.n advances on every update() regardless of the disable flag (update() bypasses
        # tqdm's own disabled no-op counting). Shrinking huggingface_hub's download chunk
        # size (see _HF_DOWNLOAD_CHUNK_SIZE) means real downloads now report far more often,
        # so a modest throttle keeps the UI from being flooded: calls within
        # _REPORT_INTERVAL_S of the last report are dropped, calls at or past it get through.
        reports = []
        with patch(
            "ccgen.utils.download_progress.time.monotonic",
            side_effect=_monotonic_sequence([100.0, 100.05, 100.3]),
        ):
            with download_progress(lambda done, total: reports.append((done, total))):
                bar = _ReportingTqdm(total=100, unit="B")
                bar.update(10)  # t=100.0, first call - always reports
                bar.update(10)  # t=100.05, within the interval - dropped
                bar.update(10)  # t=100.3, past the interval - reports
        assert reports == [(10, 100), (30, 100)]

    def test_close_forces_final_report(self):
        reports = []
        with patch(
            "ccgen.utils.download_progress.time.monotonic",
            side_effect=_monotonic_sequence([100.0, 100.01]),
        ):
            with download_progress(lambda done, total: reports.append((done, total))):
                bar = _ReportingTqdm(total=100, unit="B")
                bar.update(10)
                bar.close()
        assert reports == [(10, 100), (10, 100)]

    def test_callback_exception_is_swallowed(self):
        def bad_callback(done, total):
            raise RuntimeError("callback exploded")

        with download_progress(bad_callback):
            bar = _ReportingTqdm(total=100, unit="B")
            bar.update(10)
            bar.close()

    def test_non_byte_bar_is_never_reported(self):
        # snapshot_download drives a second bar through this same class for its
        # "Fetching N files" count (no unit="B" kwarg) alongside the real byte-progress
        # bar - reporting it would flash a misleading (0, file_count) after a download
        # already reached 100%, so only unit="B" bars may reach the callback.
        reports = []
        with download_progress(lambda done, total: reports.append((done, total))):
            bar = _ReportingTqdm(total=4)
            bar.update(1)
            bar.close()
        assert reports == []

    def test_reports_when_updated_from_a_different_thread(self):
        # huggingface_hub's snapshot_download fans per-file downloads out onto its own
        # ThreadPoolExecutor - the bar is constructed on the thread inside
        # download_progress()'s `with` block, but update()/close() fire from a worker
        # thread that never had `_state.callback` set on it.
        reports = []
        with download_progress(lambda done, total: reports.append((done, total))):
            bar = _ReportingTqdm(total=100, unit="B")
            worker = threading.Thread(target=lambda: (bar.update(50), bar.close()))
            worker.start()
            worker.join()
        assert reports == [(50, 100), (50, 100)]

    def test_update_raises_when_cancelled(self):
        with download_progress(lambda done, total: None):
            with cancellable(lambda: True):
                bar = _ReportingTqdm(total=100, unit="B")
                with pytest.raises(DownloadCancelled):
                    bar.update(10)

    def test_update_does_not_raise_when_not_cancelled(self):
        with download_progress(lambda done, total: None):
            with cancellable(lambda: False):
                bar = _ReportingTqdm(total=100, unit="B")
                bar.update(10)  # must not raise


class _Site:
    """A web server's side of urlopen(): one file, with connections that break when told to."""

    def __init__(self, data, breaks=(), ranges=True):
        self.data = data
        self.breaks = list(breaks)  # bytes sent before each connection breaks; then they hold
        self.ranges = ranges
        self.asked = []

    def urlopen(self, request, timeout):
        wanted = request.get_header("Range")
        self.asked.append(wanted)
        start = int(wanted[len("bytes="):-1]) if wanted and self.ranges else 0
        if wanted and self.ranges and start >= len(self.data):
            raise urllib.error.HTTPError(request.full_url, 416, "Range Not Satisfiable", Message(), None)
        rest = self.data[start:]
        sent = rest[:self.breaks.pop(0)] if self.breaks else rest
        response = io.BytesIO(sent)
        response.status = 206 if wanted and self.ranges else 200
        response.headers = {"Content-Length": str(len(rest))}
        return response


def _zip(content=b"model"):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("package/model.bin", content)
    return packed.getvalue()


@pytest.fixture
def site(monkeypatch):
    def build(data, **kwargs):
        built = _Site(data, **kwargs)
        monkeypatch.setattr(download_module.urllib.request, "urlopen", built.urlopen)
        return built

    monkeypatch.setattr(download_module.time, "sleep", lambda seconds: None)
    return build


class TestDownloads:
    DATA = bytes(range(256)) * 40

    def _fetch(self, target, data=DATA):
        download_file("https://example.com/model", str(target), len(data), hashlib.sha256(data).hexdigest())

    def test_the_bytes_are_reported(self, site, tmp_path):
        site(self.DATA)
        progress = []
        with download_progress(lambda done, total: progress.append((done, total))):
            self._fetch(tmp_path / "model.onnx")
        assert (tmp_path / "model.onnx").read_bytes() == self.DATA
        assert progress == [(len(self.DATA), len(self.DATA))]

    def test_a_broken_connection_continues_where_it_stopped(self, site, tmp_path):
        server = site(self.DATA, breaks=[1000, 500])
        self._fetch(tmp_path / "model.onnx")
        assert server.asked == [None, "bytes=1000-", "bytes=1500-"]
        assert (tmp_path / "model.onnx").read_bytes() == self.DATA

    def test_a_cancelled_download_continues_next_time(self, site, tmp_path, monkeypatch):
        monkeypatch.setattr(download_module, "_FILE_CHUNK_SIZE", 1000)
        server = site(self.DATA)
        with cancellable(lambda: True), pytest.raises(DownloadCancelled):
            self._fetch(tmp_path / "model.onnx")
        assert not (tmp_path / "model.onnx").exists()
        self._fetch(tmp_path / "model.onnx")
        assert server.asked == [None, "bytes=1000-"]  # and no try after the cancel
        assert [p.name for p in tmp_path.iterdir()] == ["model.onnx"]

    def test_a_whole_part_is_only_checked(self, site, tmp_path):
        server = site(self.DATA)
        (tmp_path / "model.onnx.part").write_bytes(self.DATA)
        self._fetch(tmp_path / "model.onnx")
        assert len(server.asked) == 1 and (tmp_path / "model.onnx").exists()

    def test_a_part_of_another_file_is_fetched_again(self, site, tmp_path):
        server = site(self.DATA)
        (tmp_path / "model.onnx.part").write_bytes(b"an older version")
        self._fetch(tmp_path / "model.onnx")
        assert server.asked[-1] is None and (tmp_path / "model.onnx").read_bytes() == self.DATA

    def test_a_server_without_ranges_sends_the_whole_file_again(self, site, tmp_path):
        site(self.DATA, breaks=[1000], ranges=False)
        self._fetch(tmp_path / "model.onnx")
        assert (tmp_path / "model.onnx").read_bytes() == self.DATA

    def test_a_damaged_file_is_reported_and_removed(self, site, tmp_path):
        site(b"something else")
        with pytest.raises(RuntimeError, match="damaged"):
            self._fetch(tmp_path / "model.onnx")
        assert list(tmp_path.iterdir()) == []

    def test_no_connection_is_given_up_after_a_few_tries(self, monkeypatch, tmp_path):
        monkeypatch.setattr(download_module.time, "sleep", lambda seconds: None)
        opened = MagicMock(side_effect=urllib.error.URLError("getaddrinfo failed"))
        monkeypatch.setattr(download_module.urllib.request, "urlopen", opened)
        with pytest.raises(urllib.error.URLError):
            self._fetch(tmp_path / "model.onnx")
        assert opened.call_count == download_module._FETCH_TRIES

    def test_an_archive_is_checked_by_its_own_checksums(self, site, tmp_path):
        packed = _zip()
        site(packed, breaks=[20])
        download_archive(["ipfs://x", "https://example.com/en_es"], str(tmp_path / "en_es.argosmodel"))
        assert (tmp_path / "en_es.argosmodel").read_bytes() == packed

    def test_a_page_instead_of_an_archive_is_damage(self, site, tmp_path):
        site(b"<html>Not found</html>")
        with pytest.raises(RuntimeError, match="damaged"):
            download_archive(["https://example.com/en_es"], str(tmp_path / "en_es.argosmodel"))


class TestRetryHfLoad:
    def test_returns_result_on_first_success(self):
        result = retry_hf_load(lambda: "loaded")
        assert result == "loaded"

    def test_retries_after_transient_failure(self):
        attempts = {"count": 0}

        def flaky():
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise OSError("cold download race")
            return "loaded"

        with patch("ccgen.utils.download_progress.time.sleep"):
            result = retry_hf_load(flaky)
        assert result == "loaded"
        assert attempts["count"] == 3

    def test_raises_last_error_after_exhausting_attempts(self):
        def always_fails():
            raise OSError("still failing")

        with patch("ccgen.utils.download_progress.time.sleep"):
            with pytest.raises(OSError, match="still failing"):
                retry_hf_load(always_fails, attempts=2)

    def test_does_not_sleep_after_final_attempt(self):
        with patch("ccgen.utils.download_progress.time.sleep") as mock_sleep:
            with pytest.raises(OSError):
                retry_hf_load(lambda: (_ for _ in ()).throw(OSError("boom")), attempts=2)
        assert mock_sleep.call_count == 1

    def test_reraises_cancelled_without_retrying(self):
        attempts = {"count": 0}

        def cancels_immediately():
            attempts["count"] += 1
            raise DownloadCancelled("cancelled")

        with patch("ccgen.utils.download_progress.time.sleep") as mock_sleep:
            with pytest.raises(DownloadCancelled):
                retry_hf_load(cancels_immediately, attempts=3)
        assert attempts["count"] == 1
        mock_sleep.assert_not_called()


class TestCancellable:
    def test_activates_cancel_check_for_nested_bars(self):
        with download_progress(lambda done, total: None):
            with cancellable(lambda: True):
                bar = _ReportingTqdm(total=100, unit="B")
                assert bar._cancel_check is not None
                assert bar._cancel_check()

    def test_none_is_complete_noop(self):
        with download_progress(lambda done, total: None):
            with cancellable(None):
                bar = _ReportingTqdm(total=100, unit="B")
                assert bar._cancel_check is None

    def test_restores_previous_check_on_exit(self):
        with download_progress(lambda done, total: None):
            with cancellable(lambda: False):
                with cancellable(lambda: True):
                    bar = _ReportingTqdm(total=100, unit="B")
                    assert bar._cancel_check is not None
                    assert bar._cancel_check() is True
                bar = _ReportingTqdm(total=100, unit="B")
                assert bar._cancel_check is not None
                assert bar._cancel_check() is False
