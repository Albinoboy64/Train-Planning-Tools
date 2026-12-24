"""Safety fixes found in the 3.36 review: write probes, formula text from older Excel files, the hidden
comparison data, update downloads, temporary files and settings copies (synthetic data only)."""
from pathlib import Path
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rstools import branding, fsutil, limits


def test_the_write_probe_never_touches_an_existing_file(tmp_path):
    keep = tmp_path / f"~write{os.getpid()}.tmp"          # the name the old probe used
    keep.write_text("someone else's file")
    assert branding._writable(str(tmp_path))
    assert keep.read_text() == "someone else's file"
    assert sorted(os.listdir(tmp_path)) == [keep.name]      # the probe itself is gone


def test_text_from_an_old_excel_file_stays_text(tmp_path):
    import openpyxl
    from cwn_compare.loader import _put
    wb = openpyxl.Workbook()
    ws = wb.active
    cell = _put(ws, 1, 1, "=HYPERLINK(\"http://x\")")
    _put(ws, 1, 2, "a\x01b")
    assert cell.data_type == "s"
    out = tmp_path / "o.xlsx"
    wb.save(out)
    back = openpyxl.load_workbook(out).active
    assert back["A1"].data_type == "s" and back["A1"].value.startswith("=HYPERLINK")
    assert back["B1"].value == "ab"


def test_hidden_comparison_data_has_a_size_cap(tmp_path, monkeypatch):
    import openpyxl
    from cwn_compare import meta
    wb = openpyxl.Workbook()
    meta.write_meta(wb, {"x": "y" * 5000})
    path = tmp_path / "c.xlsx"
    wb.save(path)
    assert meta.read_meta_file(str(path)) == {"x": "y" * 5000}
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "META_MAX_BYTES": 1000})
    assert meta.read_meta_file(str(path)) is None             # would unpack to more than the cap


def test_temporary_names_are_random_and_short(tmp_path):
    names = {os.path.basename(fsutil.temp_path(str(tmp_path / "x.xlsx"))) for _ in range(50)}
    assert len(names) == 50 and all(n.startswith("~tpt") and len(n) <= 20 for n in names)


def test_a_settings_copy_is_complete_or_not_made(tmp_path):
    src = tmp_path / "src.csv"
    src.write_text("A,B\n1,2\n", encoding="utf-8")
    dest = tmp_path / "data" / "mine.csv"
    assert fsutil.copy_default(str(src), str(dest))
    assert dest.read_text(encoding="utf-8-sig") == "A,B\n1,2\n"
    assert [n for n in os.listdir(dest.parent) if n.startswith("~tpt")] == []
    assert not fsutil.copy_default(str(tmp_path / "missing.csv"), str(tmp_path / "data" / "x.csv"))


def test_a_saved_file_is_on_the_disk_before_it_takes_its_name(tmp_path, monkeypatch):
    """Every save (replacing a file, a new output, a zip written part by part) flushes the finished temporary file
    to the disk before it is renamed, so a power cut just after a save cannot leave a damaged file in its place."""
    from rstools.zipw import write_zip
    flushed = []
    real = os.fsync

    def fsync(fd):
        flushed.append(fd)
        real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    for name, save in (("a.txt", fsutil.atomic_path), ("b.txt", fsutil.atomic_new_path)):
        target = tmp_path / name
        with save(str(target)) as tmp:
            Path(tmp).write_text("done", encoding="utf-8")
            before = len(flushed)
        assert len(flushed) == before + 1 and target.read_text(encoding="utf-8") == "done"
    write_zip(str(tmp_path / "c.zip"), [("x.txt", b"hello")])
    assert len(flushed) == 3 and (tmp_path / "c.zip").exists()
    assert not [p for p in tmp_path.iterdir() if p.name not in ("a.txt", "b.txt", "c.zip")]   # no temp left
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("not supported")))
    with fsutil.atomic_path(str(tmp_path / "d.txt")) as tmp:          # a drive that cannot flush: saved anyway
        Path(tmp).write_text("ok", encoding="utf-8")
    assert (tmp_path / "d.txt").read_text(encoding="utf-8") == "ok"


