"""Tests for the shared helpers: parallel ZIP writer, updater logic, and default names."""
from pathlib import Path
import os
import sys
import urllib.request
import tempfile
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import naming, updater  # noqa: E402
from rstools.zipw import write_zip  # noqa: E402


def test_zip_round_trip():
    parts = [(f"xl/worksheets/sheet{i}.xml", (f"<row r='{i}'/>" * 20000).encode()) for i in range(1, 6)]
    parts.append(("[Content_Types].xml", b"<Types/>"))
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "t.xlsx")
        write_zip(path, parts)
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            assert [(name, archive.read(name)) for name in archive.namelist()] == parts
        assert os.listdir(directory) == ["t.xlsx"]                    # no temporary file left beside it


def test_versions_and_token():
    assert updater.is_newer("v2.1.5", "2.1.4")
    assert not updater.is_newer("v2.1.4", "2.1.4")
    assert updater.is_newer("v2.1.0", "2.01")
    assert not updater.is_newer("2.00", "2.1.4")
    assert updater.unprotect(updater.protect("secret-token")) == "secret-token"
    assert updater.unprotect("garbage") == "" and updater.protect("") == ""


def test_names():
    assert naming.short_label("C:/x/DEC26 CWN Proof 2 (1).xlsx") == "DEC26 Proof 2"
    assert naming.vs("Brighton v3", "Brighton v4") == "Brighton v3 vs v4"
    assert naming.vs("DEC26 Proof 1", "DEC26 Proof 2") == "DEC26 Proof 1 vs Proof 2"
    assert naming.timetable_of(["14/12/2026", "13/12/2026", "19/05/2027"]) == "DEC26"
    assert naming.compare_name("19-11-2026 P1 vs P2.xlsx", "P3.xlsx").endswith(" P2 vs P3")
    assert len(naming.clip("x" * 500)) == naming.MAX_NAME
    # K7/K8: names are cut at a word break, with no dangling 'vs' and no list cut part-way
    assert naming.short_label("C:/x/SNGX Weekday Carriage Workings Proof Twelve Final.xlsx") == (
        "SNGX Weekday Carriage Workings")
    assert naming.cut_words("08-12-2026 SNGX SX Dec 26 Proof 3 vs Proof 5", 35) == "08-12-2026 SNGX SX Dec 26 Proof 3"
    assert naming.cut_words("Station Working Book - Brighton platforms 1, 2, 3, 5", 49) == (
        "Station Working Book - Brighton")
    from rstools.stationbook import _plat_label
    assert _plat_label({"1", "2", "3", "5", "7A"}) == "platforms 1-3, 5, 7A"


