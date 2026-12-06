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
from waiting import wait_until  # noqa: E402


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


def test_settings_keep_app_wide_values():
    """Options saved by a CWN run must keep the app-wide settings (token, update check, saved comparisons)."""
    import pytest
    pytest.importorskip("tkinter")
    from cwn_compare.gui import APP_WIDE
    from cwn_compare.options import Options
    assert {"github_token", "check_updates", "saved", "notify_done", "theme", "recent"} <= set(APP_WIDE)
    assert all(hasattr(Options(), k) for k in APP_WIDE)


def test_help_text_lookup():
    import pytest
    pytest.importorskip("tkinter")
    from rstools.help_text import lookup
    # help that adds something is kept: formats, examples, what blank means, what is copied
    assert "never overwritten" in lookup("Output name:") and "10-15" in lookup("Platforms (optional):")
    assert "48 hours" in lookup("Fuel check (171s)") and lookup("Other depots")
    # no pop-ups on the menu bar, and none that only repeat the control's own words
    for redundant in ("Options", "Saved settings", "Help", "Browse...", "Clear", "Swap the two files",
                      "Create stats pack", "Open report", "All days", "Weekdays", "Mon", "MO", "377/4",
                      "SNGX (BI, SU, SL)", "Original Attune XML:", "Changed rows only"):
        assert lookup(redundant) is None, redundant
    assert lookup("nothing like this") is None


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
    """A broken import (e.g. a name moved between modules) fails here, not in the built app.
    Window modules are imported only where tkinter is available."""
    import importlib
    import importlib.util
    import pkgutil
    have_tk = importlib.util.find_spec("tkinter") is not None
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for pkg in ("cwn_compare", "rstools"):
        for mod in pkgutil.walk_packages([os.path.join(root, pkg)], prefix=pkg + "."):
            name = mod.name
            if not have_tk and (name.endswith(("gui", "gui_tab", "theme", "widgets", "icons", "help_text", "notify",
                                               "update_dialog", "autocomplete", "rules_dialog",
                                               "locations_dialog", "notes_dialog", "settings_dialog",
                                               "table_editor", "trackmap.window", "live.routepane", "gui_base",
                                               "gui_shell", "gui_saved", "gui_dialogs", "stock_tab", "stock_berth",
                                               "stock_book", "live.tab_base", "live.tab_layout", "live.tab_map",
                                               "live.tab_review", "guide_window"))):
                continue
            importlib.import_module(name)


def test_logo_files_ship_and_icons_refresh_after_an_update(tmp_path, monkeypatch):
    """The logo is in every place it is shown (exe icon in all sizes, header and window PNGs), the build
    embeds it, and after an update Windows is told to refresh the icon - once per new exe."""
    import pytest
    Image = pytest.importorskip("PIL.Image")          # installed for the tests in the Windows build
    from rstools import updater
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with Image.open(os.path.join(root, "packaging", "TrainPlanningTools.ico")) as ico:
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"])
    for name, size in (("logo.png", 64), ("logo_48.png", 48), ("logo_32.png", 32), ("logo_16.png", 16)):
        with Image.open(os.path.join(root, "rstools", "assets", name)) as im:
            assert im.size == (size, size)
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


def test_compact_layout_hides_tips_only():
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools import theme
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        frame = ttk.LabelFrame(root, text="1.", padding=8)
        frame.grid()
        tip = theme.tip(ttk.Label(frame, text="Tip: drag and drop..."))
        tip.grid(row=0, column=0)
        keep = ttk.Label(frame, text="Leave the name blank...")
        keep.grid(row=1, column=0)
        theme.set_compact(root, True)
        root.update()
        assert not tip.winfo_ismapped() and keep.winfo_ismapped()
        tip.grid(row=0, column=0)                        # a tab showing it again after a mode change
        root.update()
        root.update()
        assert not tip.winfo_ismapped()
    finally:
        theme.COMPACT["on"] = False
        root.destroy()


def test_third_party_notices_ship():
    """The licences of the bundled open-source software ship with the app (Help > Third-party software)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rstools", "assets",
                        "THIRD_PARTY_NOTICES.txt")
    text = Path(path).read_text(encoding="utf-8")
    for name in ("openpyxl", "pyxlsb", "LGPL", "pypdf", "pypdfium2", "PDFium", "ReportLab", "tkinterdnd2"):
        assert name in text


def test_station_suggestions_open_above_a_box_at_the_bottom_of_the_screen():
    """The list of names opens below the box, or above it when there is no room below (the box near the
    bottom of the screen); closing the box stops any pending hide check."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools import theme
    from rstools.autocomplete import Suggest
    names = [f"Station {i}" for i in range(20)]
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        box = ttk.Entry(root)
        box.pack()
        s = Suggest(box, lambda: names)
        bottom = theme.screen_area(box)[3]
        for y, below in ((0, True), (bottom - 60, False)):
            root.geometry(f"+0+{y}")
            root.update()
            s.show(names)
            root.update()
            top = s.popup.winfo_rooty()
            if below:
                assert top >= box.winfo_rooty() + box.winfo_height() - 1
            else:
                assert top + s.popup.winfo_height() <= box.winfo_rooty() + 1
            s.hide()
        s._later_hide()
        assert s._hide_job is not None
        box.destroy()
        assert s._hide_job is None
    finally:
        root.destroy()


@pytest.mark.focus
def test_station_suggestions_as_you_type():
    """Typing in a station box lists matching names below it (starts-with first); Down + Enter takes one,
    and anything can still be typed over the box."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools.autocomplete import Suggest, matches
    names = ["Brighton", "Preston Park", "London Bridge", "London Victoria", "Hove", "Burgess Hill"]
    assert matches("lon", names) == ["London Bridge", "London Victoria"]
    assert matches("bri", names) == ["Brighton", "London Bridge"]         # a word starting with it comes next
    assert matches("ill", names) == ["Burgess Hill"]
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        picked = []
        box = ttk.Combobox(root, values=names)
        box.pack()
        box.set("Hove")                                   # existing text can be typed over
        s = Suggest(box, lambda: names, picked.append)
        root.update()
        box.focus_force()
        box.delete(0, "end")
        box.insert(0, "lon")
        box.event_generate("<KeyRelease>", keysym="n")
        root.update()
        assert s.shown and list(s.box.get(0, "end")) == ["London Bridge", "London Victoria"]
        box.event_generate("<Down>")
        box.event_generate("<Down>")
        box.event_generate("<Return>")
        root.update()
        assert box.get() == "London Victoria" and picked == ["London Victoria"] and not s.shown
        box.delete(0, "end")
        box.insert(0, "Somewhere new")                    # a name not in the list is kept as typed
        box.event_generate("<KeyRelease>", keysym="w")
        root.update()
        assert box.get() == "Somewhere new" and not s.shown
    finally:
        root.destroy()


def test_service_groups_listed_without_an_xml():
    """Before an XML is chosen the capacity report lists the built-in GTR groups, SNGX and TLGN."""
    from rstools.statspack.seats import default_headcode_groups
    codes = [c for c, _d in default_headcode_groups()]
    assert len(codes) > 40 and {"1A", "1C", "1T", "2V", "9J", "9Y"} <= set(codes)


def test_display_scaling_maths():
    """Moving to a display with other scaling keeps the window's physical size, inside that display."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools import theme
    assert theme.rescaled_size(1200, 800, 2.0) == (2400, 1600)
    assert theme.rescaled_size(1200, 800, 2.0, (0, 0, 3840, 2100)) == (2400, 1600)
    assert theme.rescaled_size(2400, 1600, 0.5, (2560, 0, 5120, 1400)) == (1200, 800)
    assert theme.rescaled_size(2400, 1600, 1.0, (0, 0, 1920, 1040)) == (1920, 1040)