def test_too_large_settings_lists_are_not_read(tmp_path, monkeypatch):
    from rstools.statspack import fleet
    big = tmp_path / "fleet.csv"
    big.write_text("Class,Operator\n" + "377,GTR\n" * 50)
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "SETTINGS_CSV_MAX_BYTES": 100})
    assert fleet._read_csv(str(big)) == ([], [])


def test_update_page_and_file_names_are_safe(tmp_path, monkeypatch):
    from rstools import updater
    assert updater._safe_page("javascript:alert(1)") == updater.RELEASES_PAGE
    assert updater._safe_page("https://github.com/x/y/releases/tag/v1") == "https://github.com/x/y/releases/tag/v1"
    monkeypatch.setattr(updater, "running_exe", lambda: None)
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: str(tmp_path))
    rel = updater.Release("..\\..\\evil", "", "", "", "", 0, "")
    first = updater.download_target(rel)
    assert os.path.dirname(first) == str(tmp_path) and ".." not in os.path.basename(first)
    Path(first).write_bytes(b"")
    assert updater.download_target(rel) != first             # an earlier download is never overwritten
    assert updater.signature_state(first) == "none"           # an empty file is not a signed program


def test_a_download_larger_than_expected_is_refused(tmp_path, monkeypatch):
    import io
    from rstools import updater

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Opener:
        def open(self, *a, **k): return Resp(b"MZ" + b"0" * 5000)
    import urllib.request
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener())
    rel = updater.Release("9", "v9", "", "", "https://api.github.com/x", 100, "sha256:" + "0" * 64)
    with pytest.raises(updater.UpdateError, match="larger than expected"):
        updater.download(rel, str(tmp_path / "new.exe"))
    assert os.listdir(tmp_path) == []


# --------------------------------------------------------------------------- shared helpers (3.36 clean-up)
def test_shared_helpers():
    import xml.etree.ElementTree as ET
    from rstools import attune_xml, clock, naming
    assert attune_xml.location(ET.fromstring('<location tiploc=" " longDesc="X"/>')) is None
    assert attune_xml.location(ET.fromstring('<location tiploc="VICT" shortDesc="Vic"/>')) == ("VICT", "Vic")
    assert attune_xml.plan_type({"planType": "L", "provisional": "true"}) == "D"
    assert attune_xml.secs("25:01") == 90060 and attune_xml.secs("x") is None
    assert clock.clock(90060, "+") == "01+01" and clock.clock(None) == "" and clock.hhmm(1445) == "0005"
    assert naming.output_stem('a/b:c.xlsx') == "a-b-c" and naming.output_stem("") == ""


def test_the_file_cache_keeps_unchanged_files_and_is_bounded(tmp_path):
    from rstools import filecache
    filecache.clear()
    reads = []

    def reader(path):
        reads.append(path)
        return Path(path).read_text()
    paths = []
    for i in range(filecache.SIZE + 2):
        p = tmp_path / f"f{i}.txt"
        p.write_text(str(i))
        paths.append(str(p))
    assert filecache.remember(reader, paths[0]) == "0"
    assert filecache.remember(reader, paths[0]) == "0" and len(reads) == 1
    for p in paths[1:]:
        filecache.remember(reader, p)
    filecache.remember(reader, paths[0])                     # pushed out by the newer ones: read again
    assert reads.count(paths[0]) == 2 and len(filecache._STORE) == filecache.SIZE