def test_batch_pairing_and_run(tmp_path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_compare as t
    from cwn_compare.batch import pair_files, run_batch
    from cwn_compare.options import Options
    d = str(tmp_path)
    a, b = os.path.join(d, "orig"), os.path.join(d, "upd")
    os.makedirs(a)
    os.makedirs(b)
    for n in ("BTN CWN Proof 1", "VIC 14-12-2026", "Gatwick"):
        t.make(os.path.join(a, n + ".xlsx"), t.BTN_ORIG, t.VIC_ORIG)
    btn, vic = t._upd_rows()
    for n in ("BTN CWN Proof 2", "VIC 21-12-2026", "Eastbourne", "~$BTN CWN Proof 2"):
        t.make(os.path.join(b, n + ".xlsx"), btn, vic)
    pairs, left, right = pair_files(a, b)
    assert [(os.path.basename(x), os.path.basename(y)) for x, y in pairs] == [
        ("BTN CWN Proof 1.xlsx", "BTN CWN Proof 2.xlsx"), ("VIC 14-12-2026.xlsx", "VIC 21-12-2026.xlsx")]
    assert [os.path.basename(x) for x in left] == ["Gatwick.xlsx"]
    assert [os.path.basename(x) for x in right] == ["Eastbourne.xlsx"]       # Excel's ~$ lock file ignored
    seen = []
    results = run_batch(pairs, Options(output_dir=d), lambda *a: seen.append(a))
    assert len(results) == 2 and all(r.get("changes") for r in results) and len(seen) == 2


def _batch_pairs(tmp_path, n):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_compare as t
    a, b = tmp_path / "orig", tmp_path / "upd"
    a.mkdir()
    b.mkdir()
    btn, vic = t._upd_rows()
    pairs = []
    for i in range(n):
        t.make(str(a / f"P{i}.xlsx"), t.BTN_ORIG, t.VIC_ORIG)
        t.make(str(b / f"P{i}.xlsx"), btn, vic)
        pairs.append((str(a / f"P{i}.xlsx"), str(b / f"P{i}.xlsx")))
    return pairs


@pytest.mark.parametrize("helpers", [1, 2])
def test_batch_reports_progress_and_stops_inside_a_pair(tmp_path, monkeypatch, helpers):
    """IMP-23: a batch says how far it has got while a pair is being compared (not only as each pair ends), and
    Stop takes effect inside a pair: nothing more is saved and no more pairs are compared."""
    from cwn_compare import batch
    from cwn_compare.options import Options
    from rstools.cancel import Cancelled
    pairs = _batch_pairs(tmp_path, 3)
    monkeypatch.setattr(batch, "workers_for", lambda _p: helpers)
    out = tmp_path / "out"
    out.mkdir()
    events = []
    batch.run_batch(pairs, Options(output_dir=str(out)), lambda n, *a: events.append(("done", n)),
                    lambda f, m: events.append(("prog", f)))
    fracs = [f for kind, f in events if kind == "prog"]
    assert [n for kind, n in events if kind == "done"] == [1, 2, 3]
    assert fracs and fracs == sorted(fracs) and all(0 <= f <= 1 for f in fracs)
    if helpers == 1:                                        # each pair's own steps, before it ends
        first_done = events.index(("done", 1))
        assert len([e for e in events[:first_done] if e[0] == "prog"]) >= 3
    stopped = tmp_path / "stopped"
    stopped.mkdir()
    seen = []

    def stop_at_once(frac, _msg):
        raise Cancelled()
    if helpers == 1:                                        # stopped at the first pair's first step
        with pytest.raises(Cancelled):
            batch.run_batch(pairs, Options(output_dir=str(stopped)), lambda *a: seen.append(a), stop_at_once)
        assert seen == [] and not [f for f in os.listdir(stopped) if f.endswith(".xlsx")]
        return
    # in helpers, Stop comes with the batch's first progress tick. Pairs a helper finished before that tick (a busy
    # PC can wake the batch late; all of them, if it is late enough) are kept and reported, as a stop keeps the pairs
    # done; a pair still being compared is ended and leaves nothing
    try:
        batch.run_batch(pairs, Options(output_dir=str(stopped)), lambda *a: seen.append(a), stop_at_once)
        assert len(seen) == len(pairs)                      # nothing was left to stop
    except Cancelled:
        assert len(seen) < len(pairs)
    kept = {os.path.basename(p) for *_x, res, err in seen for p in (res or {}).values()
            if isinstance(p, str) and p.endswith(".xlsx")}
    assert all(not err and res for *_x, res, err in seen)
    assert {f for f in os.listdir(stopped) if f.endswith(".xlsx")} == kept


def test_stop_keeps_a_pair_finishing_as_it_comes_and_ends_the_rest(monkeypatch, tmp_path):
    """A pair whose helper is just finishing when Stop comes (its CWN saved, its result on the way back) is kept and
    reported like the pairs done before it; a pair still being compared is ended and leaves nothing, even a CWN it
    saved in that moment; if every pair finishes in that moment, the batch is simply done (threads stand in for the
    helper processes here)."""
    import queue
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace as NS
    from cwn_compare import batch
    from rstools.cancel import Cancelled
    release = threading.Event()
    stopped = threading.Event()

    def fake_one(job, _limits, i):
        out = tmp_path / f"{job.output_name}.xlsx"
        if i == 1:                               # finishing just after Stop (waits for it: no race with a slow PC)
            stopped.wait(5)
        out.write_text("cwn")
        if i == 2:
            release.wait(5)                      # saved, but still going when Stop comes
        return {"output": str(out)}
    monkeypatch.setattr(batch, "_one", fake_one)
    pairs = [(f"a{i}", f"b{i}") for i in range(3)]
    jobs = [NS(original=a, updated=b, output_dir=str(tmp_path), output_name=f"P{i}", report_format="xlsx")
            for i, (a, b) in enumerate(pairs)]
    seen = []

    def stop(_f, _m):
        stopped.set()
        raise Cancelled()
    try:
        with pytest.raises(Cancelled):
            batch._run_pool(ThreadPoolExecutor(3), jobs, pairs, lambda *a: seen.append(a), stop, queue.Queue())
        assert sorted(a[2] for a in seen) == ["a0", "a1"] and all(a[4] and not a[5] for a in seen)
        assert sorted(os.listdir(tmp_path)) == ["P0.xlsx", "P1.xlsx"]      # the ended pair left nothing
    finally:
        release.set()
    for f in os.listdir(tmp_path):
        os.remove(tmp_path / f)
    seen.clear()                                 # all finish in that moment: done, not stopped
    out = batch._run_pool(ThreadPoolExecutor(3), jobs, pairs, lambda *a: seen.append(a), stop, queue.Queue())
    assert len(out) == len(seen) == 3


def test_a_stopped_batch_says_what_was_kept(tmp_path, monkeypatch):
    """The Stock Tools batch job: Stop inside a pair gives 'batch_stopped' (never 'nothing was saved')."""
    from cwn_compare import batch, stock_jobs
    from cwn_compare.options import Options
    from rstools.cancel import StopQueue
    pairs = _batch_pairs(tmp_path, 2)
    monkeypatch.setattr(batch, "workers_for", lambda _p: 1)
    q = StopQueue()
    real = batch._one

    def first_then_stop(opts, *a, **k):                    # Stop pressed while the second pair is compared
        if opts.original == pairs[1][0]:
            q.stop()
        return real(opts, *a, **k)
    monkeypatch.setattr(batch, "_one", first_then_stop)
    stock_jobs.batch(pairs, Options(output_dir=str(tmp_path)), q)
    kinds = []
    while not q.empty():
        kinds.append(q.get_nowait())
    assert [k[0] for k in kinds if k[0] != "prog"] == ["batch_one", "batch_stopped"]
    assert kinds[-1] == ("batch_stopped", 1, 2)


def test_stop_during_the_change_report_still_writes_it(tmp_path, monkeypatch):
    """Once the CWN is saved a Stop is too late: the change report is written too, and no 'stopped' is said."""
    import threading
    from cwn_compare import engine
    from cwn_compare.options import Options
    from rstools.cancel import StopQueue
    (o, u), = _batch_pairs(tmp_path, 1)
    out = tmp_path / "out"
    out.mkdir()
    q = StopQueue()
    real = engine.write_report

    def stop_then_write(*a, **k):                    # Stop pressed as the report starts
        q.stop()
        return real(*a, **k)
    monkeypatch.setattr(engine, "write_report", stop_then_write)
    res: dict = {}

    def work():
        res["r"] = engine.run(Options(original=o, updated=u, output_dir=str(out)),
                              progress=lambda f, m: q.put(("prog", f, m)), log=lambda m: q.put(("log", m)))
    t = threading.Thread(target=work)
    t.start()
    t.join(60)
    kinds = []
    while not q.empty():
        kinds.append(q.get_nowait()[0])
    assert res["r"]["report"] and os.path.isfile(res["r"]["report"]) and os.path.isfile(res["r"]["cwn"])
    assert "stopped" not in kinds
    assert len(os.listdir(out)) == 2


def test_stop_during_a_batch_pairs_report_keeps_and_reports_it(tmp_path, monkeypatch):
    """A one-core batch stopped while the last pair's report is written: that pair is finished and reported, not
    left as a CWN with no report (and no 'stopped' message)."""
    from cwn_compare import batch, engine, stock_jobs
    from cwn_compare.options import Options
    from rstools.cancel import StopQueue
    pairs = _batch_pairs(tmp_path, 2)
    monkeypatch.setattr(batch, "workers_for", lambda _p: 1)
    q = StopQueue()
    real = engine.write_report
    calls = []

    def stop_in_second(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            q.stop()
        return real(*a, **k)
    monkeypatch.setattr(engine, "write_report", stop_in_second)
    out = tmp_path / "out"
    out.mkdir()
    import threading                                        # (a Stop is seen on a worker thread, as in the window)
    t = threading.Thread(target=stock_jobs.batch, args=(pairs, Options(output_dir=str(out)), q))
    t.start()
    t.join(60)
    msgs = []
    while not q.empty():
        msgs.append(q.get_nowait())
    assert [m[0] for m in msgs if m[0] != "prog"] == ["batch_one", "batch_one", "batch_done"]
    assert all(m[5]["report"] for m in msgs if m[0] == "batch_one")
    assert len(os.listdir(out)) == 4                        # each pair's CWN and report


def test_a_pair_that_failed_just_before_stop_is_reported(tmp_path, monkeypatch):
    """A helper that failed in the moment before Stop is reported as not compared, not left out of the log."""
    import queue
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace as NS
    from cwn_compare import batch
    from cwn_compare.engine import RunError
    from rstools.cancel import Cancelled
    stopped = threading.Event()

    def fake_one(job, _limits, i):
        if i == 1:
            stopped.wait(5)
            raise RunError("Choose both files.")
        return {"cwn": "x"}
    monkeypatch.setattr(batch, "_one", fake_one)
    pairs = [(f"a{i}", f"b{i}") for i in range(2)]
    jobs = [NS(original=a, updated=b, output_dir=str(tmp_path), output_name=f"P{i}", report_format="xlsx")
            for i, (a, b) in enumerate(pairs)]
    seen = []

    def stop(_f, _m):
        stopped.set()
        raise Cancelled()
    out = batch._run_pool(ThreadPoolExecutor(2), jobs, pairs, lambda *a: seen.append(a), stop, queue.Queue())
    assert sorted((a[2], a[5]) for a in seen) == [("a0", ""), ("a1", "Choose both files.")]
    assert len(out) == 2


def test_an_unexpected_fault_in_one_batch_pair_is_logged(tmp_path, monkeypatch):
    """One pair's unexpected fault is written to the error log as a single run's is; a plain RunError is said as
    it is."""
    from cwn_compare import batch
    from cwn_compare.engine import RunError
    from rstools import errorlog
    pairs = _batch_pairs(tmp_path, 2)
    monkeypatch.setattr(batch, "workers_for", lambda _p: 1)

    def fail(opts, *a, **k):
        if opts.original == pairs[0][0]:
            raise KeyError("baseline")
        raise RunError("Choose both files.")
    monkeypatch.setattr(batch, "_one", fail)
    errs = []
    from cwn_compare.options import Options
    batch.run_batch(pairs, Options(output_dir=str(tmp_path / "out")), lambda *a: errs.append(a[5]))
    assert errs[0].startswith("Unexpected error") and "Details were saved to" in errs[0]
    assert "KeyError" in errorlog.read()
    assert errs[1] == "Choose both files."


def test_output_paths_fit_and_never_overwrite(tmp_path):
    from rstools import fsutil
    d = str(tmp_path)
    deep = os.path.join(d, *["Long Term Planning Team folder"] * 4)
    os.makedirs(deep)
    stem = "20-11-2026 SNGX SX Dec 26 Proof 3 vs Proof 5"
    tails = (".xlsx", " - Change Report.xlsx")
    room = fsutil.EXCEL_MAX_PATH - len(os.path.abspath(deep)) - 1 - len(tails[1]) - 4
    fitted = fsutil.fit_stem(deep, stem, tails)
    if room >= fsutil.MIN_STEM:                       # shortened to fit, at a word break
        assert len(fitted) <= room and stem.startswith(fitted)
    else:                                             # too deep to help: the full name is kept
        assert fitted == stem
    Path(os.path.join(deep, fitted + ".xlsx")).write_bytes(b"")
    assert fsutil.unique_stem(deep, stem, tails) == fitted + " (2)"
    very_deep = os.path.join(d, "x" * 200)
    assert fsutil.fit_stem(very_deep, stem, tails) == stem                 # never cut to a useless name
    assert fsutil.excel_warning([os.path.join(very_deep, stem + ".xlsx")])
    assert not fsutil.excel_warning([os.path.join(d, "short.xlsx")])
    assert os.path.basename(fsutil.temp_path(os.path.join(deep, stem + " - Change Report.xlsx"))).startswith("~tpt")
    with fsutil.atomic_path(os.path.join(deep, "a.txt")) as tmp, open(tmp, "w") as fh:
        fh.write("ok")
    assert Path(os.path.join(deep, "a.txt")).read_text() == "ok"
    assert not [n for n in os.listdir(deep) if n.endswith(".tmp")]


def test_every_module_imports():
    """A broken import (e.g. a name moved between modules) fails here, not in the built app (the window's modules:
    test_hygiene.test_every_qt_module_imports_and_none_loads_tkinter)."""
    import importlib
    import pkgutil
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for pkg in ("cwn_compare", "rstools"):
        for mod in pkgutil.walk_packages([os.path.join(root, pkg)], prefix=pkg + "."):
            importlib.import_module(mod.name)


def test_logo_files_ship_and_icons_refresh_after_an_update(tmp_path, monkeypatch):
    """The logo is the exe's icon in every size (the window shows the same icon), the build embeds it, and after an
    update Windows is told to refresh the icon - once per new exe."""
    import pytest
    Image = pytest.importorskip("PIL.Image")          # installed for the tests in the Windows build
    from rstools import updater
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with Image.open(os.path.join(root, "packaging", "TrainPlanningTools.ico")) as ico:
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"])
    spec = Path(os.path.join(root, "packaging", "TrainPlanningTools.spec")).read_text(encoding="utf-8")
    assert "icon=ICON" in spec and '(ICON, "packaging")' in spec
    d = str(tmp_path)
    exe = os.path.join(d, "TrainPlanningTools.exe")
    Path(exe).write_bytes(b"v1")
    Path(exe + ".old").write_bytes(b"v0")
    refreshed = []
    monkeypatch.setattr(updater, "running_exe", lambda: exe)
    monkeypatch.setattr(updater, "refresh_icons", lambda e=None: refreshed.append(e))
    stamp = os.path.join(d, "installed.txt")
    updater.after_start(stamp)
    assert refreshed == [exe] and not os.path.exists(exe + ".old")       # first start of this exe
    updater.after_start(stamp)
    assert refreshed == [exe]                                             # same exe: nothing to do
    Path(exe).write_bytes(b"version 2")                                   # updated
    updater.after_start(stamp)
    assert refreshed == [exe, exe]


def test_outputs_never_contain_formulas_from_input_text(tmp_path):
    """A cell such as '=cmd|...' in an input file is written to outputs as text, never as a live formula."""
    import zipfile
    import openpyxl
    from rstools.timetable.xlstyle import add_sheet, new_workbook
    from rstools.xlsave import save_workbook
    p = os.path.join(str(tmp_path), "x.xlsx")
    wb = new_workbook()
    add_sheet(wb, "S", ["A", "B"], [['=cmd|"/c calc"!A1', '=HYPERLINK("http://example.com","x")']], [10, 10])
    save_workbook(wb, p)
    assert b"<f>" not in zipfile.ZipFile(p).read("xl/worksheets/sheet1.xml")
    assert openpyxl.load_workbook(p).active["A2"].value == '=cmd|"/c calc"!A1'


def test_zip_bomb_is_refused(tmp_path, monkeypatch):
    import zipfile
    from rstools import limits
    from rstools.fsutil import UnsafeFileError, check_office_file
    from cwn_compare.loader import LoadError, load_any
    # the limits scaled down 1000 times, so the test needs 600 KB rather than 600 MB of memory and time
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "ZIP_PART_LIMIT": 512 * 1024,
                                           "ZIP_RATIO_FROM": 50 * 1024})
    p = str(tmp_path / "bomb.xlsx")
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/worksheets/sheet1.xml", b"\0" * (600 * 1024))     # 600 KB of nothing, ~1 KB packed
    import pytest
    with pytest.raises(UnsafeFileError):
        check_office_file(p)
    with pytest.raises(LoadError):
        load_any(p)