def test_window_rescales_when_moved_to_a_display_with_other_scaling(monkeypatch):
    """The app redrawn for a 200% display: fonts, wrapped text, column room and the window double, and come
    back when it returns to the 100% display."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from tkinter import font
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            app.update()
            base_dpi = app.dpi
            # the window-move watcher asks the display for its scaling: it must see the faked display too, or
            # on a slow machine it fires mid-test and (correctly) switches back to the real display's scaling
            shown = {"dpi": base_dpi}
            monkeypatch.setattr(g.theme, "window_dpi", lambda root: shown["dpi"])
            monkeypatch.setattr(g.theme, "displays", lambda: [])        # (Windows: the real displays are not used)
            line = font.nametofont("TkDefaultFont", app).metrics("linespace")
            wrap = int(str(app.book_note.cget("wraplength")))
            col = int(app.outer.columnconfigure(0)["minsize"])
            app.geometry("1200x800")
            app.update()
            shown["dpi"] = base_dpi * 2
            app.dpi_changed(base_dpi * 2)
            app.update()
            assert font.nametofont("TkDefaultFont", app).metrics("linespace") >= line * 1.7
            assert abs(int(str(app.book_note.cget("wraplength"))) - wrap * 2) <= 1
            assert int(app.outer.columnconfigure(0)["minsize"]) == col * 2
            # (on Windows the window manager may apply the larger size a moment after the update)
            assert wait_until(app, lambda: app.winfo_width() >= 2000
                              or app.winfo_width() >= app.winfo_screenwidth() - 50, 2)
            shown["dpi"] = base_dpi
            app.dpi_changed(base_dpi)
            app.update()
            assert font.nametofont("TkDefaultFont", app).metrics("linespace") == line
            assert abs(int(str(app.book_note.cget("wraplength"))) - wrap) <= 1
            assert int(app.outer.columnconfigure(0)["minsize"]) == col
        finally:
            app._on_close()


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


def test_help_menu_opens_the_error_log(monkeypatch):
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from rstools import errorlog
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        shown, opened = [], []
        monkeypatch.setattr(g.messagebox, "showinfo", lambda *a, **k: shown.append(a[1]))
        monkeypatch.setattr("cwn_compare.gui_dialogs._open_path", lambda path: opened.append(path))
        try:
            app._open_error_log()
            assert "No errors have been recorded" in shown[0] and not opened
            errorlog.write('Traceback: test\nValueError: \'London Victoria 05.37\' in C:\\Users\\jsmith\\a b\\x.xlsx')
            app._open_error_log()
            win = app._error_log_win
            box = next(w for w in win.winfo_children() if isinstance(w, tk.Text))
            text = box.get("1.0", "end")
            assert "Traceback: test" in text and "jsmith" not in text and "London Victoria" not in text
            assert "<path>\\x.xlsx" in text and "'<text>'" in text
            ticks = [w for f in win.winfo_children() for w in f.winfo_children() if w.winfo_class() == "TCheckbutton"]
            assert len(ticks) == 3
            for t in ticks:
                t.invoke()                                  # untick: everything shown as logged
            text = box.get("1.0", "end")
            assert "jsmith" in text and "London Victoria" in text
            win.destroy()
            assert not opened
        finally:
            app._on_close()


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


def test_professional_layout_captions_icons_and_status_bar(monkeypatch):
    """Long notes show as a short caption with the full text on hover; an empty note takes no room;
    Run / Browse / Open buttons and the tabs carry drawn icons; the status bar shows the last result with
    links to its output (not after a failure)."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from rstools import theme
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        monkeypatch.setenv("TPT_COMPACT", "0")              # the full layout, whatever the screen height
        monkeypatch.setitem(theme.COMPACT, "on", False)
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            app.update()
            from tkinter import ttk
            hint = theme.tip(ttk.Label(app.outer, text="Tip: drag files here.", style="Small.TLabel"), "Tips")
            hint.grid(row=9, column=0, sticky="w")
            app.update()
            assert str(hint.cget("text")) == "Tips" and "drag" in hint.full_text().lower()
            assert str(hint.cget("image"))                                  # the info icon
            hint.configure(text="")
            app.update()
            assert hint.winfo_manager() == "" and not str(hint.cget("text"))   # empty: no room taken
            hint.configure(text="Drop two CWNs here.")
            app.update()
            assert hint.winfo_manager() == "grid" and hint.full_text() == "Drop two CWNs here."
            assert app.prev_info.winfo_manager() == ""                       # blank in this mode
            assert str(app.run_btn.cget("image")) and str(app.open_cwn.cget("image"))
            assert all(str(app.notebook.tab(i, "image")) for i in range(4))
            out = os.path.join(d, "result.xlsx")
            Path(out).write_bytes(b"")
            app.open_outputs([out])                         # a run finished (not opened: the box is unticked)
            app.notify_done("CWN comparison finished", "3 change(s) found.")
            app.update()
            assert "CWN comparison finished" in str(app.status_text.cget("text"))
            assert app.status_open.winfo_manager() == "grid" and app._status_paths == [out]
            app.notify_done("CWN comparison failed", "The file is locked.", False)
            app.update()
            assert "failed" in str(app.status_text.cget("text")) and app.status_open.winfo_manager() == ""
            theme.COMPACT["on"] = True                      # compact layout: captions stay hidden when set
            hint.configure(text="")
            app.update()
            hint.configure(text="Another tip.")
            app.update()
            assert hint.winfo_manager() == "" and hint.full_text() == "Another tip."
        finally:
            theme.COMPACT["on"] = False
            app._on_close()


