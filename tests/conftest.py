"""Every test gets its own data folder (settings, fleet / depot / stabling lists, error.log), home folder,
Downloads folder and temporary files folder, all inside pytest's temporary folder, so tests never change a real
user's files and never see what an earlier test left. The network is blocked (a test that needs a reply fakes
`urllib.request.urlopen` itself), the app's module caches and theme settings are reset, and Tk's display scaling is
put back for every new window. `tk_root` and `app` give a window that is closed afterwards, and skip the test when
there is no display."""
import gc
import tempfile
import urllib.error
import urllib.request

import pytest

from rstools import fsutil

_REAL_DOWNLOADS_DIR = fsutil.downloads_dir


@pytest.fixture
def real_downloads_dir():
    """The real `fsutil.downloads_dir` (every test otherwise gets a temporary Downloads folder)."""
    return _REAL_DOWNLOADS_DIR


_MADE_TK: list = []                          # a Tk window was made during this test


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
    _reset_caches()
    try:
        yield folder
    finally:
        _reset_caches()
        # a window a test made and closed is freed here, on the main thread: freed later by the garbage collector
        # on a helper thread (a track map read, say), Tcl stops the whole process ("Tcl_Panic")
        if _MADE_TK:
            _MADE_TK.clear()
            gc.collect()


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
        made(self, *a, **k)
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

