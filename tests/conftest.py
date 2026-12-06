"""Every test gets its own data folder (settings, fleet / depot / stabling lists, error.log), home folder,
Downloads folder and temporary files folder, all inside pytest's temporary folder, so tests never change a real
user's files and never see what an earlier test left. The network is blocked (a test that needs a reply fakes
`urllib.request.urlopen` itself), the app's module caches and theme settings are reset, and Tk's display scaling is
put back for every new window. `tk_root` and `app` give a window that is closed afterwards, and skip the test when
there is no display."""
import gc
import os
import sys
import tempfile
import urllib.error
import urllib.request

import pytest

from rstools import fsutil

# The Qt window's tests (tests/test_qt_*.py, skipped where PySide6 is not installed). Qt's own Windows platform, not
# its off-screen one: the off-screen platform draws Qt Quick with the software renderer, which leaves out the map's
# own geometry. packaging/run_tests.py runs them on its private desktop, as it does the Tk windows. Direct3D 11 runs
# on Windows' WARP rasteriser: the same code path as on a GPU, on any PC and on GitHub's runners, with the same
# pixels every time.
os.environ.setdefault("QSG_RHI_BACKEND", "d3d11")
os.environ.setdefault("QSG_RHI_PREFER_SOFTWARE_RENDERER", "1")
# Qt Quick draws on the window's own thread in the tests (the app draws on its render thread): on the private desktop
# a picture taken of a Qt Quick window (grabWindow) never came back with the render thread (checked 2026-12-06), and
# drawing on one thread makes each test's frames come in a fixed order.
os.environ.setdefault("QSG_RENDER_LOOP", "basic")

_REAL_DOWNLOADS_DIR = fsutil.downloads_dir


@pytest.fixture
def real_downloads_dir():
    """The real `fsutil.downloads_dir` (every test otherwise gets a temporary Downloads folder)."""
    return _REAL_DOWNLOADS_DIR


_MADE_TK: list = []                          # a Tk window was made during this test
_COLLECT_NEXT: list = []                      # ...so the next test collects its leftovers first
TK_RETRIES: list = []                        # (test, error) for each window that started only on a later try

# TEST-49: on Windows, about one full run in two, a new window failed because Tcl could not read one of its own
# library files ('couldn't read file .../init.tcl: no such file or directory', or 'No error', or 'invalid command
# name "tcl_findLibrary"') although the file was there: at that moment Python read the same file, a Tcl
# interpreter without Tk started, and a second window made straight after started (seen in pytest runs only; 600
# windows made in a loop outside pytest, with or without PDFium or helper processes, never failed). 3.42.39 ruled
# out two more causes: when it failed (any library file, init.tcl, tk.tcl or tk8.6/msgs/en.msg, read part way
# through starting) only the main thread was running, and 800 windows made outside pytest with HOME,
# USERPROFILE, LOCALAPPDATA and APPDATA changed before each (as the fixtures below do), or 600 kept alive with
# widgets, never failed. The cause inside Tcl was not found. Such a start is tried again (and listed at the end
# of the run), and a window that still cannot start where there is a display fails its test instead of skipping
# it as 'no display', so lost coverage is never hidden. Run in parallel (pytest -n), about ten windows a run need a
# second or third try, so five are allowed.
# Those failures were with Tcl/Tk 8.6 (Python 3.14.6), which reads its library from loose files. Python
# 3.14.10 comes with Tcl/Tk 9, which reads it from a zip inside tcl90.dll: no retry was needed in local runs on it
# (3.42.72), and the retry is kept as a safety net.
_TCL_LIBRARY = ("Can't find a usable", "tcl_findLibrary", "couldn't read file")