def test_tick_boxes_and_radio_buttons_drawn_for_the_scaling(monkeypatch):
    """The drawn themes (dark, high contrast, light off Windows) draw tick boxes and radio buttons as images
    sized for the display: twice the scaling gives twice the size, and the focus-outline switch (mouse /
    keyboard) keeps them in the layout."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from tkinter import ttk
    from rstools import theme
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        try:
            root = tk.Tk()
        except tk.TclError:
            pytest.skip("no display")
        try:
            style = ttk.Style(root)
            root.ui_scale = 1.0
            theme.apply(root, "dark")
            images = root._indicator_images
            small = (images["check"].width(), images["check"].height())
            assert ".Checkbutton.indicator" in str(style.layout("TCheckbutton"))
            assert ".Radiobutton.indicator" in str(style.layout("TRadiobutton"))
            theme.watch_focus_cues(root)
            for name in ("TCheckbutton", "TRadiobutton"):
                for layout in (style.layout(name), style.layout(theme.KEYBOARD + name)):    # mouse and keyboard
                    assert f".{name[1:]}.indicator" in str(layout) and "'TPT" in str(layout)
            root.ui_scale = 2.0
            theme.apply(root, "dark", recolour=False)
            mark = small[1] - 1                         # (the image's spare row is never drawn)
            assert images["check"].height() - 1 == 2 * mark and images["radio_on"].height() - 1 == 2 * mark
            box = ttk.Checkbutton(root, text="x")
            box.pack()
            root.update()
            assert box.winfo_reqheight() >= 2 * mark
            theme.apply(root, "contrast")                 # recoloured in place: same images, new colours
            assert root._indicator_images["check"] is images["check"]
        finally:
            root.destroy()


def test_display_watcher_only_watches_the_main_window(monkeypatch):
    """Child widgets resizing never run the display watcher; a move within the same display schedules nothing;
    moving to a display with other scaling rescales once, soon after."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        seen, rescaled = [], []
        try:
            app.update()
            shown = {"dpi": app.dpi}
            monkeypatch.setattr(g.theme, "window_dpi", lambda root: shown["dpi"])
            monkeypatch.setattr(g.theme, "displays", lambda: [])        # (Windows: the real displays are not used)
            # the real mouse buttons: a click anywhere on the PC while the tests run would hold the rescale back
            # (as a drag of the window does) for as long as the button is down
            monkeypatch.setattr(g.theme, "mouse_held", lambda: False)
            real_moved = app._moved
            app.bind_class("TPTMain", "<Configure>", lambda e: (seen.append(e.widget), real_moved(e)))
            monkeypatch.setattr(app, "dpi_changed", lambda dpi: rescaled.append(dpi))
            width, height = app.winfo_width() + 40, app.winfo_height()   # a size it has not got: a resize event
            app.geometry(f"{width}x{height}")
            assert wait_until(app, lambda: seen, 2)
            assert all(w is app for w in seen)                   # only the main window's own events
            assert app._dpi_after is None and not rescaled       # same display: nothing to do
            shown["dpi"] = app.dpi * 2
            seen.clear()
            app.geometry(f"{width + 10}x{height}")
            # the event can arrive after the first update on Windows; the rescale is scheduled, or already done
            assert wait_until(app, lambda: seen, 2)
            assert app._dpi_after is not None or rescaled
            assert wait_until(app, lambda: rescaled, 2)
            assert rescaled == [shown["dpi"]]
        finally:
            app._on_close()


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


def test_rescale_reuses_drawn_images(monkeypatch):
    """Icons and tick boxes drawn for a display's scaling are kept, and can be drawn ahead of time for the other
    displays: moving to one (and back) draws nothing new. A scaling change only re-applies sizes, not colours."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from rstools import icons, theme
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        monkeypatch.setenv("TPT_COMPACT", "0")
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            app.update()
            assert theme.monitor_dpis() == [] or sys.platform.startswith("win")
            recoloured = []
            monkeypatch.setattr(theme, "_recolour", lambda *a: recoloured.append(a))
            theme.prewarm(app, [app.dpi * 2])
            drawn = (icons.draw.cache_info().misses, theme.indicator_image.cache_info().misses)
            base = app.dpi
            app.dpi_changed(base * 2)
            app.update()
            app.dpi_changed(base)
            app.update()
            assert (icons.draw.cache_info().misses, theme.indicator_image.cache_info().misses) == drawn
            assert not recoloured                            # sizes only
            assert app.run_btn.cget("image") and app._indicator_images["check"].height() >= 11
        finally:
            app._on_close()


def test_window_placed_on_screen_after_a_scaling_change():
    """After a move to a display with other scaling the window is at least as big as its content needs
    (nothing cut off), no bigger than the work area, and moved back inside it if it sticks out."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools.theme import place_window
    area = (0, 0, 1920, 1040)
    assert place_window(100, 100, 1000, 700, 1200, 800, area) == (100, 100, 1200, 800)        # grown to fit
    assert place_window(100, 100, 1500, 900, 1200, 800, area) == (100, 100, 1500, 900)        # kept if bigger
    assert place_window(1500, 600, 1200, 800, 1200, 800, area, (16, 40)) == (704, 200, 1200, 800)  # moved in
    assert place_window(-300, -50, 3000, 2000, 2500, 1500, area, (16, 40)) == (0, 0, 1904, 1000)   # screen-sized
    left = (-1920, 0, 0, 1080)                                                                  # a display on the left
    assert place_window(-200, 100, 800, 600, 900, 700, left) == (-900, 100, 900, 700)


