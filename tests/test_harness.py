"""The test set-up itself (tests/conftest.py): no test reaches the network, sees another test's data folder, home,
Downloads or temporary files, or inherits a window setting from a test before it."""
import os
import tempfile
import urllib.error
import urllib.request

import pytest


def test_the_network_is_blocked():
    from rstools import updater
    with pytest.raises(urllib.error.URLError, match="blocked"):
        urllib.request.urlopen("https://api.github.com/", timeout=1)
    with pytest.raises(updater.UpdateError):
        updater.latest_release()                                     # what the window's start-up check calls


def test_raw_sockets_reach_only_this_pc():
    """Live's STOMP client connects with a raw socket: off this PC it is refused; this PC's own ports still work."""
    import socket
    from rstools.livefeed import stomp
    with pytest.raises(OSError, match="blocked"):
        socket.create_connection(("192.0.2.1", stomp.PORT), timeout=1)      # (TEST-NET-1: never routed)
    server = socket.socket()
    try:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        socket.create_connection(server.getsockname(), timeout=5).close()
    finally:
        server.close()


def test_each_test_has_its_own_folders(tmp_path_factory):
    """This test's folders, then a second test's as conftest gives them (made here, in the same process: the
    parallel run would otherwise put the two in different workers, with nothing to compare)."""
    import conftest
    from rstools import branding, fsutil

    def folders():
        return [branding.settings_dir(), os.path.expanduser("~"), fsutil.downloads_dir(), tempfile.mkdtemp()]
    base = str(tmp_path_factory.getbasetemp())
    first = folders()
    assert all(os.path.abspath(f).startswith(base) for f in first), first
    assert not os.listdir(fsutil.downloads_dir())
    other = pytest.MonkeyPatch()
    setup = conftest._private_folders.__wrapped__(tmp_path_factory, other)
    try:
        next(setup)
        second = folders()
        assert all(os.path.abspath(f).startswith(base) for f in second), second
        assert not set(first) & set(second), (first, second)        # nothing shared with the other test
    finally:
        setup.close()
        other.undo()
    assert folders()[:3] == first[:3]                                # this test's own are back


def test_run_tests_runs_the_whole_suite_in_parallel_once():
    """packaging/run_tests.py: one run of every test, in parallel (one process per logical core, at most
    MOST_WORKERS), unless -n is given or --serial; coverage is reported by that one run."""
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location(
        "run_tests", os.path.join(os.path.dirname(__file__), "..", "packaging", "run_tests.py"))
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    py = [sys.executable, "-m", "pytest"]
    assert 1 <= rt.workers() <= rt.MOST_WORKERS
    assert rt.pytest_command([]) == py + ["-q", "tests", "-n", str(rt.workers())]
    assert rt.pytest_command(["-q", "tests", "--cov", "-n", "4"]) == py + ["-q", "tests", "--cov", "-n", "4"]
    assert rt.pytest_command(["tests/test_x.py"], serial=True) == py + ["tests/test_x.py"]


def test_the_test_shards_run_every_test_file_once():
    """The workflow's test job runs two shards side by side (run_tests.py --shard K/2): each test file in exactly one,
    split by the times in test_times.json; a file missing from it still runs (counted as the median)."""
    import importlib.util
    import re
    spec = importlib.util.spec_from_file_location(
        "run_tests", os.path.join(os.path.dirname(__file__), "..", "packaging", "run_tests.py"))
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    every = rt.test_files()
    assert "tests/test_harness.py" in every
    one, two = rt.shard(1, 2), rt.shard(2, 2)
    assert sorted(one + two) == every and not set(one) & set(two)
    files = ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py", "tests/test_new.py"]
    times = {"tests/test_a.py": 10.0, "tests/test_b.py": 6.0, "tests/test_c.py": 5.0}
    assert rt.shard(1, 2, files, times) == ["tests/test_a.py", "tests/test_c.py"]      # (10 + 5)
    assert rt.shard(2, 2, files, times) == ["tests/test_b.py", "tests/test_new.py"]    # (6 + the median, 6)
    assert rt._with_shard(["--shard", "2/2", "-q", "tests", "--cov"]) == ["-q", *two, "--cov"]
    with pytest.raises(SystemExit):
        rt._with_shard(["--shard", "3/2"])
    with open(os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "build-windows.yml"),
              encoding="utf-8") as fh:
        flow = fh.read()
    assert "shard: [1, 2]" in flow and "--shard ${{ matrix.shard }}/2" in flow
    assert re.search(r"coverage combine coverage-1\.data coverage-2\.data", flow)


def test_a_stuck_test_reports_the_native_stack_and_the_windows_not_responding():
    """A test stuck inside the window's own event handling shows nothing above it in Python's stack, so the stuck-test
    guard also prints the main thread's native stack, the windows Windows marks as not responding and the
    clipboard's owner."""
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
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    root = QtWidgets.QWidget()
    try:
        root.setWindowTitle("stuck report check")
        root.show()
        app.processEvents()
        found: list = []
        reader = threading.Timer(5.5, lambda: found.extend(stuck_report.hung_windows()))   # Windows: 5 s
        reader.start()
        reader.join(30)                        # this thread waits without reading its window's messages
        assert not reader.is_alive(), "the report waited on a window that cannot answer"
        assert any("stuck report check" in line for line in found), found
    finally:
        root.close()
        root.deleteLater()
        app.processEvents()


def test_a_repeated_run_says_which_rounds_failed_and_their_seeds():
    """run_tests.py --repeat N (stage 1 of the plan to 5.0): a new or changed test run N times, each round in its own
    random order, its failing rounds' seeds given so each can be run again; --busy keeps half the cores spinning."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "run_tests", os.path.join(os.path.dirname(__file__), "..", "packaging", "run_tests.py"))
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    ran, said = [], []

    def run(cmd):
        ran.append(cmd[-1])
        return 1 if len(ran) == 2 else 0
    assert rt.repeated(["pytest", "tests/test_x.py"], 3, run, 500, said.append) == 1
    assert ran == ["--randomly-seed=501", "--randomly-seed=502", "--randomly-seed=503"]
    assert said[-1] == "1 of 3 rounds failed: run one again with --randomly-seed=502."
    assert rt.repeated(["pytest"], 2, lambda _c: 0, 0, said.append) == 0 and said[-1] == "All 2 rounds passed."
    args = ["--repeat", "20", "tests/test_x.py"]
    assert rt._take(args, "--repeat") == "20" and args == ["tests/test_x.py"]
    with pytest.raises(SystemExit, match="not the suite"):
        rt.main(["--repeat", "2"])
    load = rt.busy_load(1)
    try:
        assert len(load) == 1 and load[0].poll() is None
    finally:
        rt.end_load(load)
    assert load[0].poll() is not None