def display_exists() -> bool:
    """A screen windows can open on (Windows and macOS always have one; elsewhere, an X or Wayland display)."""
    import os
    import sys
    return sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def start_tk(made, self, a, k, tries: int = 5, pause: float = 0.2, display=display_exists):
    """made(self, *a, **k) (tkinter.Tk.__init__), tried again when Tcl could not read its own library; a window
    that cannot start although there is a display fails the test (pytest.fail), so it is not skipped as 'no
    display'."""
    import time
    import tkinter as tk
    for attempt in range(tries):
        try:
            made(self, *a, **k)
            return
        except tk.TclError as exc:
            if not display():
                raise                            # really no display: the test skips, as it says
            if attempt + 1 < tries and any(s in str(exc) for s in _TCL_LIBRARY):
                TK_RETRIES.append((os.environ.get("PYTEST_CURRENT_TEST", ""), str(exc).splitlines()[0][:120]))
                time.sleep(pause)
                continue
            pytest.fail(f"A window could not start although there is a display: {exc}", pytrace=False)


# seconds: the slowest test takes under 50 s with every worker busy (TPT_STUCK_AFTER: for checking this)
STUCK_AFTER = float(os.environ.get("TPT_STUCK_AFTER", "300"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """A test still running after STUCK_AFTER seconds is stuck (a window waiting on itself, say): its stack is
    printed and its process ends, so the run reports it as failed (pytest -n starts a new worker) instead of
    waiting for ever. In 3.42.83's first draft a slow redraw held the whole run for an hour. Just before, the
    native stack and the windows not responding are printed too (stuck_report): a test stuck inside Tk's update()
    shows nothing above it in Python's stack."""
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


_RETRIES_SEEN: list = []                     # every process's retries, as their test reports arrive


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A retry rides on the test's report, so with the tests run in parallel (pytest -n) the main process lists the
    retries every worker made."""
    outcome = yield
    if TK_RETRIES:
        outcome.get_result().user_properties.extend(("TEST-49", retry) for retry in TK_RETRIES)
        TK_RETRIES.clear()


def pytest_runtest_logreport(report):
    _RETRIES_SEEN.extend(value for key, value in report.user_properties if key == "TEST-49")


def pytest_terminal_summary(terminalreporter):
    if _RETRIES_SEEN:
        terminalreporter.write_line(f"TEST-49: {len(_RETRIES_SEEN)} window(s) started on a later try "
                                    "(Tcl could not read its own library at first):")
        for test, error in _RETRIES_SEEN:
            terminalreporter.write_line(f"  {test}: {error}")


def _blocked(*_a, **_k):
    raise urllib.error.URLError("network blocked in tests")


@pytest.fixture(autouse=True)
def _private_folders(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("user")
    for name in ("appdata", "home", "Downloads", "tmp"):
        (base / name).mkdir()
    folder = str(base / "appdata")
    for k in ("LOCALAPPDATA", "APPDATA"):
        monkeypatch.setenv(k, folder)
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(base / "home"))
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: str(base / "Downloads"))
    monkeypatch.setattr(tempfile, "tempdir", str(base / "tmp"))      # nothing is left in the system's temp folder
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    import http.client
    monkeypatch.setattr(http.client.HTTPConnection, "connect", _blocked)
    try:                                    # each run's closing message is shown, whether or not the window has focus
        from rstools import notify
        monkeypatch.setattr(notify, "BOX_ONLY_IN_BACKGROUND", False)
    except ImportError:
        pass
    clipboard = pytest.MonkeyPatch()        # its own: a test's monkeypatch.undo() must not give it the real one
    _private_clipboard(clipboard)
    _reset_caches()
    if _COLLECT_NEXT:                       # what the last window test let go of after its own collection (below)
        _COLLECT_NEXT.clear()
        gc.collect()
    try:
        yield folder
    finally:
        clipboard.undo()
        _reset_caches()
        # a window a test made and closed is freed here, on the main thread: freed later by the garbage collector
        # on a helper thread (a track map read, or the compare engine's process pool), Tcl stops the whole process
        # ("Tcl_Panic") or its variables fail in a later test ("main thread is not in main loop"). pytest and
        # monkeypatch let go of the test's objects only after this, so the next test collects again first.
        if _MADE_TK:
            _MADE_TK.clear()
            gc.collect()
            _COLLECT_NEXT.append(1)


class _Clipboard:
    """A test's own clipboard. Windows has one clipboard for the whole session, the private test desktop included,
    so a test copying to the real one replaced what the owner had copied, and a test reading it failed when another
    process held it open just then ("clipboard cannot be opened, another application grabbed it")."""

    def __init__(self):
        self.text = ""

    def clear(self, *_a, **_k):
        self.text = ""

    def append(self, string, *_a, **_k):
        self.text += str(string)

    def get(self, *_a, **_k):
        if not self.text:
            import tkinter as tk
            raise tk.TclError("CLIPBOARD selection doesn't exist or form \"STRING\" not defined")
        return self.text


class _QtClipboard:
    def __init__(self, board: _Clipboard):
        self.board = board

    def setText(self, text, *_a):
        self.board.text = str(text)

    def text(self, *_a):
        return self.board.text

    def clear(self, *_a):
        self.board.text = ""


def _private_clipboard(monkeypatch):
    """Tk's and Qt's copy and read in a test go to the test's own clipboard (_Clipboard)."""
    board = _Clipboard()
    if "tkinter" in sys.modules:
        import tkinter as tk
        monkeypatch.setattr(tk.Misc, "clipboard_clear", lambda self, **kw: board.clear())
        monkeypatch.setattr(tk.Misc, "clipboard_append", lambda self, string, **kw: board.append(string))
        monkeypatch.setattr(tk.Misc, "clipboard_get", lambda self, **kw: board.get())
    if "PySide6.QtGui" in sys.modules:
        from PySide6.QtGui import QGuiApplication
        fake = _QtClipboard(board)
        monkeypatch.setattr(QGuiApplication, "clipboard", staticmethod(lambda: fake))
        if "PySide6.QtWidgets" in sys.modules:
            from PySide6.QtWidgets import QApplication
            monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: fake))