def test_a_dialog_opens_over_the_main_window_on_its_display():
    """Settings, the user guide and the other dialogs open centred over the main window, a third of the way down,
    and inside the work area of the main window's display (audit 2: they opened at the main display's corner)."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools.theme import over
    area = (0, 0, 1920, 1040)
    assert over((400, 200, 1200, 800), (600, 400), area) == (700, 333)              # centred, a third down
    assert over((1500, 700, 400, 300), (800, 600), area) == (1120, 400)             # kept on the display
    left = (-1920, 0, 0, 1040)                                                      # the app on a left display
    assert over((-1600, 100, 1200, 800), (600, 400), left) == (-1300, 233)
    assert over((-300, 100, 1200, 800), (600, 400), left) == (-600, 233)            # not over onto the main one
    assert over((100, 100, 300, 200), (2400, 1200), area) == (0, 0)                 # bigger than the display


def test_rescale_waits_for_the_drag_to_end_then_fits_the_window(monkeypatch):
    """While the mouse button is held (the window still being dragged) the rescale waits; once let go it rescales
    in one step, and the window ends up fully on the screen and big enough for its content."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from rstools import theme
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        monkeypatch.setenv("TPT_COMPACT", "0")
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            app.update()
            shown = {"dpi": app.dpi, "held": True}
            monkeypatch.setattr(g.theme, "window_dpi", lambda root: shown["dpi"])
            monkeypatch.setattr(g.theme, "displays", lambda: [])        # (Windows: the real displays are not used)
            monkeypatch.setattr(g.theme, "mouse_held", lambda: shown["held"])
            area = theme.screen_area(app)
            app.geometry(f"1100x700+{area[2] - 1150}+{area[1] + 20}")      # near the right edge
            app.update()
            base = app.dpi
            shown["dpi"] = base * 2
            app._check_dpi()
            app.update()
            assert app.dpi == base and app._dpi_after is not None          # still dragging: waits
            shown["held"] = False
            wait_until(app, lambda: app.dpi != base, 2)
            assert app.dpi == base * 2
            # the final check runs once painting is back on
            wait_until(app, lambda: area[0] <= app.winfo_x() and area[1] <= app.winfo_y(), 2)
            app.update()
            need_w, need_h = app._needed_size()
            where = (f"window {app.winfo_x()},{app.winfo_y()} {app.winfo_width()}x{app.winfo_height()}, "
                     f"screen area {area}, needed {need_w}x{need_h}, {app.state()}")
            assert app.winfo_x() >= area[0] and app.winfo_x() + app.winfo_width() <= area[2] + 1, where
            assert app.winfo_y() >= area[1] and app.winfo_y() + app.winfo_height() <= area[3] + 1, where
            side = max(0, app.winfo_rootx() - app.winfo_x())               # window border (Windows: ~8-10 px)
            fw, fh = 2 * side, max(0, app.winfo_rooty() - app.winfo_y()) + side
            # big enough for its content, or filling the screen (within the border, whose size Windows reports
            # only roughly while the window is being moved)
            assert app.winfo_width() >= min(need_w, area[2] - area[0] - fw) - 24, where
            assert app.winfo_height() >= min(need_h, area[3] - area[1] - fh) - 60, where
        finally:
            app._on_close()


def test_window_partly_off_screen_is_moved_back(monkeypatch):
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    from rstools import theme
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        monkeypatch.setenv("TPT_COMPACT", "0")
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            area = theme.screen_area(app)
            w = min(1000, area[2] - area[0] - 40)
            # held from the start: the move can count as a move to another display, whose own check, run by the
            # update() below, moved the window back before it was looked at (GitHub's runner, 3.42.122)
            held = [True]
            monkeypatch.setattr(g.theme, "mouse_held", lambda: held[0])
            app.geometry(f"{w}x600+{area[0] - 150}+{area[1] + 10}")        # sticking out past the left edge
            app.update()
            app._keep_on_screen()                                           # being dragged: left where it is
            app.update()
            assert app.winfo_x() < area[0]
            held[0] = False
            app._keep_on_screen()
            wait_until(app, lambda: app.winfo_x() >= area[0], 2)
            assert app.winfo_x() >= area[0], (app.winfo_x(), area)
            assert app.winfo_x() + app.winfo_width() <= area[2] + 1
        finally:
            app._on_close()


# ------------------------------------------------------------------ 3.27: drops, local outputs, steady UI
class _Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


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
    a, b = _Var("a.xlsx"), _Var("b.xlsx")
    slots = [Slot(a, xlsx), Slot(b, xlsx, prefer=lambda p: True)]
    assert route_drop(["x.xlsx"], slots, slots[0]) == (1, []) and a.v == "x.xlsx" and b.v == "b.xlsx"
    assert route_drop(["y.xlsx"], slots) == (1, []) and b.v == "y.xlsx"              # its home box, replaced
    a.v = ""
    route_drop(["z.xlsx"], slots)
    assert a.v == "z.xlsx" and b.v == "y.xlsx"                                     # the empty box first
    route_drop([new, old], slots)
    assert (a.v, b.v) == (old, new)                                                # older file first
    placed, left = route_drop(["n.xml"], slots)
    assert placed == 0 and left == ["n.xml"]
    many = _Var("p1.pdf")
    route_drop(["p2.pdf"], [Slot(many, lambda p: p.endswith(".pdf"), multi=True)])
    assert many.v == "p1.pdf ; p2.pdf"                                             # a box of several adds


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


def test_idle_window_runs_no_fast_timers(monkeypatch):
    """Once started and idle, the window reads its queues about once a second (not several times a second on
    every tab), the window was built before being shown, and buttons have their icons before first shown."""
    import pytest
    pytest.importorskip("tkinter")
    import tkinter as tk
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        try:
            import cwn_compare.gui as g
            app = g.App()
        except tk.TclError:
            pytest.skip("no display")
        try:
            assert app.pump.parts and len(app.pump.parts) == 4                     # one pump for every tab
            for q, handle, _busy in app.pump.parts:                                 # start-up work read
                while not q.empty():
                    handle()
            app.pump.stop()
            app.pump._fast_until = 0
            app.pump._tick()
            assert app.pump._due - __import__("time").monotonic() > 0.5            # idle: the slow beat
            run = app.run_btn
            assert str(run.cget("image"))                                         # icon set before shown
            for tab in (app.stats_tab, app.tt_tab, app.live_tab):
                assert not hasattr(tab, "_poll_id")
            assert app.live_tab._watch_id is None                                  # nothing to watch yet
        finally:
            app._on_close(ask=False)


def test_every_tab_and_mode_fits_a_small_screen(tmp_path, monkeypatch):
    """On a 1366 x 768 laptop, with the window filling the screen, no tab or mode needs a scrollbar."""
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TPT_COMPACT", "1")
    from cwn_compare import gui
    from rstools.statspack import gui_tab as sg
    from rstools.timetable import gui_tab as tg
    # whatever the real screen (a CI runner's is often bigger, or has no fixed size), measure as on that laptop:
    # 1366 x 768 at 100% scaling, with the taskbar taking the bottom 72 pixels
    monkeypatch.setattr(tk.Misc, "winfo_screenwidth", lambda self: 1366)
    monkeypatch.setattr(tk.Misc, "winfo_screenheight", lambda self: 768)
    monkeypatch.setattr(gui.theme, "window_dpi", lambda root: 96)
    monkeypatch.setattr(gui.theme, "displays", lambda: [])
    monkeypatch.setattr(gui.theme, "screen_area", lambda root: (0, 0, 1366, 696))
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        assert app.dpi == 96 and gui.theme.COMPACT["on"]
        app.geometry("1366x696+0+0")
        app.update()
        over = []

        def sweep(idx, page, var, redraw, values):
            app.notebook.select(idx)
            app.update()
            for value in values:
                var.set(value)
                redraw()
                app.update()
                app.update()
                if page.body.winfo_reqheight() > page.canvas.winfo_height() + 1:
                    over.append((idx, value, page.body.winfo_reqheight(), page.canvas.winfo_height()))

        stock = app.notebook.nametowidget(app.notebook.tabs()[0])
        sweep(0, stock, app.mode, app._mode_changed, [m for m, _t in gui.STOCK_TASKS])
        sweep(1, app.stats_page, app.stats_tab.mode, app.stats_tab._mode_changed, list(sg.MODES))
        sweep(2, app.tt_page, app.tt_tab.mode, app.tt_tab._mode_changed, list(tg.MODE_TEXT) + [tg.S4, tg.ASSOC])
        app.notebook.select(3)
        app.update()
        if app.live_page.body.winfo_reqheight() > app.live_page.canvas.winfo_height() + 1:
            over.append((3, "live"))
        assert not over, over
    finally:
        app._on_close(ask=False)


