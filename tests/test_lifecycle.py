"""Stopping, closing and clean-up (synthetic data only): a run stopped at any step leaves either nothing or its
complete outputs, never a temporary file; helper processes end at once on Stop, on an error and when the window
closes; closing the window cancels its timers; old temporary files of this app are tidied at start-up."""
import os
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
            call.all(_sleep, [(0.0,)] * 8 + [(60,)])
    assert time.monotonic() - started[0] < 10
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


# --------------------------------------------------------------------------- #
# MED-09: closing waits briefly for a save being stopped; old temporary files are tidied at start-up
# --------------------------------------------------------------------------- #
def test_pump_wait_joins_its_threads(tk_root):
    from rstools.widgets import QueuePump
    pump = QueuePump(tk_root)
    done = threading.Event()
    pump.start(lambda: (time.sleep(0.3), done.set()))
    assert pump.wait(3.0) and done.is_set()
    pump.start(time.sleep, 5)
    started = time.monotonic()
    assert pump.wait(0.2) is False and time.monotonic() - started < 2      # bounded
    pump.stop()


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


def test_start_up_tidies_downloads_and_the_output_folders(app, tmp_path, monkeypatch):
    from rstools import updater
    from rstools.fsutil import downloads_dir
    out = tmp_path / "out"
    out.mkdir()
    app.out_dir.set(str(out))
    assert downloads_dir() in app._output_folders() and str(out) in app._output_folders()
    stale = out / "~tpt00112233aabb.tmp"
    stale.write_bytes(b"half a workbook")
    os.utime(stale, (time.time() - 2 * 86400,) * 2)
    seen: list = []
    monkeypatch.setattr(updater, "after_start", seen.append)
    app._tidy_at_start("stamp.txt", app._output_folders())
    assert not stale.exists() and seen == ["stamp.txt"]


# --------------------------------------------------------------------------- #
# MED-28 (product side), MED-09: closing the window
# --------------------------------------------------------------------------- #
def test_closing_the_window_cancels_its_timers_and_waits_for_workers(monkeypatch):
    tk = pytest.importorskip("tkinter")
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    app.update()
    assert app.tk.splitlist(app.tk.call("after", "info"))     # the start-up check and tidy-up are waiting
    waited: list = []
    real_wait = app.pump.wait
    monkeypatch.setattr(app.pump, "wait", lambda t: waited.append(t) or real_wait(t))
    interp = app.tk
    app._on_close(ask=False)
    assert waited and waited[0] <= 5
    assert not interp.splitlist(interp.call("after", "info"))  # nothing left to run against destroyed widgets


# --------------------------------------------------------------------------- #
# TEST-31: the Live View's pop-out window closed, or the app closed, while a comparison is loading (LOW-49)
# --------------------------------------------------------------------------- #
def _slow_live(app, monkeypatch, release):
    from rstools.live import adapters
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    tab = app.live_tab
    files = {"a": ["a.xlsx"], "b": ["b.xlsx"]}
    monkeypatch.setattr(tab, "_files", lambda: files)
    monkeypatch.setattr(tab, "_files_now", lambda: files)
    monkeypatch.setattr(tab, "_learn_days", lambda files: None)

    def compute(mode, files, days, log=None, **kw):
        assert release.wait(20)
        return LiveResult("t", ["Field", "Original", "Updated"],
                          [LiveItem("k1", "G", "1A01", "changed", "Time changed",
                                    [LiveRow(["Time", "0500", "0510"], "changed")])])
    monkeypatch.setattr(adapters, "compute", compute)
    errors: list = []
    monkeypatch.setattr(app, "report_callback_exception", lambda *a: errors.append(a))
    return tab, errors


def test_closing_the_live_popout_mid_load(app, monkeypatch):
    from waiting import wait_until
    release = threading.Event()
    tab, errors = _slow_live(app, monkeypatch, release)
    app.notebook.select(app.live_page)
    app.update()
    assert app.live_window.pop_out()
    app.update()
    tab.run()
    assert tab.running
    app.live_window.bring_back()                         # the pop-out window's close button, mid-load
    app.update()
    release.set()
    assert wait_until(app, lambda: not tab.running)
    assert len(tab.listv.get_children()) == 1 and not errors   # shown in the tab, no Tcl errors


def test_closing_the_app_mid_live_load_drops_the_result(monkeypatch, capfd):
    tk = pytest.importorskip("tkinter")
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    release = threading.Event()
    tab, errors = _slow_live(app, monkeypatch, release)
    app.update()
    tab.run()
    assert tab.running
    threading.Timer(0.3, release.set).start()           # the reader finishes while the window is closing
    app._on_close(ask=False)
    assert not app.pump._threads                          # waited for it (bounded)
    assert not errors and "TclError" not in capfd.readouterr().err


# --------------------------------------------------------------------------- #
# TEST-29: a second Run, or a drop, while a run is going on (LOW-05)
# --------------------------------------------------------------------------- #
def _compare_in_window(app, folder, monkeypatch):
    import test_compare as tc
    o, u = folder / "o.xlsx", folder / "u.xlsx"
    tc.make(str(o), tc.BTN_ORIG, tc.VIC_ORIG)
    rows, vic = tc._upd_rows()
    tc.make(str(u), rows, vic)
    out = folder / "out"
    out.mkdir()
    app._set_mode("compare")
    app.orig.set(str(o))
    app.upd.set(str(u))
    app.out_dir.set(str(out))
    app.out_name.set("x")
    titles: list = []
    monkeypatch.setattr(app, "notify_done", lambda title, message, ok=True: titles.append(title))
    from cwn_compare import gui
    for box in ("showinfo", "showwarning"):                # 'Comparison complete' (a box waits for OK)
        monkeypatch.setattr(gui.messagebox, box, lambda *a, **k: None)
    return out, titles


def test_run_twice_while_running_is_ignored(app, tmp_path, monkeypatch):
    from waiting import wait_until
    out, titles = _compare_in_window(app, tmp_path, monkeypatch)
    app._run()
    assert app.running
    app._run()                                           # Run pressed again (or Ctrl+Enter)
    assert wait_until(app, lambda: not app.running, timeout=60)
    assert sorted(os.listdir(out)) == ["x - Change Report.xlsx", "x.xlsx"]
    assert titles == ["CWN comparison finished"]


def test_drop_while_running_keeps_task(app, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from waiting import wait_until
    out, titles = _compare_in_window(app, tmp_path, monkeypatch)
    xml = tmp_path / "plan.xml"
    xml.write_text("<x/>", encoding="utf-8")
    files = (app.orig.get(), app.upd.get())
    app._run()
    assert app.running
    app._on_drop(SimpleNamespace(data=str(xml), action="copy"), None)    # would choose the station book
    assert app.mode.get() == "compare" and (app.orig.get(), app.upd.get()) == files and not app.util.get()
    app._set_mode("station")                             # another section clicked while it runs
    assert wait_until(app, lambda: not app.running, timeout=60)
    assert titles == ["CWN comparison finished"]         # named as it ran, not 'Station working book'
    assert sorted(os.listdir(out)) == ["x - Change Report.xlsx", "x.xlsx"]