def test_xml_entity_attacks_are_refused(tmp_path):
    """The app's XML guard (rstools.safexml) refuses 'billion laughs' entity expansion and an external entity (XXE),
    as an Office part and as a file, and says why."""
    import pytest
    from rstools import safexml
    lol = ('<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa">' + "".join(
        f'<!ENTITY {chr(98 + i)} "' + ("&" + chr(97 + i) + ";") * 10 + '">' for i in range(9)) + ']><l>&j;</l>')
    secret = os.path.join(str(tmp_path), "secret.txt")
    with open(secret, "w") as fh:
        fh.write("TOPSECRET")
    xxe = f'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file://{secret}">]><r>&x;</r>'
    for i, text in enumerate((lol, xxe)):
        with pytest.raises(safexml.UnsafeXMLError, match="declaration"):
            safexml.fromstring(text.encode(), "part.xml")
        path = tmp_path / f"attack{i}.xml"
        path.write_text(text)
        with pytest.raises(safexml.UnsafeXMLError, match="declaration") as caught:
            safexml.check_file(str(path))
        assert "TOPSECRET" not in str(caught.value)


def test_updater_only_installs_verified_copies_of_the_app(tmp_path, monkeypatch):
    """No checksum, a wrong checksum or a file that is not a copy of the app: nothing is installed."""
    import hashlib
    import io
    import pytest
    from rstools import updater
    from test_install import app_zip
    good = app_zip()
    d = str(tmp_path)

    def fake_open(self, req, timeout=None):
        return io.BytesIO(payload)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", fake_open)
    rel = lambda digest="", notes="": updater.Release("9.9.9", "v9.9.9", notes, "", "https://api", len(payload),
                                                       digest)
    payload = good
    dest = os.path.join(d, "new.zip")
    with pytest.raises(updater.UpdateError, match="no checksum"):
        updater.download(rel(), dest)
    with pytest.raises(updater.UpdateError, match="did not match"):
        updater.download(rel("sha256:" + "0" * 64), dest)
    assert updater.download(rel("sha256:" + hashlib.sha256(good).hexdigest()), dest) == dest
    os.remove(dest)
    note = f"SHA-256 `{hashlib.sha256(good).hexdigest().upper()}`"           # releases made before GitHub digests
    assert updater.download(rel(notes=note), dest) == dest
    payload = b"<html>not a program</html>"
    with pytest.raises(updater.UpdateError, match="not a readable zip"):
        updater.download(rel("sha256:" + hashlib.sha256(payload).hexdigest()), os.path.join(d, "bad.zip"))
    assert not os.path.exists(os.path.join(d, "bad.zip")) and not any(n.endswith(".part") for n in os.listdir(d))
    assert updater._cmd_path(r"C:\Users\a%PATH%b\x.exe") == r"C:\Users\a%%PATH%%b\x.exe"
    with pytest.raises(updater.UpdateError):
        updater._cmd_path('C:\\a" & del x\\b.exe')