def test_task_box_groups_headings_and_picks():
    """The grouped Task list: a heading line per group, tasks indented under it, a heading picks its group's first
    task, and every task shows its own line."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools.widgets import TaskBox
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        box = TaskBox(root, [("One", [("a", "Alpha"), ("b", "Beta")]), ("Two", [("c", "Gamma")])])
        values = list(box.cget("values"))
        assert values[0].strip("─ ") == "One" and values[1] == "   Alpha" and values[3].strip("─ ") == "Two"
        assert box.tasks == [("a", "Alpha"), ("b", "Beta"), ("c", "Gamma")]
        for mode, label in box.tasks:
            box.show(mode)
            assert box.picked() == mode and box.get().strip() == label
        box.set(values[3])                              # the heading of group Two
        assert box.picked() == "c"
        box.set(values[0])
        assert box.picked() == "a"
    finally:
        root.destroy()


def test_stats_tab_shows_its_task_and_numbers_its_frames_without_gaps(tmp_path, monkeypatch):
    """A fresh start shows a task in every Task box, and the Stats Pack frames run 1, 2, 3... whichever are shown."""
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    from rstools.statspack import gui_tab as sg
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        for tab in (app, app.stats_tab, app.tt_tab):
            assert tab.task_box.get().strip(), type(tab).__name__
        assert app.live_tab.mode_box.get().strip()
        st = app.stats_tab
        for mode in sg.MODES:
            st.mode.set(mode)
            st._mode_changed()
            app.update()
            frames = (st.in_frame, st.opt_frame, st.out_frame, st.sel_frame, st.run_frame)
            shown = [f for f in frames if f.winfo_manager()]
            numbers = [int(f.cget("text").split(".")[0]) for f in shown]
            assert numbers == list(range(1, len(shown) + 1)), (mode, [f.cget("text") for f in shown])
    finally:
        app._on_close(ask=False)


def test_settings_are_saved_even_when_the_live_window_place_cannot_be(tmp_path, monkeypatch):
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    saved = []
    monkeypatch.setattr(app.live_window, "_save_place", lambda: (_ for _ in ()).throw(RuntimeError("no place")))
    monkeypatch.setattr(app, "save_app_settings", lambda: saved.append(True))
    app._on_close()
    assert saved == [True]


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


def test_update_dialog_reports_a_new_version_and_an_error(tmp_path, monkeypatch):
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    from rstools import update_dialog, updater
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        newer = updater.Release("99.0.0", "v99.0.0", "Notes for the new version", "https://example.invalid/r",
                                "https://example.invalid/a", 1000, "sha256:abc")
        dlg = update_dialog.UpdateDialog(app, "1.0.0", "", release=newer)
        app.update()
        assert "99.0.0 is available" in dlg.head.cget("text")
        assert not dlg.install_btn.instate(["disabled"])
        assert "Notes for the new version" in dlg.notes.get("1.0", "end")
        dlg._error("The update check failed: offline")                       # an error keeps an offered update usable
        assert dlg.head.cget("text") == "Could not check for updates" and "offline" in dlg.sub.cget("text")
        assert not dlg.install_btn.instate(["disabled"])
        dlg.destroy()
        same = updater.Release("1.0.0", "v1.0.0", "", "https://example.invalid/r", "https://example.invalid/a", 1, "")
        dlg = update_dialog.UpdateDialog(app, "1.0.0", "", release=same)
        app.update()
        assert dlg.head.cget("text") == "You have the latest version" and dlg.install_btn.instate(["disabled"])
        assert "(No release notes.)" in dlg.notes.get("1.0", "end")
        dlg.destroy()
    finally:
        app._on_close(ask=False)


def test_rules_dialog_lists_sets_and_protects_the_built_in_one(tmp_path, monkeypatch):
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    from rstools import rules, rules_dialog
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        dlg = rules_dialog.RulesPanel(app, app)
        app.update()
        names = list(dlg.tree.get_children())
        assert rules.BUILT_IN_S4 in names
        dlg.tree.selection_set(rules.BUILT_IN_S4)
        dlg._buttons()
        assert dlg.del_btn.instate(["disabled"]) and not dlg.use_btn.instate(["disabled"])
        asked = []
        monkeypatch.setattr(rules_dialog.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
        dlg._remove()                                    # the built-in set cannot be removed, and is not asked about
        assert asked == [] and rules.BUILT_IN_S4 in dlg.tree.get_children()
        dlg._use()
        assert "is now the Section 4 rule set in use" in dlg.status.cget("text")
        dlg.destroy()
    finally:
        app._on_close(ask=False)


def test_display_is_decided_by_the_window_centre_and_rescales_are_limited():
    """Moving between displays: the display under the window's centre decides (a window across two displays is
    not taken for each in turn), and a rescale is never repeated in quick succession."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools import theme
    left = ((0, 0, 1920, 1040), 96)
    right = ((1920, 0, 3840, 1040), 192)
    assert theme.pick_display((100, 100), [left, right]) == left
    assert theme.pick_display((2500, 500), [left, right]) == right
    assert theme.pick_display((1919, 5), [left, right]) == left          # the edge pixel is still the left display
    assert theme.pick_display((4500, 500), [left, right]) == right       # off every display: the nearest one
    assert theme.pick_display((0, 0), []) is None

    now = [100.0]
    guard = theme.RescaleGuard(clock=lambda: now[0])
    assert guard.allow()                                                 # the first rescale
    guard.done()
    now[0] += 0.5
    assert not guard.allow()                                             # Windows still settling the window
    now[0] += 1.2
    assert guard.allow()                                                 # quiet time over
    guard.done()
    now[0] += 0.3
    guard.mouse(True)                                                    # a new drag: allowed again...
    assert not guard.allow()                                             # ...but never a third time in 3 seconds
    now[0] += 3.0
    assert guard.allow() and guard.refused == 2


