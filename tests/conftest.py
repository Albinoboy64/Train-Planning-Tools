"""Every test gets its own data folder (settings, fleet / depot / stabling lists, error.log), home folder,
Downloads folder and temporary files folder, all inside pytest's temporary folder, so tests never change a real
user's files and never see what an earlier test left. The network is blocked (a test that needs a reply fakes
`urllib.request.urlopen` itself), the clipboard is the test's own, and the app's module caches are reset. A test
stuck for STUCK_AFTER seconds prints what it was waiting on and ends its process."""
import ipaddress
import os
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request

import pytest

from rstools import fsutil, shortcut

# fixtures several test files use (the main window, the track map's world and page, Stock Tools' tab, the next-day
# plan), asked for by name
pytest_plugins = ["shared_fixtures"]

if os.environ.get("TPT_LAZY_IMPORTS") == "1":     # (the whole suite with the app's lazy imports)
    from rstools import lazyload
    lazyload.switch_on()

# The window's tests (tests/test_qt_*.py, skipped where PySide6 is not installed). Qt's own Windows platform, not
# its off-screen one: the off-screen platform draws Qt Quick with the software renderer, which leaves out the map's
# own geometry. packaging/run_tests.py runs them on its private desktop. Direct3D 11 runs on Windows' WARP
# rasteriser: the same code path as on a GPU, on any PC and on GitHub's runners, with the same pixels every time.
os.environ.setdefault("QSG_RHI_BACKEND", "d3d11")
os.environ.setdefault("QSG_RHI_PREFER_SOFTWARE_RENDERER", "1")
# Qt Quick draws on the window's own thread in the tests (the app draws on its render thread): on the private desktop
# a picture taken of a Qt Quick window (grabWindow) never came back with the render thread (checked 2026-12-06), and
# drawing on one thread makes each test's frames come in a fixed order.
os.environ.setdefault("QSG_RENDER_LOOP", "basic")

_REAL_DOWNLOADS_DIR = fsutil.downloads_dir


_REAL_DESKTOP = shortcut.desktop_dir()


@pytest.fixture
def real_desktop():
    """The PC's real desktop folder, to look at only: every test's own `shortcut.desktop_dir` is a temporary folder.
    (Asked for above, as Windows works it out from %USERPROFILE%, which each test has of its own.)"""
    return _REAL_DESKTOP


@pytest.fixture
def real_downloads_dir():
    """The real `fsutil.downloads_dir` (every test otherwise gets a temporary Downloads folder)."""
    return _REAL_DOWNLOADS_DIR


