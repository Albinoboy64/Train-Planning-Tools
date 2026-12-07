"""The test set-up itself (tests/conftest.py): no test reaches the network, sees another test's data folder, home,
Downloads or temporary files, or inherits a window setting from a test before it."""
import os
import tempfile
import urllib.error
import urllib.request

import pytest

_SEEN: list = []


def test_the_network_is_blocked():
    from rstools import updater
    with pytest.raises(urllib.error.URLError, match="blocked"):
        urllib.request.urlopen("https://api.github.com/", timeout=1)
    with pytest.raises(updater.UpdateError):
        updater.latest_release()                                     # what the window's start-up check calls


@pytest.mark.parametrize("run", [1, 2])
def test_each_test_has_its_own_folders(run, tmp_path_factory):
    from rstools import branding, fsutil
    base = str(tmp_path_factory.getbasetemp())
    folders = [branding.settings_dir(), os.path.expanduser("~"), fsutil.downloads_dir(), tempfile.mkdtemp()]
    assert all(os.path.abspath(f).startswith(base) for f in folders), folders
    assert not os.listdir(fsutil.downloads_dir())
    for earlier in _SEEN:
        assert not set(earlier) & set(folders), (earlier, folders)   # nothing shared with the other run
    _SEEN.append(folders)


@pytest.mark.parametrize("run", [1, 2])
def test_window_settings_do_not_carry_over(run, tk_root):
    from rstools import theme
    assert theme.COMPACT["on"] is False and theme.CURRENT == {}
    assert float(tk_root.tk.call("tk", "scaling")) < 2.5             # not the value an earlier run left
    theme.COMPACT["on"] = True
    theme.CURRENT["bg"] = "#000000"
    tk_root.tk.call("tk", "scaling", 3.0)                            # (as the app does on a 300% display)


def test_a_window_that_cannot_start_where_there_is_a_display_fails_its_test():
    """TEST-49: Tcl failing to read its own library (seen on Windows, about one run in two) is tried again; a window
    that still cannot start where there is a display fails the test rather than skipping it as 'no display'; with
    no display, the TclError reaches the test (which skips)."""
    import tkinter as tk
    import conftest
    tries = []

    def flaky(_self, *a, **k):
        tries.append(1)
        if len(tries) == 1:
            raise tk.TclError('Can\'t find a usable init.tcl ...: couldn\'t read file "init.tcl": no such file')
    before = len(conftest.TK_RETRIES)
    conftest.start_tk(flaky, None, (), {}, pause=0, display=lambda: True)
    assert len(tries) == 2 and len(conftest.TK_RETRIES) == before + 1          # started on the second try
    del conftest.TK_RETRIES[before:]

    def broken(_self, *a, **k):
        raise tk.TclError("couldn't read file \"tk.tcl\": No error")
    with pytest.raises(pytest.fail.Exception, match="although there is a display"):
        conftest.start_tk(broken, None, (), {}, pause=0, display=lambda: True)
    del conftest.TK_RETRIES[before:]

    def no_screen(_self, *a, **k):
        raise tk.TclError("no display name and no $DISPLAY environment variable")
    with pytest.raises(tk.TclError):
        conftest.start_tk(no_screen, None, (), {}, pause=0, display=lambda: False)
    with pytest.raises(pytest.fail.Exception):                                  # a display, but no window
        conftest.start_tk(no_screen, None, (), {}, pause=0, display=lambda: True)


def test_a_retry_in_a_worker_process_reaches_the_summary():
    """With the tests run in parallel (pytest -n), a TEST-49 retry made in a worker rides on its test's report, and
    the main process lists it at the end of the run."""
    import types
    import conftest
    conftest.TK_RETRIES.append(("tests/test_x.py::test_y (call)", "Can't find a usable tk.tcl"))
    report = types.SimpleNamespace(user_properties=[])
    hook = conftest.pytest_runtest_makereport(None, None)
    next(hook)
    with pytest.raises(StopIteration):
        hook.send(types.SimpleNamespace(get_result=lambda: report))
    assert not conftest.TK_RETRIES                     # moved onto the report, so it is listed once
    before = len(conftest._RETRIES_SEEN)
    conftest.pytest_runtest_logreport(report)          # (in the main process)
    assert conftest._RETRIES_SEEN[before:] == [("tests/test_x.py::test_y (call)", "Can't find a usable tk.tcl")]
    del conftest._RETRIES_SEEN[before:]