def test_typed_output_names_stay_in_the_chosen_folder(tmp_path):
    from rstools.fsutil import unique_stem
    d = str(tmp_path)
    for name in (r"..\..\Windows\x", "../../etc/x", "a:b", "CON", "..."):
        stem = unique_stem(d, name)
        full = os.path.abspath(os.path.join(d, stem + ".xlsx"))
        assert os.path.dirname(full) == os.path.abspath(d), name


def test_control_characters_never_break_an_output(tmp_path):
    """A stray control character in an input (e.g. text from a PDF print) is dropped, so Excel, Word
    and PDF outputs are still written and open cleanly."""
    import zipfile
    import xml.etree.ElementTree as ET
    from rstools.statspack.output import sink_for
    from rstools.statspack.units import Report
    from rstools.timetable.xlstyle import add_sheet, new_workbook
    from rstools.xlsave import save_workbook
    d = str(tmp_path)
    nasty = ["ctrl\x01\x0bchar", "\x00null", "<b>&amp;", "line\nbreak"]
    wb = new_workbook()
    add_sheet(wb, "S", ["A"], [[v] for v in nasty], [10])
    save_workbook(wb, os.path.join(d, "a.xlsx"))
    for fmt in ("xlsx", "docx", "pdf"):
        sink = sink_for(fmt)
        sink.report(Report("T", "title\x02", ["A"], [[v] for v in nasty], ["body"] * len(nasty)))
        path = os.path.join(d, "b" + sink.ext)
        sink.save(path, "x")
        if fmt != "pdf":
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name.endswith(".xml"):
                        ET.fromstring(z.read(name))
        else:
            from pypdf import PdfReader
            text = "".join(page.extract_text() for page in PdfReader(path).pages)
            assert "title" in text and "ctrlchar" in text and "null" in text, text     # (the characters dropped)