# seconds: the slowest test takes under 50 s with every worker busy (TPT_STUCK_AFTER: for checking this)
STUCK_AFTER = float(os.environ.get("TPT_STUCK_AFTER", "300"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """A test still running after STUCK_AFTER seconds is stuck (a window waiting on itself, say): its stack is
    printed and its process ends, so the run reports it as failed (pytest -n starts a new worker) instead of
    waiting for ever. In 3.42.83's first draft a slow redraw held the whole run for an hour. Just before, the
    native stack and the windows not responding are printed too (stuck_report): a test stuck inside the window's
    own event handling shows nothing above it in Python's stack."""
    import faulthandler
    import stuck_report
    faulthandler.dump_traceback_later(STUCK_AFTER, exit=True)
    try:
        fd = sys.stderr.fileno()                 # where faulthandler writes (it takes sys.stderr the same way)
    except (AttributeError, ValueError, OSError):
        fd = 2
    cancel = stuck_report.start(STUCK_AFTER, lambda text: os.write(fd, text.encode("utf-8", "replace")))
    try:
        yield
    finally:
        cancel()
        faulthandler.cancel_dump_traceback_later()


def _order_seed(config) -> str:
    """The random test order's seed (pytest-randomly), '' when the order is not shuffled (-p no:randomly)."""
    if not config.pluginmanager.has_plugin("randomly"):
        return ""
    try:
        seed = config.getoption("randomly_seed")
    except ValueError:
        return ""
    return "" if seed in (None, "last") else str(seed)


_STARTED: list = []


def pytest_sessionstart(session):
    _STARTED[:] = [time.monotonic()]


def delete_closed_windows() -> None:
    """The windows a test closed, deleted as it ends. pytest-qt only queues their deletion, and processEvents() never
    runs that queue, so they lived on into later tests with their timers: a closed track map asked about its maps in
    another test, and the worker ended with heap corruption on GitHub (5.0.88)."""
    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is not None:
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def let_go_of_keys() -> None:
    """Ctrl, Shift and Alt let go as a test ends. Qt goes on holding a key pressed with qtbot.keyClick until the next
    key, so a later test's click on a row was a Ctrl+click and picked no row (5.0.90)."""
    if "PySide6.QtTest" not in sys.modules or "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget
    if QApplication.instance() is not None and QApplication.keyboardModifiers() != Qt.KeyboardModifier.NoModifier:
        QTest.keyRelease(QWidget(), Qt.Key.Key_Control)


def put_windows_away() -> None:
    """Every window the tests left, deleted while Qt is whole. pytest-qt closes a test's windows and queues their
    deletion, and nothing runs the queue after a process's last test: when that window held a map, the process ended
    with an access violation (145 of them in December 2026, none failing a test as they were all over by then).
    A window still open is deleted without closing it: closing saves settings, and the tests' own folders are gone."""
    if "PySide6.QtWidgets" not in sys.modules:
        return
    import shiboken6
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        return
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    for w in QApplication.topLevelWidgets():
        if shiboken6.isValid(w) and w.parentWidget() is None:
            shiboken6.delete(w)


def pytest_sessionfinish(session):
    put_windows_away()


def counts_text(stats, seconds: float) -> str:
    """'2,426 passed, 3 skipped in 135.7 s': the run's results by kind (0s left out), for GitHub's run summary."""
    kinds = ("passed", "failed", "error", "skipped", "xfailed", "xpassed")
    counts = [(len([r for r in stats.get(k, ()) if getattr(r, "when", "call") in ("call", "setup", "teardown")]), k)
              for k in kinds]
    return ", ".join(f"{n:,} {k}" for n, k in counts if n) + f" in {seconds:.1f} s"


def file_times(stats) -> dict:
    """Seconds each test file took, set-up, call and tear-down summed over its tests, as packaging/test_times.json
    keeps them (run_tests.py --shard shares the files out by these)."""
    times: dict = {}
    for reports in stats.values():
        for rep in reports:
            nodeid = getattr(rep, "nodeid", "")
            if getattr(rep, "when", None) in ("setup", "call", "teardown") and nodeid.startswith("tests/"):
                name = nodeid.split("::", 1)[0]
                times[name] = times.get(name, 0.0) + float(getattr(rep, "duration", 0.0) or 0.0)
    return {k: round(v, 1) for k, v in sorted(times.items())}


def slowest(stats, count: int = 10) -> list:
    """The `count` slowest tests' (seconds, test) by their call alone, slowest first."""
    calls = [(float(getattr(rep, "duration", 0.0) or 0.0), rep.nodeid)
             for reports in stats.values() for rep in reports if getattr(rep, "when", None) == "call"]
    return sorted(calls, reverse=True)[:count]


FAILURES_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "build", "test-failures.log")


def failures_text(stats, seed: str, when: str) -> str:
    """Each failed test's whole report, with the run's date and order, '' when none failed."""
    failed = [rep for kind in ("failed", "error") for rep in stats.get(kind, ()) if hasattr(rep, "longreprtext")]
    if not failed:
        return ""
    head = f"==== {when}, --randomly-seed={seed or 'none'}, {len(failed)} failed\n"
    return head + "".join(f"---- {rep.nodeid} ({getattr(rep, 'when', '')})\n{rep.longreprtext}\n"
                          + "".join(f"[{name}]\n{text}\n" for name, text in rep.sections) for rep in failed)


def _keep_failures(terminalreporter, seed: str) -> None:
    """Failures are kept in build/test-failures.log, whatever the run's output was cut down to: a test that failed
    once in a busy run on 23 Dec 2026 could not be explained later, as only its name had been kept."""
    if hasattr(terminalreporter.config, "workerinput"):
        return
    text = failures_text(terminalreporter.stats, seed, time.strftime("%Y-%m-%d %H:%M"))
    if text:
        try:
            os.makedirs(os.path.dirname(FAILURES_LOG), exist_ok=True)
            with open(FAILURES_LOG, "a", encoding="utf-8", errors="replace") as fh:
                fh.write(text)
            terminalreporter.write_line("The failures' full text is kept in build/test-failures.log.")
        except OSError:
            pass


def pytest_terminal_summary(terminalreporter):
    """The run's test count and time and the random test order's seed (so a failure that depends on the order can
    be run again in the same order, `--randomly-seed=N`) in GitHub's run summary, and the speed figures tests
    measure (record_property("timing", text)), at the end of the run and in GitHub's run summary. Speed is reported,
    never checked against a limit, as a busy PC makes any test slower (4.37.26). The figures come back from
    pytest -n's workers with each test's report."""
    seed = _order_seed(terminalreporter.config)
    _keep_failures(terminalreporter, seed)
    summary = None if hasattr(terminalreporter.config, "workerinput") else os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:                                       # (pytest -n's workers write none: the main run has it all)
        took = time.monotonic() - _STARTED[0] if _STARTED else 0.0
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"Tests: {counts_text(terminalreporter.stats, took)}\n\n")
            fh.write("Slowest tests: " + ", ".join(f"`{name}` {secs:.1f} s"
                                                   for secs, name in slowest(terminalreporter.stats, 5)) + "\n\n")
    times_out = os.environ.get("TPT_TEST_TIMES")       # (stage 2: each shard's times on GitHub's runner)
    if times_out and not hasattr(terminalreporter.config, "workerinput"):
        import json
        with open(times_out, "w", encoding="utf-8") as fh:
            json.dump(file_times(terminalreporter.stats), fh, indent=0)
    if seed:
        terminalreporter.write_line(f"Test order: --randomly-seed={seed} runs the tests in this order again.")
        if summary:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write(f"Test order seed: `--randomly-seed={seed}`\n\n")
    found = []
    for reports in terminalreporter.stats.values():
        for rep in reports:
            if getattr(rep, "when", None) == "call":
                found += [str(v) for k, v in getattr(rep, "user_properties", ()) if k == "timing"]
    if not found:
        return
    terminalreporter.write_sep("-", "speed (measured, not checked)")
    for line in sorted(found):
        terminalreporter.write_line(line)
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Speed (measured, not checked)\n\n" + "".join(f"- {line}\n" for line in sorted(found)))


