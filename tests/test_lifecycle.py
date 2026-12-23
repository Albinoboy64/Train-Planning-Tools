"""Stopping, closing and clean-up (synthetic data only): a run stopped at any step leaves either nothing or its
complete outputs, never a temporary file; helper processes end at once on Stop, on an error and when the window
closes; closing the window cancels its timers; old temporary files of this app are tidied at start-up."""
import os
import sys
import threading
import time

import pytest

from rstools import isolate, pools
from rstools.cancel import Cancelled


# --------------------------------------------------------------------------- #
# helpers run in a helper process (module level, so a spawned process can import them)
# --------------------------------------------------------------------------- #
def _crash():
    os._exit(3)


def _sleep(seconds):
    time.sleep(seconds)
    return seconds


def _bad_value():
    raise ValueError("not a Section 4 book")


def _priority() -> int:
    """The helper's own priority class (Windows) or niceness."""
    import sys
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.GetPriorityClass.argtypes = (ctypes.c_void_p,)
        return k32.GetPriorityClass(k32.GetCurrentProcess())
    return os.nice(0)


def _helpers_alive() -> list:
    import multiprocessing
    return [p for p in multiprocessing.active_children() if p.is_alive()]


# --------------------------------------------------------------------------- #
# TEST-27: rstools.isolate and rstools.pools (MED-08)
# --------------------------------------------------------------------------- #
def test_isolate_run_reports_crash_and_hang(monkeypatch):
    with pytest.raises(isolate.ReaderCrashed, match="stop unexpectedly"):
        isolate.run(_crash, name="book.pdf")
    with pytest.raises(ValueError, match="Section 4"):
        isolate.run(_bad_value)                          # the reader's own error, as it is
    monkeypatch.setattr(isolate, "TIMEOUT", 0.5)
    with pytest.raises(isolate.ReaderCrashed, match="too long"):
        isolate.run(_sleep, 30)
    # a new helper still works after one was stopped (time to start it: spawning one on Windows takes ~0.5 s)
    monkeypatch.setattr(isolate, "TIMEOUT", 30)
    assert isolate.run(_sleep, 0) == 0
    assert not _helpers_alive()


def test_pools_stop_all_kills_helpers():
    """Closing the window (pools.stop_all) ends a PDF read in a helper at once, not when it finishes."""
    got: list = []

    def read():
        try:
            got.append(isolate.run(_sleep, 60))
        except isolate.ReaderCrashed as exc:
            got.append(exc)
    t = threading.Thread(target=read, daemon=True)
    t.start()
    end = time.monotonic() + 30
    while not pools._LIVE and time.monotonic() < end:     # the helper's pool is listed while it runs
        time.sleep(0.02)
    assert pools._LIVE
    started = time.monotonic()
    pools.stop_all()
    t.join(15)
    assert not t.is_alive() and time.monotonic() - started < 10
    assert isinstance(got[0], isolate.ReaderCrashed)
    assert not pools._LIVE
    end = time.monotonic() + 5
    while _helpers_alive() and time.monotonic() < end:
        time.sleep(0.05)
    assert not _helpers_alive()


def test_stop_now_waits_for_a_helper_being_started():
    """A close while submit() is starting the helper (it holds the pool's lock) still ends that helper: on Windows
    a spawned helper takes a while to start, and one missed ran on until the read's timeout."""
    from concurrent.futures import ProcessPoolExecutor

    class Helper:
        ended = False

        def terminate(self):
            self.ended = True
    pool = ProcessPoolExecutor(max_workers=1)
    helper = Helper()
    pool._shutdown_lock.acquire()                     # submit() is part-way through starting a helper
    stopper = threading.Thread(target=pools.stop_now, args=(pool,), daemon=True)
    stopper.start()
    time.sleep(0.2)
    pool._processes[1] = helper                       # ... and the helper is now started
    pool._shutdown_lock.release()
    stopper.join(10)
    assert not stopper.is_alive() and helper.ended


def test_helpers_share_out_calls_keep_their_order_and_run_below_normal_priority():
    import sys
    finished = []
    with isolate.helper("book.pdf", workers=3) as call:
        got = call.all(_sleep, [(0.3,), (0.0,), (0.1,)], lambda i, r: finished.append(i))
        assert got == [0.3, 0.0, 0.1] and sorted(finished) == [0, 1, 2]
        assert call(_priority) == (0x4000 if sys.platform == "win32" else 5)
        with pytest.raises(ValueError, match="Section 4"):
            call.all(_bad_value, [()])
    assert not _helpers_alive()