def test_updater_never_hangs_on_odd_replies_or_cut_downloads(monkeypatch):
    """Anything unexpected from GitHub becomes a readable UpdateError, and a half download is removed."""
    import http.client
    import io
    import json
    import tempfile
    import pytest
    from rstools import updater

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Resp(json.dumps([1, 2]).encode()))
    with pytest.raises(updater.UpdateError):
        updater.latest_release()

    class Cut(Resp):
        def read(self, n=-1):
            raise http.client.IncompleteRead(b"x")

    class Opener:
        def open(self, *a, **k):
            return Cut(b"")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener())
    rel = updater.Release(version="9.9.9", tag="v9.9.9", notes="", page="", asset_api="https://x", asset_size=10,
                          digest="sha256:" + "0" * 64)
    with tempfile.TemporaryDirectory() as d:
        dest = os.path.join(d, "new.exe")
        with pytest.raises(updater.UpdateError):
            updater.download(rel, dest)
        assert os.listdir(d) == []


def test_service_groups_listed_without_an_xml():
    """Before an XML is chosen the capacity report lists the built-in GTR groups, SNGX and TLGN."""
    from rstools.statspack.seats import default_headcode_groups
    codes = [c for c, _d in default_headcode_groups()]
    assert len(codes) > 40 and {"1A", "1C", "1T", "2V", "9J", "9Y"} <= set(codes)


def test_data_folder_beside_the_exe(monkeypatch, tmp_path):
    """The exe keeps its data beside itself; a new data folder starts with the settings from AppData."""
    from rstools import branding
    appdata, exe_dir = tmp_path / "appdata", tmp_path / "app"
    (appdata / branding.FOLDER / "rules").mkdir(parents=True)
    (appdata / branding.FOLDER / "settings.json").write_text('{"theme": "dark"}')
    (appdata / branding.FOLDER / "rules" / "s4.json.gz").write_bytes(b"x")
    exe_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "TrainPlanningTools.exe"))
    monkeypatch.setattr(branding, "_chosen", {})
    path = branding.settings_dir()
    assert path == str(exe_dir / branding.PORTABLE_FOLDER)
    assert Path(os.path.join(path, "settings.json")).read_text() == '{"theme": "dark"}'
    assert os.path.isfile(os.path.join(path, "rules", "s4.json.gz"))
    assert os.path.isfile(appdata / branding.FOLDER / "settings.json")        # the original is left alone
    assert not [n for n in os.listdir(path) if n.endswith(".tmp")]           # the write test leaves nothing


def test_data_folder_falls_back_when_the_exe_folder_is_read_only(monkeypatch, tmp_path):
    from rstools import branding
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ro" / "TrainPlanningTools.exe"))
    monkeypatch.setattr(branding, "_chosen", {})
    monkeypatch.setattr(branding, "_writable", lambda path: False)          # e.g. a shared, read-only folder
    assert branding.settings_dir() == str(appdata / branding.FOLDER)
    assert os.path.isdir(appdata / branding.FOLDER)
    assert not os.path.exists(tmp_path / "ro" / branding.PORTABLE_FOLDER)


def test_data_folder_from_source_is_appdata(monkeypatch, tmp_path):
    from rstools import branding
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert branding.settings_dir() == str(tmp_path / branding.FOLDER)


def test_error_messages(monkeypatch, tmp_path):
    """Files open in Excel and full disks get plain messages; anything else is logged for support."""
    import errno
    from rstools import errorlog
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    locked = errorlog.describe(PermissionError(13, "Permission denied", "C:\\out\\pack.xlsx"))
    assert "Close it in Excel" in locked and "pack.xlsx" in locked
    assert "disk is full" in errorlog.describe(OSError(errno.ENOSPC, "No space left on device"))
    try:
        raise KeyError("unexpected")
    except KeyError as exc:
        msg = errorlog.describe(exc)
    assert msg.startswith("Unexpected error") and errorlog.log_path() in msg
    assert "KeyError" in Path(errorlog.log_path()).read_text(encoding="utf-8")


def test_error_log_redaction(monkeypatch):
    """Paths, user and computer names, emails and quoted file text are hidden - each only when asked - and the app's
    own traceback lines are kept."""
    from rstools import errorlog as E
    monkeypatch.setenv("USERNAME", "jsmith")
    monkeypatch.setenv("COMPUTERNAME", "GTR-PC042")
    log = ("Traceback (most recent call last):\n"
           '  File "C:\\Users\\jsmith\\Desktop\\tpt app\\rstools\\stationbook.py", line 166, in read_plan\n'
           '    raise StationBookError(f"The XML \'{name}\' could not be read")\n'
           "ValueError: Cell 'London Victoria 05.37 1A01' in C:\\Users\\jsmith\\OneDrive\\Dec26 CWN.xlsx on "
           "GTR-PC042 for j.smith@example.com\n"
           "OSError: \\\\server\\share\\plans\\x y.xml and /home/jsmith/plans/a.xml and C:\\Plans\\\n"
           "PermissionError: [Errno 13] Permission denied: 'C:\\\\Users\\\\jsmith\\\\Downloads\\\\out.xlsx'\n")
    out = E.redact(log)
    assert out.splitlines() == [
        "Traceback (most recent call last):",
        '  File "<path>\\stationbook.py", line 166, in read_plan',
        '    raise StationBookError(f"The XML \'{name}\' could not be read")',          # source line kept
        "ValueError: Cell '<text>' in <path>\\Dec26 CWN.xlsx on <user> for <email>",
        "OSError: <path>\\x y.xml and <path>/a.xml and <folder>",
        "PermissionError: [Errno 13] Permission denied: '<path>\\out.xlsx'"]
    assert E.redact(log, paths=False, user=False, content=False) == log
    only_paths = E.redact(log, user=False, content=False)
    assert "jsmith" not in only_paths.split("ValueError")[1].split(" on ")[0] and "GTR-PC042" in only_paths
    assert "London Victoria" in only_paths and "j.smith@example.com" in only_paths
    only_user = E.redact(log, paths=False, content=False)
    assert "jsmith" not in only_user and "GTR-PC042" not in only_user and "OneDrive" in only_user
    only_content = E.redact(log, paths=False, user=False)
    assert "London Victoria" not in only_content and "jsmith" in only_content