def test_the_file_cache_is_bounded_by_the_size_of_its_files(tmp_path, monkeypatch):
    """IMP-19: results are kept only for as many bytes of files as WEIGHT allows (oldest dropped first), however
    few they are; the newest is kept even if its file alone is larger."""
    from rstools import filecache
    filecache.clear()
    monkeypatch.setattr(filecache, "WEIGHT", 1000)
    reads = []

    def reader(path):
        reads.append(os.path.basename(path))
        return len(Path(path).read_bytes())
    for name, size in (("a", 400), ("b", 400), ("c", 400), ("big", 5000)):
        (tmp_path / name).write_bytes(b"x" * size)
    for name in ("a", "b"):
        filecache.remember(reader, str(tmp_path / name))
    assert len(filecache._STORE) == 2                            # 800 bytes: both kept
    filecache.remember(reader, str(tmp_path / "c"))              # 1,200 bytes: the oldest goes
    assert len(filecache._STORE) == 2
    filecache.remember(reader, str(tmp_path / "b"))
    filecache.remember(reader, str(tmp_path / "a"))
    assert reads == ["a", "b", "c", "a"]                         # b still kept, a read again
    filecache.remember(reader, str(tmp_path / "big"))            # larger than WEIGHT alone: kept, all others go
    assert len(filecache._STORE) == 1
    filecache.remember(reader, str(tmp_path / "big"))
    assert reads.count("big") == 1
    filecache.clear()


def test_save_failures_become_one_plain_message(tmp_path):
    class Problem(Exception):
        pass

    def locked():
        raise PermissionError(13, "denied")
    with pytest.raises(Problem, match="open in Excel"):
        fsutil.save_output(locked, str(tmp_path / "x.xlsx"), Problem)


# --------------------------------------------------------------------------- command-line options checked up front
@pytest.mark.parametrize("cmd, argv, msg", [
    ("compare", ["--original", "a.xlsx", "--updated", "b.xlsx", "--colour", "yellowish"], "is not a colour"),
    ("compare", ["--original", "a.xlsx", "--updated", "b.xlsx", "--acwn", "--highlight-only"], "together"),
    ("compare", ["--original", "a.xlsx", "--updated", "b.xlsx", "--exclude", "PLATFORM,NOPE"], "NOPE"),
    ("berthing", ["--compare", "a.xlsx", "b.xlsx", "--layout", "c.xlsx"], "--layout"),
    ("berthing", ["--xml", "a.xml", "--updated", "b.xml"], "--updated"),
    ("statspack", ["--old-pack", "a.xlsx", "--new-pack", "b.xlsx", "--xml", "c.xml"], "--xml"),
    ("statspack", ["--xml", "a.xml", "--trent", "t.docx", "--per-day"], "--per-day"),
    ("stationbook", ["--xml", "a.xml", "--station", "A; B", "--name", "x"], "one station"),
])
def test_ignored_option_combinations_are_refused(cmd, argv, msg, capsys, tmp_path):
    import TrainPlanningTools as T
    with pytest.raises(SystemExit):
        T.main(([] if cmd == "compare" else [cmd]) + argv + ["--out", str(tmp_path)])
    assert msg in capsys.readouterr().err


# --------------------------------------------------------------------------- stopping a run
def test_a_stopped_run_ends_at_its_next_step():
    import threading
    from rstools.cancel import Cancelled, StopQueue
    q = StopQueue()
    q.put(("log", "before"))
    q.stop()
    q.put(("done", "the window may still post its own messages"))
    seen = []

    def worker():
        try:
            q.put(("log", "step 2"))
            seen.append("carried on")
        except Cancelled:
            seen.append("stopped")
    t = threading.Thread(target=worker)
    t.start()
    t.join()
    items = [q.get_nowait() for _ in range(q.qsize())]
    assert seen == ["stopped"] and items[-1] == ("stopped",) and ("log", "step 2") not in items
    q.reset()
    assert not q.stopping