def _blocked(*_a, **_k):
    raise urllib.error.URLError("network blocked in tests")


_CONNECT = socket.socket.connect


def _local_only(sock, address):
    """A raw socket (Live's STOMP client, say) reaches only this PC: a test that forgot to point Live at FakeFeed
    must not reach Network Rail's real feed."""
    if isinstance(address, tuple) and address:
        try:
            local = ipaddress.ip_address(str(address[0]).split("%")[0]).is_loopback
        except ValueError:
            local = address[0] == "localhost"
        if not local:
            raise OSError(f"network blocked in tests ({address[0]})")
    return _CONNECT(sock, address)


@pytest.fixture(autouse=True)
def _private_folders(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("user")
    for name in ("appdata", "home", "Downloads", "Desktop", "tmp"):
        (base / name).mkdir()
    folder = str(base / "appdata")
    for k in ("LOCALAPPDATA", "APPDATA"):
        monkeypatch.setenv(k, folder)
    monkeypatch.delenv("TPT_DATA_DIR", raising=False)       # (it wins over both: every test shared one data folder)
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(base / "home"))
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: str(base / "Downloads"))
    monkeypatch.setattr(shortcut, "desktop_dir", lambda: str(base / "Desktop"))   # (never the real desktop)
    monkeypatch.setattr(tempfile, "tempdir", str(base / "tmp"))      # nothing is left in the system's temp folder
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    import http.client
    monkeypatch.setattr(http.client.HTTPConnection, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _local_only)
    clipboard = pytest.MonkeyPatch()        # its own: a test's monkeypatch.undo() must not give it the real one
    _private_clipboard(clipboard)
    _reset_caches()
    try:
        yield folder
    finally:
        if "tpt_qt.workers" in sys.modules:   # a window's helper threads end with its test, not in a later one
            sys.modules["tpt_qt.workers"].wait()
        delete_closed_windows()
        let_go_of_keys()
        clipboard.undo()
        _reset_caches()


class _Clipboard:
    """A test's own clipboard. Windows has one clipboard for the whole session, the private test desktop included,
    so a test copying to the real one replaced what the owner had copied, and a test reading it failed when another
    process held it open just then."""

    def __init__(self):
        self.text = ""

    def setText(self, text, *_a):
        self.text = str(text)

    def clear(self, *_a):
        self.text = ""


class _QtClipboard:
    def __init__(self, board: _Clipboard):
        self.board = board

    def setText(self, text, *_a):
        self.board.setText(text)

    def text(self, *_a):
        return self.board.text

    def clear(self, *_a):
        self.board.clear()


def _private_clipboard(monkeypatch):
    """Copying and reading the clipboard in a test go to the test's own (_Clipboard)."""
    if "PySide6" in sys.modules and "PySide6.QtGui" not in sys.modules:
        import PySide6.QtWidgets  # noqa: F401  (a window test whose Qt loads only in a fixture: main_window)
    if "PySide6.QtGui" in sys.modules:
        from PySide6.QtGui import QGuiApplication
        fake = _QtClipboard(_Clipboard())
        monkeypatch.setattr(QGuiApplication, "clipboard", staticmethod(lambda: fake))
        if "PySide6.QtWidgets" in sys.modules:
            from PySide6.QtWidgets import QApplication
            monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: fake))


@pytest.fixture(autouse=True, scope="session")
def _qt_test_paths():
    """Qt's standard folders point at its test locations, so no test reads or writes a real user's Qt settings.
    Only in a process that has loaded Qt (a window test's module imports it)."""
    if "PySide6" in sys.modules:           # (Qt's parts may load only in a fixture: main_window)
        from PySide6.QtCore import QStandardPaths
        QStandardPaths.setTestModeEnabled(True)
    yield


def _reset_caches():
    from rstools import branding, filecache, limits
    with filecache._LOCK:
        filecache._STORE.clear()
    limits._cache = None
    branding._chosen.clear()
    for name, reset in (("rstools.livefeed.servicecodes", "forget"), ("rstools.statspack.loadings", "forget_crs")):
        if name in sys.modules:                         # (lists kept in a test's settings folder are read again)
            getattr(sys.modules[name], reset)()