def test_the_error_log_in_summary_groups_entries_by_kind():
    """Help > Error log's summary (4.37.22): the same error from the same place is one kind, counted, with its first
    and last time and the version it last happened in, the most recent kind first; a network or account problem
    is said as one, and a fault not seen since an older version may have been mended by an update."""
    from rstools import errorlog

    def entry(when, version, *lines):
        return f"\n===== {when}  v{version} =====\n" + "\n".join(lines) + "\n"
    helper = ('Traceback (most recent call last):', '  File "tpt_qt\\trackmap\\live.py", line 1, in spots',
              '  File "rstools\\livefeed\\placing.py", line 9, in place', "OSError: Live's helper process has ended")
    raw = ("(older entries removed)\n"
           + entry("01/12/2026 09:00:00", "4.9.0", *helper)
           + entry("02/12/2026 10:30:05", "4.37.6", *helper)
           + entry("03/12/2026 11:00:00", "4.37.21", "Live's SMART file could not be fetched:",
                   '  File "rstools\\livefeed\\download.py", line 46, in fetch',
                   "OSError: Network Rail refused the download (401). Check the account.")
           + entry("04/12/2026 12:00:00", "4.37.21", '  File "concurrent\\futures\\_base.py", line 4, in result',
                   '  File "tpt_qt\\trackmap\\window.py", line 7, in _draw', "IndexError: list index out of range"))
    kinds = errorlog.summary(raw, "4.37.21")
    assert [k.what for k in kinds] == ["IndexError: list index out of range",
                                       "OSError: Network Rail refused the download (401). Check the account.",
                                       "OSError: Live's helper process has ended"]
    fault, refused, helper_kind = kinds
    assert fault.fault and fault.where == "tpt_qt\\trackmap\\window.py (_draw)" and "Copy the log" in fault.advice
    assert not refused.fault and "Accounts and keys" in refused.advice
    assert helper_kind.times == 2 and helper_kind.first == "01/12/2026 09:00" and helper_kind.last == "02/12/2026 10:30"
    assert helper_kind.last_version == "4.37.6" and "update may have mended it" in helper_kind.advice
    assert helper_kind.where == "rstools\\livefeed\\placing.py (place)"
    assert errorlog.summary(raw, "4.37.6")[2].advice.startswith("A fault in the app. Copy")     # still happening
    assert errorlog.summary("") == []


def test_the_error_logs_new_entries_are_counted_from_the_last_look():
    """Help > Error log (n new) (4.37.23): entries newer than the newest one when the log was last looked at."""
    from rstools import errorlog
    raw = ("\n===== 30/11/2026 23:59:59  v4.37.20 =====\nValueError: a\n"
           "\n===== 01/12/2026 00:00:01  v4.37.21 =====\nValueError: b\n")      # (compared as dates, not as text)
    assert errorlog.newest_mark(raw) == "2026-12-01 00:00:01" and errorlog.newest_mark("") == ""
    assert errorlog.new_since(raw, "") == 2
    assert errorlog.new_since(raw, "2026-11-30 23:59:59") == 1
    assert errorlog.new_since(raw, errorlog.newest_mark(raw)) == 0


def test_error_log_never_keeps_file_contents_and_export_never_overwrites(tmp_path, monkeypatch):
    from rstools import errorlog as E
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path / "appdata"))
    xml = "<train id='1A01' " + "x" * 5000 + "/>"
    E.write(f"Traceback (most recent call last):\nParseError: {xml}")
    logged = E.read()
    assert "Traceback" in logged and "x" * (E.LINE_LIMIT + 1) not in logged and "characters left out" in logged
    out = tmp_path / "out"
    out.mkdir()
    import datetime
    import types

    class Day(datetime.date):
        @classmethod
        def today(cls):
            return cls(2027, 2, 1)                                  # one day for the whole test (no midnight race)
    monkeypatch.setattr(E, "datetime", types.SimpleNamespace(date=Day, datetime=datetime.datetime))
    existing = out / "error log 2027-02-01.txt"
    existing.write_text("keep me")
    p1 = E.export("first", str(out))
    p2 = E.export("second", str(out))
    assert existing.read_text() == "keep me"
    assert len({str(existing), p1, p2}) == 3 and Path(p1).read_text() == "first" and Path(p2).read_text() == "second"
    assert sorted(os.listdir(out)) == sorted([existing.name, os.path.basename(p1), os.path.basename(p2)])  # no temp
    import pytest
    with pytest.raises(OSError, match="this PC only"):
        E.export("x", r"\\server\share")
    assert E.clear() and E.read() == "" and E.clear()


def test_batch_pairing_ignores_versions_and_dates_written_with_underscores(tmp_path):
    """Underscores are word characters to a regular expression, so 'BTN_CWN_v1.2' or '_14-12-2026' kept their
    version or date and never paired. GTR's 'D12' drafts and '260918_' date stamps are ignored too."""
    from cwn_compare.batch import _key, pair_files
    assert {_key(n) for n in ("BTN_CWN_v1.2.xlsx", "BTN_CWN_v2.0.xlsx", "BTN_CWN_V1_2.xlsx", "BTN_CWN_Proof_2.xlsx",
                              "BTN-CWN-Proof-4.xlsx", "BTN_CWN_14-12-2026.xlsx", "BTN_CWN_14_12_2026.xlsx",
                              "BTN_CWN_D12.xlsx", "BTN CWN Proof 3 (1).xlsx")} == {"btn"}
    assert _key("Line_2_CWN_Proof_1.xlsx") == "line 2"                 # a number that is part of the name stays
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    for day in ("SX", "SO", "Su"):
        (a / f"260918_-_GTRTLGN_Dec26_D12_Draft_CWN_-_{day}.xlsx").write_bytes(b"")
        (b / f"261002_-_GTRTLGN_Dec26_D13_Draft_CWN_-_{day}.xlsx").write_bytes(b"")
    pairs, left, right = pair_files(str(a), str(b))
    assert not left and not right
    assert sorted(os.path.basename(o)[-7:] + os.path.basename(u)[-7:] for o, u in pairs) == [
        "SO.xlsxSO.xlsx", "SX.xlsxSX.xlsx", "Su.xlsxSu.xlsx"]