def pytest_collection_modifyitems(config, items):
    """Every test in a tests/test_qt_*.py file is a Qt window test (marker `qt`): packaging/run_tests.py runs them
    apart from the Tk window tests."""
    for item in items:
        if os.path.basename(str(item.fspath)).startswith("test_qt_"):
            item.add_marker(pytest.mark.qt)


@pytest.fixture(autouse=True, scope="session")
def _qt_test_paths():
    """Qt's standard folders point at its test locations, so no Qt test reads or writes a real user's Qt settings.
    Only in a process that has loaded Qt (a Qt test's module imports it): a Tk test process never loads it."""
    import sys
    if "PySide6.QtCore" in sys.modules:
        from PySide6.QtCore import QStandardPaths
        QStandardPaths.setTestModeEnabled(True)
    yield


def _reset_caches():
    from rstools import branding, filecache, limits, theme
    with filecache._LOCK:
        filecache._STORE.clear()
    limits._cache = None
    branding._chosen.clear()
    theme.COMPACT["on"] = False
    theme.CURRENT.clear()


@pytest.fixture(autouse=True, scope="session")
def _same_tk_scaling():
    """Tk keeps one display connection per process, so `tk scaling` set by one test's window (the app follows the
    display's DPI) would carry on into every window made after it. Each new Tk starts at the first one's value."""
    try:
        import tkinter as tk
    except ImportError:
        yield
        return
    first: dict = {}
    made = tk.Tk.__init__

    def init(self, *a, **k):
        start_tk(made, self, a, k)
        _MADE_TK.append(1)
        if not k.get("useTk", a[3] if len(a) > 3 else True):
            return                           # tkinter.Tcl(): an interpreter with no Tk, so no scaling
        if "scaling" not in first:
            first["scaling"] = self.tk.call("tk", "scaling")
        else:
            self.tk.call("tk", "scaling", first["scaling"])

    tk.Tk.__init__ = init                    # type: ignore[method-assign]
    try:
        yield
    finally:
        tk.Tk.__init__ = made                # type: ignore[method-assign]


@pytest.fixture
def tk_root():
    """A hidden Tk root, destroyed afterwards (the test is skipped when there is no display)."""
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    try:
        yield root
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


@pytest.fixture
def app(monkeypatch):
    """The main window (no start-up update check), closed with `_on_close()` afterwards."""
    tk = pytest.importorskip("tkinter")
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    try:
        window = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        yield window
    finally:
        try:
            window._on_close(ask=False)
        except tk.TclError:
            pass