def test_a_hung_part_of_a_book_is_stopped_after_one_timeout_not_one_per_part(monkeypatch):
    """Audit 2: call.all gave a book read in parts TIMEOUT x parts before a hung part was reported (a 50-part
    book: 12.5 hours). Now it is stopped once no part has finished for TIMEOUT, and the error leaving the block
    (as in pdfmap._read_book) ends the hung helper at once rather than waiting for it."""
    started = [0.0]
    with pytest.raises(isolate.ReaderCrashed, match="too long"):
        with isolate.helper("book.pdf", workers=2) as call:
            call(_sleep, 0)                              # both helpers started before the clock matters
            monkeypatch.setattr(isolate, "TIMEOUT", 2)
            started[0] = time.monotonic()
            call.all(_sleep, [(0.0,)] * 150 + [(600,)])
    # one TIMEOUT, not one per part (150 parts: 5 minutes); the limit is 50 times this run's few seconds
    assert time.monotonic() - started[0] < 120
    deadline = time.monotonic() + 10                     # (a killed process takes a moment to be reaped)
    while _helpers_alive() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _helpers_alive()


def test_books_read_at_once_share_the_helpers_never_more_than_allowed(monkeypatch):
    import threading as th
    from rstools.trackmap import pdfmap
    monkeypatch.setattr(pdfmap, "_READERS", th.BoundedSemaphore(3))
    first = pdfmap._readers(4)
    assert first == 4 and pdfmap._readers(4) == 1           # (one always, so a second book still reads)
    pdfmap._readers_done(first)
    assert pdfmap._readers(2) == 2


def test_isolate_run_stopped_before_submit_is_reader_crashed(monkeypatch):
    """A close that lands before the read is submitted ends the read with ReaderCrashed, never a RuntimeError."""
    from contextlib import contextmanager
    real = pools.tracked

    @contextmanager
    def closing_at_once(pool):
        with real(pool):
            pools.stop_now(pool)
            yield pool
    monkeypatch.setattr(pools, "tracked", closing_at_once)
    with pytest.raises(isolate.ReaderCrashed, match="stopped"):
        isolate.run(_sleep, 60, name="map.pdf")
    assert not _helpers_alive()


# --------------------------------------------------------------------------- #
# TEST-28: an error in the updated CWN does not wait for the original's read (MED-08)
# --------------------------------------------------------------------------- #
def test_updated_cwn_error_returns_without_waiting_for_original(tmp_path, monkeypatch):
    from concurrent.futures import ProcessPoolExecutor

    import test_compare as tc
    from cwn_compare import engine
    from cwn_compare.options import Options

    class SlowRead(ProcessPoolExecutor):                  # the original takes a minute to read
        def submit(self, fn, *args, **kwargs):
            return super().submit(_sleep, 60)
    monkeypatch.setattr(engine, "ProcessPoolExecutor", SlowRead)
    monkeypatch.setattr(engine, "READ_APART", 1)          # (a small original is read here since audit 4)
    orig, upd = tmp_path / "o.xlsx", tmp_path / "u.xlsx"
    tc.make(str(orig), tc.BTN_ORIG, tc.VIC_ORIG)
    upd.write_bytes(b"PK\x03\x04 not really a workbook")
    started = time.monotonic()
    with pytest.raises(Exception) as caught:
        engine.run(Options(original=str(orig), updated=str(upd), output_dir=str(tmp_path), output_name="x"))
    assert not isinstance(caught.value, Cancelled)
    assert time.monotonic() - started < 15                # not the minute the original's read takes
    end = time.monotonic() + 5
    while _helpers_alive() and time.monotonic() < end:
        time.sleep(0.05)
    assert not _helpers_alive()
    assert not pools._LIVE


# --------------------------------------------------------------------------- #
# TEST-26: a stop at any step leaves nothing, or the complete outputs (MED-09)
# --------------------------------------------------------------------------- #
def _cwn_job(folder):
    import test_compare as tc
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    o, u = os.path.join(folder, "o.xlsx"), os.path.join(folder, "u.xlsx")
    tc.make(o, tc.BTN_ORIG, tc.VIC_ORIG)
    rows, vic = tc._upd_rows()
    tc.make(u, rows, vic)
    return lambda progress, log: run(Options(original=o, updated=u, output_dir=folder, output_name="x"),
                                     progress=progress, log=log)


def _timetable_job(folder):
    import test_timetable as tt
    from rstools.timetable.engine import run
    g, n = tt._books(folder)
    return lambda progress, log: run("timetables", [g], [n], folder, progress=progress, log=log)


def _berthing_job(folder):
    import test_berthing as tb
    from rstools.berthing import engine
    trains, diagrams = tb.base_plan()
    with open(os.path.join(folder, "plan.xml"), "w", encoding="utf-8") as fh:
        fh.write(tb.xml(trains, diagrams))
    tb.make_chart(os.path.join(folder, "chart.xlsx"))
    return lambda progress, log: engine.generate([os.path.join(folder, "plan.xml")], os.path.join(folder, "chart.xlsx"),
                                                 folder, "", "Proof 2", log=log, progress=progress)