def test_between_flag_is_checked_before_reading():
    """--between / --at / --direction mistakes stop the run at once with a plain message - never ignored."""
    import contextlib
    import io
    import TrainPlanningTools as cli
    base = ["--xml", "missing.xml", "--trent", "missing.docx"]
    for args, says in ((["--capacity-group", "1A", "--between", "07:00", "--at", "Brighton"], "two times"),
                       (["--capacity-group", "1A", "--between", "23:00-24:30", "--at", "Brighton"], "'24:30'"),
                       (["--between", "07:00-10:00", "--at", "Brighton"], "are for a capacity report"),
                       (["--capacity-group", "1A", "--at", "Brighton"], "go with --between"),
                       (["--capacity-group", "1A", "--between", "07:00-10:00"], "needs --at"),
                       (["--capacity-from", "Brighton", "--capacity-to", "Victoria", "--between", "07:00-10:00",
                         "--at", "Brighton"], "Leave out --at")):
        out, code = io.StringIO(), None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                cli.statspack_cli(base + args)
            except SystemExit as exc:
                code = exc.code
        assert code == 2 and says in out.getvalue(), (args, code, out.getvalue())      # a usage error


def test_window_times_stop_at_24_00():
    import pytest
    from rstools.statspack.seats import SeatsError, parse_time
    assert parse_time("07:00") == 7 * 3600 and parse_time("0700") == 7 * 3600 and parse_time("24:00") == 86400
    for bad in ("24:30", "24:59", "07:60", "7", ""):
        with pytest.raises(SeatsError):
            parse_time(bad)


def test_batch_key_keeps_numbers_that_are_not_versions_or_dates():
    from cwn_compare.batch import _key
    assert _key("BTN_CWN_v1_2.xlsx") == _key("BTN_CWN_v2_0.xlsx") == "btn"            # underscore versions
    assert _key("260918_-_GTRTLGN_Dec26_D12_Draft_CWN_-_SX.xlsx") == _key(
        "261002_-_GTRTLGN_Dec26_D13_Draft_CWN_-_SX.xlsx") != _key("261002_-_GTRTLGN_Dec26_D13_Draft_CWN_-_SO.xlsx")
    assert _key("Line 2 CWN Proof 1.xlsx") != _key("Line 3 CWN Proof 1.xlsx")
    assert _key("Unit 377001 CWN.xlsx") != _key("Unit 377002 CWN.xlsx")                 # not a date: kept
    assert _key("Diagram 20261399.xlsx") == "diagram 20261399"                           # month 13: not a date
    assert _key("Route 12 13 14 CWN.xlsx") == "route 12 13 14"
    assert _key("BTN v2 12 car.xlsx") == "btn 12 car"                                    # the version only
    for dated in ("BTN 20260918.xlsx", "BTN 260918.xlsx", "BTN 14 12 26.xlsx", "BTN_14_12_2026.xlsx",
                  "BTN 2026.12.14.xlsx", "BTN-14-12-2026.xlsx"):
        assert _key(dated) == "btn", dated


def _capacity_args(**kw):
    import argparse
    base = dict(seats_group="", seats_corridor="", seats_from="", seats_to="", between="", at="", direction=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_capacity_window_raises_instead_of_exiting():
    import pytest
    import TrainPlanningTools as cli
    from rstools.statspack.engine import StatsPackError
    with pytest.raises(StatsPackError, match="two times"):
        cli._capacity_window(_capacity_args(seats_group="1A", between="07:00", at="Brighton"))
    with pytest.raises(StatsPackError, match="not a time"):
        cli._capacity_window(_capacity_args(seats_group="1A", between="07:00-25:00", at="Brighton"))
    assert cli._capacity_window(_capacity_args(seats_group="1A", between="07:00-10:00", at="Brighton")) == (
        "Brighton", "07:00", "10:00")
    assert cli._capacity_window(_capacity_args(seats_group="1A")) is None


def test_every_between_at_direction_combination():
    """Each mix of capacity report, --between, --at and --direction: a plain message for every invalid one,
    given before any file is read; the valid ones get past the checks."""
    import contextlib
    import io
    import itertools
    import TrainPlanningTools as cli
    reports = {"none": [], "group": ["--capacity-group", "1A"], "corridor": ["--capacity-corridor", "BML"],
               "journey": ["--capacity-from", "Brighton", "--capacity-to", "Victoria"]}
    betweens = {"none": [], "ok": ["--between", "07:00-10:00"], "one": ["--between", "07:00"],
                "late": ["--between", "23:00-24:30"]}
    ats = {"none": [], "at": ["--at", "Brighton"]}
    directions = {"none": [], "both": ["--direction", "both"]}
    seen = 0
    for (rk, r), (bk, b), (ak, at), (dk, d) in itertools.product(reports.items(), betweens.items(), ats.items(),
                                                                 directions.items()):
        if rk == "none" and bk == ak == dk == "none":
            continue                                            # a stats pack: not a window question
        if rk == "none":
            expect = "are for a capacity report"
        elif bk == "none" and (ak != "none" or dk != "none"):
            expect = "go with --between"
        elif bk == "one":
            expect = "two times"
        elif bk == "late":
            expect = "'24:30' is not a time"
        elif bk == "ok" and rk == "journey" and ak == "at":
            expect = "Leave out --at"
        elif bk == "ok" and rk != "journey" and ak == "none":
            expect = "needs --at"
        else:
            expect = ""                                         # valid: fails later, on the missing XML
        out, code = io.StringIO(), None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                cli.statspack_cli(["--xml", "missing.xml", "--trent", "missing.docx"] + r + b + at + d)
            except SystemExit as exc:
                code = exc.code
        text = out.getvalue().split("error:")[-1]              # the message, without the usage line
        usage = expect or rk == "corridor"                      # 'BML' is not a known corridor: refused up front
        assert code == (2 if usage else 1), (rk, bk, ak, dk, text)      # a usage error; a valid one fails reading
        if expect:
            assert expect in text, (rk, bk, ak, dk, text)
        else:
            assert "--between" not in text and "--at " not in text and "not a time" not in text, (rk, bk, ak, dk, text)
        seen += 1
    assert seen == 4 * 4 * 2 * 2 - 1


def test_rules_in_use_line(monkeypatch, tmp_path):
    import datetime
    from rstools import rules
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    text, stale = rules.in_use(datetime.date(2027, 1, 10))
    assert text == "Rules: TPR 2027 (v4) · Section 4: 2027 EAS v4 (built in)" and not stale     # built-in set
    monkeypatch.setattr(rules, "active_set_info", lambda: None)
    text, stale = rules.in_use(datetime.date(2027, 1, 10))
    assert "Section 4: none added" in text and stale
    monkeypatch.setattr(rules, "active_set_info", lambda: {"name": "2027 EAS v4", "to": "2027-12-11"})
    assert rules.in_use(datetime.date(2027, 1, 10)) == ("Rules: TPR 2027 (v4) · Section 4: 2027 EAS v4", False)
    assert rules.in_use(datetime.date(2028, 1, 10))[1]                       # both past their last date


def test_zip_part_compressed_as_it_is_made():
    """A Word document is compressed section by section (never held whole); the file is a valid zip with the
    same content as writing the text in one go."""
    import zipfile
    from rstools.zipw import Deflated, write_zip
    with tempfile.TemporaryDirectory() as d:
        text = "".join(f"<row n='{i}'>Ünïcødé text {i}</row>" for i in range(20000))
        part = Deflated()
        for i in range(0, len(text), 777):
            part.write(text[i:i + 777])
        write_zip(os.path.join(d, "a.zip"), [("doc.xml", part.close()), ("small.xml", b"<x/>")])
        with zipfile.ZipFile(os.path.join(d, "a.zip")) as z:
            assert z.testzip() is None
            assert z.read("doc.xml").decode("utf-8") == text and z.read("small.xml") == b"<x/>"


# ------------------------------------------------------------------ 3.27: drops, local outputs, steady UI
def test_drop_replaces_the_box_it_is_dropped_on(tmp_path):
    """A file dropped on a filled box replaces it; dropped elsewhere it fills an empty box first, else replaces
    the box it belongs in; two files for two boxes go in date order; files with no box are left over."""
    from rstools.dropping import Slot, route_drop
    d = str(tmp_path)
    old, new = os.path.join(d, "old.xlsx"), os.path.join(d, "new.xlsx")
    for i, p in enumerate((old, new)):
        Path(p).write_bytes(b"")
        os.utime(p, (1000 + i, 1000 + i))
    xlsx = (lambda p: p.endswith(".xlsx"))
    slots = [Slot("a.xlsx", xlsx), Slot("b.xlsx", xlsx, prefer=lambda p: True)]
    a, b = slots
    assert route_drop(["x.xlsx"], slots, slots[0]) == (1, []) and a.text == "x.xlsx" and b.text == "b.xlsx"
    assert route_drop(["y.xlsx"], slots) == (1, []) and b.text == "y.xlsx"              # its home box, replaced
    a.text = ""
    route_drop(["z.xlsx"], slots)
    assert a.text == "z.xlsx" and b.text == "y.xlsx"                                     # the empty box first
    route_drop([new, old], slots)
    assert (a.text, b.text) == (old, new)                                                # older file first
    placed, left = route_drop(["n.xml"], slots)
    assert placed == 0 and left == ["n.xml"]
    many = Slot("p1.pdf", lambda p: p.endswith(".pdf"), multi=True)
    route_drop(["p2.pdf"], [many])
    assert many.text == "p1.pdf ; p2.pdf" and many.touched              # a box of several adds


def test_outputs_saved_locally(tmp_path, monkeypatch):
    """No folder chosen, or a network folder: outputs go to Downloads; a local folder chosen is used."""
    from rstools import fsutil
    d = str(tmp_path)
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: d)
    assert fsutil.is_network_path(r"\\server\share\CWNs")
    assert fsutil.is_network_path(r"\\?\UNC\server\share")
    assert not fsutil.is_network_path(r"\\?\C:\Users\me")
    assert not fsutil.is_network_path(tempfile.gettempdir())
    assert fsutil.output_folder("") == d
    assert fsutil.output_folder(r"\\server\share") == d
    assert fsutil.output_folder(tempfile.gettempdir()) == tempfile.gettempdir()