def test_a_failed_rescale_is_logged_and_leaves_the_window_usable(tmp_path, monkeypatch):
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    from rstools import errorlog
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        written = []
        monkeypatch.setattr(errorlog, "write", lambda text: written.append(text))
        monkeypatch.setattr(app, "set_text_size", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        before = app.dpi
        app.dpi_changed(before * 2)
        assert written and "boom" in written[0]
        assert app.dpi == before and app.winfo_exists()                  # nothing half rescaled
        app.update()
    finally:
        app._on_close(ask=False)


def test_painting_is_held_on_the_client_window_and_always_switched_back(monkeypatch):
    """freeze_redraw (Windows): WM_SETREDRAW goes to the Tk client window, never the frame, and is switched back on
    (and the frame repainted) even when the rescale fails."""
    import sys
    import types
    import pytest
    pytest.importorskip("tkinter")
    from rstools import theme
    calls = []
    user32 = types.SimpleNamespace(
        SendMessageW=lambda hwnd, msg, w, l: calls.append(("send", hwnd, msg, w)),
        GetAncestor=lambda hwnd, flag: 999,
        RedrawWindow=lambda hwnd, *a: calls.append(("redraw", hwnd)))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(theme, "win", lambda: (user32, None, None))
    root = types.SimpleNamespace(winfo_id=lambda: 123)
    try:
        with theme.freeze_redraw(root):
            raise ValueError("rescale failed")
    except ValueError:
        pass
    assert calls == [("send", 123, 0x000B, 0), ("send", 123, 0x000B, 1), ("redraw", 999)]
    calls.clear()
    user32.RedrawWindow = lambda hwnd, _r, _g, flags: calls.append(("redraw", hwnd, flags))
    with theme.freeze_redraw(root, frame=False):    # a change of page: the contents only, not the title bar
        pass
    assert calls[-1] == ("redraw", 123, 0x1 | 0x4 | 0x80 | 0x100)
    calls.clear()                                   # a change of tool: the pages and the list only, with no erase
    pages, gone = types.SimpleNamespace(winfo_id=lambda: 7), types.SimpleNamespace(winfo_id=lambda: 1 / 0)
    import tkinter as tk

    def closed():
        raise tk.TclError("closed")
    gone.winfo_id = closed
    with theme.freeze_redraw(root, frame=False, repaint=(pages, gone)):
        pass
    assert calls == [("send", 123, 0x000B, 0), ("send", 123, 0x000B, 1), ("redraw", 7, 0x1 | 0x80 | 0x100)]


def test_recent_files_by_name_with_missing_files_marked():
    """Recent files are listed by name (or full path when chosen), with the folder added where two share a name,
    and files no longer there marked; typing matches the name or the path, and the full path goes in the box."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools.autocomplete import MISSING, matches, recent_choices
    paths = [r"C:\Plans\May26\CWN.xlsx", r"C:\Plans\Dec26\CWN.xlsx", r"D:\Old\gone.xml", r"C:\Plans\Unique.xlsx"]
    got = recent_choices(paths, False, lambda p: "gone" not in p)
    assert [c.label for c in got] == ["CWN.xlsx  -  May26", "CWN.xlsx  -  Dec26", "gone.xml" + MISSING,
                                      "Unique.xlsx"]
    assert [str(c) for c in got] == paths and [c.missing for c in got] == [False, False, True, False]
    assert [c.label for c in recent_choices(paths[:1], True, lambda p: True)] == [paths[0]]
    assert matches("uni", got) == [paths[3]] and matches("dec26", got) == [paths[1]]
    assert matches("C:\\Plans\\May", got) == [paths[0]]


def test_a_tip_waits_for_the_mouse_to_be_on_its_widget(monkeypatch):
    """A window opened over a button hides the mouse leaving it, so its Enter can come again when the window closes
    with the mouse elsewhere: the tip is then not shown (audit 2: it stayed on screen). Tab still shows it."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools import widgets
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        label = tk.Label(root, text="x")
        label.pack()
        root.update()
        tip = widgets.Tooltip(label, "help")
        over = [False]
        monkeypatch.setattr(tip, "_pointer_over", lambda: over[0])
        tip._schedule()
        tip._timed()
        assert tip.tip is None
        over[0] = True
        tip._schedule()
        tip._timed()
        assert tip.tip is not None
        tip.hide()
        over[0] = False
        tip._schedule(by_key=True)
        tip._timed()
        assert tip.tip is not None
        tip.hide()
        assert not widgets._WAITING_TIPS
    finally:
        root.destroy()


def test_tick_boxes_are_solid_and_wide_controls_fill_in_few_pieces():
    """Drawing speed on Windows: tick boxes and radio buttons are drawn on their own background colour, so Tk does
    not blend their see-through edges pixel by pixel; the wide controls' images have a wide middle, so a box or a
    card is filled with a few copies of it, not hundreds."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools import theme
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.ui_scale = 1.0
        theme.apply(root, "dark")
        for name, img in root._indicator_images.items():
            w, h = img.width(), img.height()
            alphas = {int(root.tk.splitlist(img.tk.call(img.name, "get", x, y, "-withalpha"))[3])
                      for x in range(w) for y in range(h)}
            assert alphas == {255}, name
        images = root._control_images
        for name in ("btn", "field", "card_body", "ptrough"):
            assert images[name].width() >= theme._WIDE, name
        assert images["card_body"].height() >= theme._WIDE
    finally:
        root.destroy()


def test_the_focus_outline_restyles_only_the_control_reached_with_tab():
    """The focus outline shows on a control reached with Tab and goes on a click, as Windows draws it. Only that
    control is restyled: a change to the shared layouts made Tk restyle every control in the window (about 0.1 s
    each time) and the outline's room moved every control by 2 pixels."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools import theme
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.ui_scale = 1.0
        theme.apply(root, "light")
        theme.watch_focus_cues(root)
        style = ttk.Style(root)
        assert "('Button.focus'" in str(style.layout("Kbd.TButton"))           # the outline drawn
        assert "('TPT.gap.Button.focus'" in str(style.layout("TButton"))       # its room left blank
        controls = [ttk.Button(root, text="a"), ttk.Checkbutton(root, text="b"),
                    ttk.Radiobutton(root, text="c", style="Rail.TRadiobutton"), ttk.Button(root, text="Run",
                                                                                         style="Run.TButton")]
        for c in controls:
            c.pack()
        root.update()
        sizes = [(c.winfo_reqwidth(), c.winfo_reqheight()) for c in controls]
        restyled = []
        root.bind_class("TButton", "<<ThemeChanged>>", lambda e: restyled.append(e.widget), add="+")
        for c in controls:
            c.event_generate("<<TraverseIn>>")                    # Tab brought focus here
            root.update()
            assert str(c.cget("style")).startswith(theme.KEYBOARD) and theme.base_style(c) == (
                str(c.cget("style"))[len(theme.KEYBOARD):])
            assert all(str(o.cget("style"))[:4] != theme.KEYBOARD for o in controls if o is not c)
        assert theme.base_style(controls[3]) == "Run.TButton"
        root.event_generate("<ButtonPress-1>", x=1, y=1)           # a click: the outline goes
        root.update()
        assert [str(c.cget("style")) for c in controls] == ["", "", "Rail.TRadiobutton", "Run.TButton"]
        assert [(c.winfo_reqwidth(), c.winfo_reqheight()) for c in controls] == sizes
        assert not restyled
        text = tk.Text(root)                                        # not a ttk control: left alone
        text.event_generate("<<TraverseIn>>")
        assert "_keyboard_widget" not in root.__dict__
    finally:
        root.destroy()


def test_tooltips_share_one_set_of_bindings():
    """A tooltip binds nothing on its widget (over 500 tips once made 7 Tcl commands each at start-up): its events
    come through one bind tag, bound once, and a tip is forgotten with its widget."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools import widgets
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        labels = [tk.Label(root, text=str(i)) for i in range(3)]
        for label in labels:
            label.pack()
        root.update()
        tips = [widgets.Tooltip(labels[0], "help")]           # the first makes the tag's bindings
        before = len(root.tk.call("info", "commands"))
        tips += [widgets.Tooltip(label, "help") for label in labels[1:]]
        assert len(root.tk.call("info", "commands")) == before                    # the others make none
        assert all(label.bind() == () for label in labels)
        assert labels[1].bindtags()[:2] == (str(labels[1]), widgets.TIP_TAG)
        seen = []
        tips[1]._schedule = lambda _e=None, by_key=False: seen.append("enter")        # type: ignore[method-assign]
        tips[1].hide = lambda _e=None: seen.append("hide")                            # type: ignore[method-assign]
        labels[1].event_generate("<Enter>")
        labels[1].event_generate("<Leave>")
        assert seen == ["enter", "hide"]
        labels[1].destroy()
        assert seen == ["enter", "hide", "hide"] and str(labels[1]) not in root.__dict__["_tpt_tips"]
    finally:
        root.destroy()


def test_no_tip_over_an_open_drop_down_list():
    """A tooltip is hidden when a drop-down list opens and none is shown until it closes."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools import widgets
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        label = tk.Label(root, text="x")
        label.pack()
        root.update()
        tip = widgets.Tooltip(label, "help")
        tip.show()
        assert tip.tip is not None
        widgets.popup_opened("popup")
        assert tip.tip is None and widgets.popup_open()
        tip.show()
        assert tip.tip is None
        widgets.popup_closed("popup")
        tip.show()
        assert tip.tip is not None
        tip.hide()
    finally:
        widgets.popup_closed("popup")
        root.destroy()


def test_a_combobox_list_hides_tips_without_being_made_up_front():
    """Every combobox's own list tells the tooltips when it opens and closes, and no list is made before it is
    first opened (one class binding, not one list per box at start-up)."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools import widgets
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        boxes = [ttk.Combobox(root, values=("a", "b")) for _ in range(3)]
        for box in boxes:
            box.pack()
            widgets.guard_popdown(box)
        root.update()
        assert not any(root.tk.call("winfo", "exists", f"{b}.popdown") for b in boxes)
        assert "MapPopdown" in root.bind_class("ComboboxPopdown", "<Map>")        # Tk's own binding is kept
        assert "UnmapPopdown" in root.bind_class("ComboboxPopdown", "<Unmap>")
        path = root.tk.call("ttk::combobox::PopdownWindow", boxes[1])
        root.tk.call("event", "generate", path, "<Map>")
        assert widgets.popup_open() and str(path) in widgets._OPEN_POPUPS
        root.tk.call("event", "generate", path, "<Unmap>")
        assert not widgets.popup_open()
    finally:
        widgets._OPEN_POPUPS.clear()
        root.destroy()


def test_long_recent_file_paths_keep_the_drive_last_folders_and_file_name():
    """A path too long for the recent-files list loses folders after the drive first; the file name stays."""
    shorten_path = naming.shorten_path
    p = r"C:\Users\Someone\Downloads\Workings\victoria_workings.xlsx"
    assert shorten_path(p, lambda t: True) == p
    assert shorten_path(p, lambda t: len(t) <= 48) == r"C:\...\Downloads\Workings\victoria_workings.xlsx"
    assert shorten_path(p, lambda t: len(t) <= 30) == r"C:\...\victoria_workings.xlsx"
    assert shorten_path(p, lambda t: len(t) <= 10) == "victoria_workings.xlsx"
    assert shorten_path("/home/a/b/c.xlsx", lambda t: len(t) <= 14) == "/...\\b/c.xlsx".replace("\\", "/")


@pytest.mark.focus
def test_file_box_arrow_lists_whole_recent_paths():
    """The drop-down arrow of a file box opens the recent files, wide enough for their whole paths; a second
    click closes it, and taking a row puts the whole path in the box."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools.autocomplete import Suggest
    paths = ["C:\\Users\\Someone\\Downloads\\" + "a" * 60 + ".xlsx", "C:\\Data\\b.xlsx"]
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        picked = []
        box = ttk.Combobox(root, width=15)
        box.pack(padx=20, pady=20)
        s = Suggest(box, lambda: paths, picked.append, paths=True)
        root.update()
        w, h = box.winfo_width(), box.winfo_height()
        if "downarrow" not in str(box.identify(w - 5, h // 2)):
            pytest.skip("this theme's combobox has no separate arrow element")
        box.event_generate("<ButtonPress-1>", x=w - 5, y=h // 2)
        root.update()
        assert s.shown and s.popup.winfo_width() > w and list(s.box.get(0, "end"))[1] == paths[1]
        box.focus_force()
        root.update()
        box.event_generate("<Down>")
        box.event_generate("<Return>")
        root.update()
        assert picked == [paths[0]] and box.get() == paths[0] and not s.shown
        box.event_generate("<ButtonPress-1>", x=w - 5, y=h // 2)
        root.update()
        box.event_generate("<ButtonPress-1>", x=w - 5, y=h // 2)
        root.update()
        assert not s.shown
    finally:
        root.destroy()


def test_table_editor_rows_are_checked_and_kept_as_text(tmp_path):
    """Number columns must hold numbers; every value is cleaned of control characters and a formula-like value
    stays text in the CSV (the readers read every cell as text)."""
    import pytest
    pytest.importorskip("tkinter")
    from rstools.table_editor import Column, problems, read_csv, to_csv, write_csv
    cols = [Column("Class Name"), Column("Vehicles per Unit", number=True)]
    assert problems(cols, [{"Class Name": "377/1", "Vehicles per Unit": "4"}, {"Vehicles per Unit": ""}]) == []
    assert problems(cols, [{"Class Name": "x", "Vehicles per Unit": "four"}]) == [
        "Row 1, Vehicles per Unit: 'four' is not a number."]
    text = to_csv(cols, [{"Class Name": "=CMD|'/c calc'!A1\x07", "Vehicles per Unit": "4"}, {}])
    assert text.splitlines() == ["Class Name,Vehicles per Unit", "'=CMD|'/c calc'!A1,4"]   # Excel shows text
    p = str(tmp_path / "fleet.csv")
    assert write_csv(p, cols, [{"Class Name": "700/0", "Vehicles per Unit": "8"},
                               {"Class Name": "=CMD|'/c calc'!A1", "Vehicles per Unit": "-5"}])
    assert read_csv(p) == [{"Class Name": "700/0", "Vehicles per Unit": "8"},
                           {"Class Name": "=CMD|'/c calc'!A1", "Vehicles per Unit": "-5"}]   # read back as typed


def test_file_limits_page_saves_only_changed_positive_limits(tmp_path, monkeypatch):
    import json
    import pytest
    pytest.importorskip("tkinter")
    from rstools import limits
    from rstools.settings_dialog import parse_limit, save_limits
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert parse_limit("XML_MAX_BYTES", "8192") == 8 * 1024 ** 3 and parse_limit("PDF_MAX_PAGES", "500") == 500
    assert parse_limit("PDF_MAX_PAGES", "-1") is None and parse_limit("PDF_MAX_PAGES", "lots") is None
    values = dict(limits.DEFAULTS, PDF_MAX_PAGES=500)
    assert save_limits(values)
    from rstools.branding import settings_dir
    path = os.path.join(settings_dir(), limits.FILE_NAME)
    assert json.loads(Path(path).read_text()) == {"PDF_MAX_PAGES": 500}
    assert save_limits(dict(limits.DEFAULTS)) and not os.path.exists(path)
    limits.reload()


def test_settings_window_opens_every_page(tmp_path, monkeypatch):
    """Every page of the Settings window opens (fleet, depots and corridors as tables) and closes."""
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from cwn_compare import gui
    from rstools import settings_dialog
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app.withdraw()
        win = app.open_settings()
        from rstools import icons
        chosen = str(icons.image(win, "chosen", "nav_mark"))
        assert win.nav.get_children() == settings_dialog.PAGES                 # the page list, in order
        for page in settings_dialog.PAGES:
            win.show(page)
            app.update()
            assert win.current == page
            assert [p for p in settings_dialog.PAGES if chosen in win.nav.item(p, "image")] == [page]
        limits_page = win.pages["File limits"]                                 # its rows scroll: Save stays in
        from rstools.theme import px                                           # a window of the first size
        assert limits_page.winfo_reqheight() < px(win, 560)
        win.nav.selection_set("Depots")                                        # a click on the list
        app.update()
        assert win.current == "Depots"
        ed = win.pages["Fleet data"].editor
        assert ed.rows and "Class Name" in [c.name for c in ed.columns]
        assert win.pages["Berthing locations"].editor.rows                     # the built-in SNGX berths
        win.show("Berthing locations", operator="TLGN")
        assert win.pages["Berthing locations"].editor.rows == []               # TLGN: no set yet
        assert settings_dialog.open_settings(app, "Rules") is win
        win.close()
    finally:
        app._on_close(ask=False)


def test_sliders_can_be_seen_and_a_click_jumps_there(tk_root):
    """Sliders have an accent-coloured grip in every mode (it was the window colour, near invisible in dark mode),
    and a click on the bar moves straight there (Tk's own click crept one step at a time: one second on the track
    map's 30-hour slider)."""
    from tkinter import ttk
    from rstools import theme
    from rstools.widgets import jump_on_click
    for mode in ("light", "dark", "contrast"):
        theme.apply(tk_root, mode)
        style = ttk.Style(tk_root)
        assert style.lookup("TScale", "background") == theme.PALETTES[mode]["accent"]
        assert style.lookup("TScale", "troughcolor") == theme.PALETTES[mode]["trough"]
    tk_root.deiconify()
    scale = ttk.Scale(tk_root, from_=0, to=30 * 3600, orient="horizontal", length=300)
    scale.pack()
    moved = []
    scale.configure(command=lambda v: moved.append(float(v)))
    jump_on_click(scale)
    tk_root.update()
    scale.event_generate("<Button-1>", x=225, y=scale.winfo_height() // 2)
    scale.event_generate("<ButtonRelease-1>", x=225, y=scale.winfo_height() // 2)
    tk_root.update()
    assert 0.65 < scale.get() / (30 * 3600) < 0.85 and moved            # about three quarters along, not 1 s


def test_load_and_run_runs_a_station_book_or_berthing_preset_with_leftover_days(app, tmp_path, monkeypatch):
    """Saved settings > Load and run: a Station Book or berthing preset saved with days still ticked from an
    earlier comparison runs (only the CWN comparisons wait for the CWNs' days to be read)."""
    xml = tmp_path / "t.xml"
    xml.write_text("<x/>", encoding="utf-8")
    ran = []
    monkeypatch.setattr(type(app), "run", lambda self: ran.append(True))
    app.opts.saved["k"] = {"tab": 0, "name": "k", "state": {"mode": "station", "original": str(xml), "days": [1, 2]}}
    app._load_saved("k", True)
    assert wait_until(app, lambda: ran == [True], 3)
    assert not app._run_when_days_known
    assert app.get_state()["days"] == [] and app._pending_days is None      # saved again without them


def test_emptying_the_station_book_xml_box_forgets_the_last_xml(app):
    """The station list and note of the XML chosen before go when the box is emptied."""
    app.mode.set("station")
    app.update()
    app._book_stations = ["Brighton", "Hove"]
    app.book_station_box.configure(values=app._book_stations)
    app.book_note.configure(text="2 stations in the XML.")
    app.util.set("C:/nowhere/old.xml")
    app.util.set("")
    assert app._book_stations == [] and app.book_note.cget("text") == ""
    assert not app.book_station_box.cget("values")