def test_a_run_stopped_while_saving_saves_nothing_and_one_stopped_after_says_what_it_saved(tmp_path):
    """Stop pressed while an output is written: it never takes its name (the window's 'nothing was saved' is
    true). Stop pressed after an output took its name: the run's next report ends it and says the file was saved."""
    import threading
    from rstools import fsutil
    from rstools.cancel import Cancelled, StopQueue
    q = StopQueue()
    seen = []

    def save(name: str, stop_while_writing: bool) -> None:
        q.put(("log", "writing " + name))
        try:
            with fsutil.atomic_new_path(str(tmp_path / name)) as tmp:
                with open(tmp, "w") as fh:
                    fh.write("x")
                if stop_while_writing:
                    q.stop()
            q.put(("log", "saved " + name))
        except Cancelled:
            seen.append(name)

    def worker(name: str, stop_while_writing: bool) -> None:
        t = threading.Thread(target=save, args=(name, stop_while_writing))
        t.start()
        t.join()

    worker("a.xlsx", True)
    items = [q.get_nowait() for _ in range(q.qsize())]
    assert seen == ["a.xlsx"] and not (tmp_path / "a.xlsx").exists() and items[-1] == ("stopped",)
    assert [p.name for p in tmp_path.iterdir()] == []              # (no temporary file left either)
    q.reset()

    def saved_then_stopped() -> None:
        q.put(("log", "a new run"))
        with fsutil.atomic_new_path(str(tmp_path / "b.xlsx")) as tmp:
            with open(tmp, "w") as fh:
                fh.write("x")
        q.stop()
        try:
            q.put(("log", "saved b"))
        except Cancelled:
            seen.append("b.xlsx")
    t = threading.Thread(target=saved_then_stopped)
    t.start()
    t.join()
    items = [q.get_nowait() for _ in range(q.qsize())]
    assert (tmp_path / "b.xlsx").exists() and items[-1] == ("stopped", [str(tmp_path / "b.xlsx")])
    from rstools.run_texts import stopped
    assert stopped(items[-1][1]) == "Stopped: 1 file was saved before the stop" and stopped() == stopped([])


def test_left_out_categories_are_not_counted_as_changes(tmp_path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_compare as tc
    from cwn_compare import engine
    from cwn_compare.options import Options
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, *tc._upd_rows())
    opts = Options(original=a, updated=b, output_dir=str(tmp_path), output_name="x")
    for k in ("PLATFORM", "STOCK"):
        opts.categories[k] = {"cwn": False, "show_old": False, "report": False}
    lines = []
    res = engine.run(opts, log=lines.append)
    import openpyxl
    listed = list(openpyxl.load_workbook(res["report"])["All Changes"].iter_rows(min_row=2, values_only=True))
    assert res["changes"] == len(listed) == 5
    assert any("2 left out, as asked" in m for m in lines)


def test_a_vpt_is_refused_for_a_timetable_check_with_the_reason(tmp_path):
    from rstools.timetable.engine import read_attune_print
    from rstools.timetable.prints import PrintError
    p = tmp_path / "plan.vpt"
    p.write_text("x")
    with pytest.raises(PrintError, match="no public times"):
        read_attune_print(str(p))


def test_short_sections_share_a_page_and_empty_wide_tables_are_not_split(tmp_path):
    import zipfile
    import pypdf
    from rstools.docexport import Section, split_wide, write_docx, write_pdf
    secs = [Section(f"Table {i}", ["A", "B"], [["1", "2"]]) for i in range(6)]
    write_pdf(str(tmp_path / "s.pdf"), "T", secs)
    assert len(pypdf.PdfReader(str(tmp_path / "s.pdf")).pages) == 1
    write_docx(str(tmp_path / "s.docx"), "T", secs)
    assert "pageBreakBefore" not in zipfile.ZipFile(tmp_path / "s.docx").read("word/document.xml").decode()
    wide = Section("Clashes", [f"H{i}" for i in range(30)], [["None identified"]])
    assert len(split_wide(wide)) == 1
    assert len(split_wide(Section("Full", [f"H{i}" for i in range(30)], [[str(i) for i in range(30)]]))) == 2