def test_progress_never_goes_back(tmp_path):
    """Real progress from the reorder engine only ever moves forward and ends at 1."""
    import openpyxl
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_compare as tc
    from cwn_compare.reorder import reorder_cwn
    d = str(tmp_path)
    rows = [list(r) for r in tc.BTN_ORIG]
    rows[2][1] = "FO"
    late = list(rows[2]); late[1] = "MO"
    src = os.path.join(d, "p.xlsx")
    tc.make(src, rows[:3] + [late] + rows[3:], tc.VIC_ORIG)
    seen = []
    reorder_cwn(src, d, progress=lambda f, m: seen.append(f))
    assert seen == sorted(seen) and seen[-1] == 1.0 and len(seen) > 4
    assert openpyxl.load_workbook(os.path.join(d, "p (variants in day order).xlsx"))


def test_command_line_unknown_command_and_help(capsys):
    import pytest
    import TrainPlanningTools as cli
    with pytest.raises(SystemExit) as caught:
        cli.main(["statpack", "--xml", "x.xml"])
    err = capsys.readouterr().err
    assert caught.value.code == 2 and "unknown command 'statpack'" in err
    for name in ("stationbook", "reorder", "statspack", "timetable", "section4", "berthing", "workings-berthing",
                 "selftest"):
        assert name in err
    with pytest.raises(SystemExit) as caught:
        cli.main(["--help"])
    assert caught.value.code == 0 and "section4" in capsys.readouterr().out      # the commands are listed
    cli.main(["selftest", "--help"])                                              # help, not a file called --help
    assert "usage: TrainPlanningTools selftest" in capsys.readouterr().out
    with pytest.raises(SystemExit) as caught:
        cli.main(["SECTION4", "--xml", "missing.xml"])                             # commands are not case sensitive
    assert caught.value.code == 2 and "could not be found" in capsys.readouterr().err


def test_a_file_that_is_not_a_workbook_is_said_plainly_and_not_logged(tmp_path):
    """K18 / K16: a file in a CWN box that is not a workbook wrote full tracebacks to error.log (an expected bad
    input) and was described as 'File is not a zip file'."""
    from cwn_compare.days import read_days_cached
    from cwn_compare.loader import LoadError, load_any
    from rstools import errorlog
    bad = tmp_path / "x.xlsx"
    bad.write_bytes(b"not a workbook")
    before = os.path.getsize(errorlog.log_path()) if os.path.exists(errorlog.log_path()) else 0
    assert read_days_cached([str(bad)], {}) == {str(bad): None}
    after = os.path.getsize(errorlog.log_path()) if os.path.exists(errorlog.log_path()) else 0
    assert after == before
    try:
        load_any(str(bad))
    except LoadError as exc:
        assert "zip" not in str(exc) and "is not an Excel workbook. Open it in Excel" in str(exc), exc
    else:
        raise AssertionError("a file that is not a workbook was read")