def _statspack_job(folder):
    import test_statspack as ts
    from rstools.statspack.engine import compare_plans
    old, new = ts.setup_plan(folder, "a"), ts.setup_plan(folder, "b", extra_miles=5.0)
    return lambda progress, log: compare_plans(old, new, ts.opts(folder, [0], output_name="cmp"), "test", progress)


@pytest.mark.parametrize("make_job", [_cwn_job, _timetable_job, _berthing_job, _statspack_job],
                         ids=["cwn", "timetable", "berthing", "statspack"])
def test_cancel_mid_run_leaves_no_output_or_temp(make_job, tmp_path, monkeypatch):
    import multiprocessing
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: object())   # read here: no helper per run
    full = tmp_path / "full"
    full.mkdir()
    calls: list = []
    job = make_job(str(full))
    inputs = set(os.listdir(full))
    job(lambda f, m: calls.append(m), lambda m: None)
    outputs = set(os.listdir(full)) - inputs
    assert outputs
    assert len(calls) >= 2
    for stop_at in range(1, len(calls) + 1):
        folder = tmp_path / f"stop{stop_at}"
        folder.mkdir()
        job = make_job(str(folder))
        before = set(os.listdir(folder))
        seen = [0]

        def progress(f, m, seen=seen, stop_at=stop_at):
            seen[0] += 1
            if seen[0] >= stop_at:                       # stopped: every later message raises too
                raise Cancelled()

        def log(m, seen=seen, stop_at=stop_at):
            if seen[0] >= stop_at:
                raise Cancelled()
        try:
            job(progress, log)
            stopped = False
        except Cancelled:
            stopped = True
        after = set(os.listdir(folder))
        assert not [n for n in after if n.startswith("~tpt")], (stop_at, after)
        if stopped:
            assert after == before, (stop_at, calls[stop_at - 1], after - before)
        else:                                            # too late to stop: the complete outputs
            assert len(after - before) == len(outputs), (stop_at, after - before)


def test_stale_temp_files_are_removed_and_nothing_else(tmp_path):
    from rstools.fsutil import remove_stale_temps, temp_path
    old = temp_path(str(tmp_path / "x.xlsx"))
    new = temp_path(str(tmp_path / "y.xlsx"))
    keep = ["~tptnotes.tmp", "~tpt0123456789ab.tmp.xlsx", "report.tmp", "~tptdl123.part", "CWN.xlsx"]
    for path in [old, new] + [str(tmp_path / k) for k in keep]:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("user data")
    (tmp_path / "~tptabcdefabcdef.tmp").mkdir()                    # a folder of that name is not touched
    day_ago = time.time() - 2 * 86400
    for name in keep + [os.path.basename(old), "~tptabcdefabcdef.tmp"]:
        os.utime(tmp_path / name, (day_ago, day_ago))
    remove_stale_temps(str(tmp_path), "", str(tmp_path / "missing"))
    left = set(os.listdir(tmp_path))
    assert os.path.basename(old) not in left
    assert left == set(keep) | {os.path.basename(new), "~tptabcdefabcdef.tmp"}
    for k in keep:
        assert (tmp_path / k).read_text(encoding="utf-8") == "user data"


def test_audit5_a_helper_ends_when_the_app_is_killed():
    """LIV-7: helper processes outlived an app that was killed, and the updater said another copy was open."""
    import subprocess
    code = ("import sys, multiprocessing as mp\n"
            "from rstools import isolate\n"
            "import _helper_stands as H\n"
            "if __name__ == '__main__':\n"
            "    with isolate.helper('x') as call:\n"
            "        print(call(H.pid), flush=True)\n"
            "        call(H.stand)\n")
    here = os.path.dirname(os.path.abspath(__file__))
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "_helper_stands.py"), "w") as fh:
            fh.write("import os, time\ndef pid():\n    return os.getpid()\ndef stand():\n    time.sleep(120)\n")
        app = os.path.join(d, "app.py")
        with open(app, "w") as fh:
            fh.write(code)
        env = {**os.environ, "PYTHONPATH": os.pathsep.join((os.path.dirname(here), d))}
        proc = subprocess.Popen([sys.executable, app], stdout=subprocess.PIPE, text=True, env=env)
        helper = int(proc.stdout.readline())
        proc.kill()
        proc.wait()
        proc.stdout.close()
        end = time.monotonic() + 30
        while _running(helper) and time.monotonic() < end:
            time.sleep(0.05)
        assert not _running(helper)


def _running(pid: int) -> bool:
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.OpenProcess(0x100000, False, pid)               # SYNCHRONIZE
    if not handle:
        return False
    try:
        return k32.WaitForSingleObject(handle, 0) == 0x102       # WAIT_TIMEOUT: still running
    finally:
        k32.CloseHandle(handle)