@pytest.mark.parametrize("cmd", ["compare", "statspack", "reorder", "berthing"])
def test_a_missing_out_folder_is_refused_not_sent_to_downloads(cmd, capsys, tmp_path):
    import TrainPlanningTools as T
    first = {"compare": ["--original", "a.xlsx", "--updated", "b.xlsx"], "statspack": ["--xml", "a.xml", "--trent",
             "t.docx"], "reorder": ["reorder", "a.xlsx"], "berthing": ["berthing", "--xml", "a.xml"]}[cmd]
    argv = ([cmd] if cmd == "statspack" else []) + first + ["--out", str(tmp_path / "typo")]
    with pytest.raises(SystemExit) as exc:
        T.main(argv)
    assert exc.value.code == 2 and "could not be found" in capsys.readouterr().err


def test_reorder_on_a_damaged_file_gives_an_error_line_not_a_traceback(capsys, tmp_path):
    import TrainPlanningTools as T
    bad = tmp_path / "not a cwn.xlsx"
    bad.write_bytes(b"this is not a workbook")
    with pytest.raises(SystemExit) as exc:
        T.main(["reorder", str(bad), "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert exc.value.code == 1 and "\nError: " in out and "Traceback" not in out


def test_batch_with_a_missing_or_repeated_folder_says_so(capsys, tmp_path):
    import TrainPlanningTools as T
    for argv, says in ((["--original-folder", str(tmp_path / "nope"), "--updated", str(tmp_path)],
                        "could not be found"),
                       (["--original-folder", str(tmp_path), "--updated", str(tmp_path)], "the same folder")):
        with pytest.raises(SystemExit) as exc:
            T.main(argv)
        assert exc.value.code == 2 and says in capsys.readouterr().err     # a usage error, before anything is read


@pytest.mark.parametrize("argv, msg", [
    (["--old-pack", "a.xlsx", "--new-pack", "b.xlsx", "--days", "MO"], "--days"),
    (["--old-pack", "a.xlsx", "--new-pack", "b.xlsx", "--fleets", "377"], "--operators and --fleets"),
    (["--xml", "a.xml", "--trent", "t.docx", "--unit-reports", "washes", "--output", "totals"], "--output"),
    (["--xml", "a.xml", "--trent", "t.docx", "--mileage-period", "timetable", "--days", "MO"], "--days"),
    (["--old-xml", "a.xml", "--old-trent", "t.docx", "--xml", "a.xml", "--trent", "t.docx", "--flag-miles", "-5"],
     "--flag-miles"),
])
def test_statspack_options_that_would_be_ignored_are_refused(argv, msg, capsys, tmp_path):
    import TrainPlanningTools as T
    with pytest.raises(SystemExit) as exc:
        T.main(["statspack"] + argv + ["--out", str(tmp_path)])
    assert exc.value.code == 2 and msg in capsys.readouterr().err



@pytest.mark.parametrize("argv, msg", [
    (["cwn-build", "{xml}", "--week", "2026-13-01"], "is not a date"),
    (["cwn-build", "{xml}", "--week", "2026-12-15"], "must be a Monday"),
    (["statspack", "--xml", "{xml}", "--trent", "{xml}", "--mileage-period", "month", "--month", "Smarch"],
     "is not a month"),
    (["statspack", "--xml", "{xml}", "--trent", "{xml}", "--mileage-period", "custom", "--period-from", "2027-02-30",
      "--period-to", "2027-03-01"], "is not a date"),
    (["statspack", "--xml", "{xml}", "--trent", "{xml}", "--mileage-period", "custom", "--period-from", "2027-03-02",
      "--period-to", "2027-03-01"], "before --period-from"),
])
def test_audit5_week_month_and_dates_are_refused_before_any_file_is_read(argv, msg, capsys, tmp_path, monkeypatch):
    """PK-9: a wrong --week, --month or --period-* reached the engines only after the XML was read (exit 1)."""
    import TrainPlanningTools as T
    xml = tmp_path / "plan.xml"
    xml.write_text("not read")
    import cwn_compare.fromxml as fromxml
    monkeypatch.setattr(fromxml, "create_cwn", lambda *a, **k: pytest.fail("the XML was read"))
    with pytest.raises(SystemExit) as exc:
        T.main([x.format(xml=xml) for x in argv] + ["--out", str(tmp_path)])
    assert exc.value.code == 2 and msg in capsys.readouterr().err

def test_a_settings_file_that_cannot_be_read_is_kept_aside_and_odd_encodings_are_read(tmp_path):
    """H5: a damaged settings.json gave the defaults, which the next save wrote over it; a byte order mark or UTF-16
    (as Notepad can save) was 'damaged' too; deep nesting raised RecursionError; Recent outputs were not cut."""
    import json

    from cwn_compare.options import Options
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"theme": "dark"}).encode())
    assert Options.load(str(path)).theme == "dark"
    path.write_bytes(json.dumps({"theme": "dark", "recent_outputs": [f"o{i}.xlsx" for i in range(40)]})
                     .encode("utf-16"))
    o = Options.load(str(path))
    assert o.theme == "dark" and len(o.recent_outputs) == 12
    for damaged in (b'{"theme": "dark", "recent', b"[" * 100000):
        path.write_bytes(damaged)
        assert Options.load(str(path)).theme == Options().theme
    kept = sorted(p.name for p in tmp_path.glob("settings (damaged*).json"))
    assert kept == ["settings (damaged 2).json", "settings (damaged).json"]
    assert (tmp_path / "settings (damaged).json").read_bytes() == b'{"theme": "dark", "recent'
    path.write_bytes(b"")                                     # empty: nothing worth keeping
    Options.load(str(path))
    assert len(list(tmp_path.glob("settings (damaged*).json"))) == 2