def test_run_tests_runs_the_focus_tests_on_their_own_after_the_parallel_ones():
    """packaging/run_tests.py: the parallel run leaves out the tests that send key presses, which then run on their
    own (adding to the coverage data); -m or --serial give one run as asked; one exit code covers both runs."""
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location(
        "run_tests", os.path.join(os.path.dirname(__file__), "..", "packaging", "run_tests.py"))
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    py = [sys.executable, "-m", "pytest"]
    assert 1 <= rt.workers() <= rt.MOST_WORKERS
    no_qt, qt_n = ["-p", "no:pytest-qt"], str(min(rt.workers(), rt.QT_WORKERS))
    assert rt.pytest_commands([]) == [
        py + ["-q", "tests", "-n", str(rt.workers())] + no_qt + ["-m", "not focus and not alone and not qt"],
        py + ["-q", "tests", "-n", qt_n, "-m", "qt"],                  # the Qt window's tests: processes of their own
        py + ["-q", "tests"] + no_qt + ["-m", "(focus or alone) and not qt"]]
    cov = rt.pytest_commands(["-q", "tests", "--cov", "-n", "4"])
    quiet = ["--cov-report=", "--cov-fail-under=0"]         # reported and checked once, by the last run
    first = ["-q", "tests", "--cov", "-n", "4"] + quiet + no_qt
    assert cov[0] == py + first + ["-m", "not focus and not alone and not qt"]
    assert cov[1] == py + ["-q", "tests", "--cov", "--cov-append"] + quiet + ["-n", qt_n, "-m", "qt"]
    assert cov[2] == py + ["-q", "tests", "--cov", "--cov-append"] + no_qt + ["-m", "(focus or alone) and not qt"]
    assert rt.pytest_commands(["tests/test_x.py"], serial=True) == [py + ["tests/test_x.py"]]
    assert rt.pytest_commands(["-m", "slow"]) == [py + ["-m", "slow"]]
    assert rt.combined([0, 0]) == 0 and rt.combined([0, 5]) == 0 and rt.combined([5, 0]) == 0
    assert rt.combined([5, 5]) == 5 and rt.combined([1]) == 1 and rt.combined([0, 2]) == 2


def test_tests_copy_to_their_own_clipboard_not_the_real_one():
    """Windows has one clipboard for the whole session (the private test desktop too): a test's copy must not
    replace what the owner copied, and a read must not fail because another process holds the clipboard."""
    tk = pytest.importorskip("tkinter")
    tk.Misc.clipboard_clear(None)
    with pytest.raises(tk.TclError):
        tk.Misc.clipboard_get(None)
    tk.Misc.clipboard_append(None, "=cmd|x")
    assert tk.Misc.clipboard_get(None) == "=cmd|x"
    assert "conftest" in tk.Misc.clipboard_append.__code__.co_filename


def test_a_stuck_test_reports_the_native_stack_and_the_windows_not_responding():
    """A test stuck inside Tk's update() shows nothing above it in Python's stack, so the stuck-test guard also
    prints the main thread's native stack, the windows Windows marks as not responding and the clipboard's owner."""
    import sys
    import threading
    import time
    import stuck_report
    if sys.platform != "win32":
        pytest.skip("Windows only")
    ready, stop = threading.Event(), threading.Event()

    def sleeper():
        ready.set()
        stop.wait(10)                          # blocked in a Windows wait, as a stuck window call would be
    t = threading.Thread(target=sleeper)
    t.start()
    try:
        ready.wait(5)
        time.sleep(0.1)
        lines = stuck_report.native_stack(t.native_id)
    finally:
        stop.set()
        t.join()
    assert lines[0].startswith("  Native stack") and len(lines) > 3, lines
    assert sum("!" in line for line in lines[1:]) >= 3, lines      # frames named module!function+offset
    assert stuck_report.hung_windows()[0] == "  Windows not responding:"
    assert stuck_report.clipboard_owner()[0].startswith("  Clipboard owner:")
    written: list = []
    done = threading.Event()
    cancel = stuck_report.start(stuck_report.LEAD + 0.2, lambda text: written.append(text) or done.set())
    assert done.wait(60)                       # reports after 0.2 s (reading the modules' exports takes a while)
    cancel()
    assert "what the main thread is waiting on" in written[0]
    timers = threading.active_count()
    cancel = stuck_report.start(stuck_report.LEAD + 30, written.append)    # (long: a busy PC can pause this test)
    assert threading.active_count() == timers + 1
    cancel()                                   # a test that ends in time: nothing more is written
    for _ in range(100):
        if threading.active_count() == timers:
            break
        time.sleep(0.05)
    assert threading.active_count() == timers and len(written) == 1, written


def test_the_stuck_report_names_this_processs_own_windows_that_do_not_answer():
    """The windows not responding include the stuck test's own (its thread is the one stuck): naming one must not
    send it a message (GetWindowText does, and nothing answers), or the report itself never comes."""
    import sys
    import threading
    import stuck_report
    if sys.platform != "win32":
        pytest.skip("Windows only")
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.title("stuck report check")
        root.update()
        found: list = []
        reader = threading.Timer(5.5, lambda: found.extend(stuck_report.hung_windows()))   # Windows: 5 s
        reader.start()
        reader.join(30)                        # this thread waits without reading its window's messages
        assert not reader.is_alive(), "the report waited on a window that cannot answer"
        assert any("stuck report check" in line for line in found), found
    finally:
        root.destroy()