def test_an_unknown_theme_in_settings_gives_the_default(tmp_path):
    import json

    from cwn_compare.options import Options
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "purple"}), encoding="utf-8")
    assert Options.load(str(path)).theme == "system"
    path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert Options.load(str(path)).theme == "dark"


@pytest.mark.parametrize("typed, said", [
    ("", ""), ("SX Proof 1", ""), ("SX Proof 1.xlsx ", ""), ("_Draft", ""),
    ("SX Proof 1/2: draft?", 'SX Proof 1-2- draft-. A file name cannot hold < > : " / \\ | ? *.'),
    ("CON", "_CON. Windows keeps the name typed for its own use."),
    ("Draft.", "Draft. A file name cannot end with a dot."),
    ("x" * 130, "x" * 120 + ". A name is cut to 120 characters.")])
def test_uxs19_what_is_said_of_a_name_that_cannot_be_used_as_typed(typed, said):
    from rstools.naming import name_change, output_stem
    assert name_change(typed) == said
    assert not said or said.startswith(output_stem(typed) + ". ")


def test_uxs19_a_name_shortened_for_a_deep_folder_is_noted(tmp_path):
    from rstools import formats, fsutil
    formats.take()
    deep = os.path.join(str(tmp_path), *["d" * 40] * 6)[:170]
    short = fsutil.fit_stem(deep, "Change summary for the May timetable " * 3)
    assert formats.take() == [f"Note: the output name was shortened to {short}, as the folder's path is long and Excel "
                              "cannot open a file whose full path is over 218 characters."]


def test_new6_a_web_page_embedded_in_an_office_file_is_refused_with_a_way_out(tmp_path):
    import zipfile

    from rstools import fsutil
    path = tmp_path / "x.docx"
    for part, way in (("word/afchunk.htm", True), ("word/document.xml", False)):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(part, "<!DOCTYPE html><html></html>")
        with zipfile.ZipFile(path) as z, pytest.raises(fsutil.UnsafeFileError) as exc:
            fsutil.check_parts(z)
        assert ("open the file in Word or Excel, save it again and use that." in str(exc.value)) == way
