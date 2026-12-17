"""Damaged and hostile inputs (synthetic data only): zip bombs and odd archives, PDFs, settings CSVs, rule sets and
the comparison data hidden in an output, locked files and the text written to outputs. Every case is refused or
read with a plain message, never an 'Unexpected error', and never changes a file it was not asked to write."""
import os
import zipfile
from pathlib import Path

import pytest

from rstools import limits
from test_robustness import hostile_and_cut, make_zip


@pytest.fixture
def small_limits():
    """Use limits small enough to test with synthetic files (put back afterwards)."""
    def use(**values):
        limits.use({**limits.current(), **values})
    yield use
    limits.reload()


def _reader(tmp_path, kind, name):
    kinds, _wb = hostile_and_cut(tmp_path)
    make, ext, readers = kinds[kind]
    read, error = next((rd, e) for n, rd, e in readers if n == name)
    return make, ext, read, error


def _parts(path):
    with zipfile.ZipFile(path) as z:
        return {i.filename: z.read(i.filename) for i in z.infolist()}


def _encrypted(path):
    """Mark every part of a zip as encrypted (zipfile cannot write a password-protected zip itself)."""
    import struct
    data = bytearray(Path(path).read_bytes())
    for sig, at in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):     # local headers, central directory
        i = data.find(sig)
        while i >= 0:
            flags = struct.unpack_from("<H", data, i + at)[0]
            struct.pack_into("<H", data, i + at, flags | 0x1)
            i = data.find(sig, i + 4)
    Path(path).write_bytes(bytes(data))
    return path


# --------------------------------------------------------------------------- #
# TEST-03: zip bombs and odd archives (LOW-29)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("kind,name", [("xlsx", "CWN"), ("xlsx", "stats pack"), ("docx", "TRENT print"),
                                       ("docx", "train print"), ("xlsx", "berthing chart")])
def test_docx_and_list_zip_bombs_refused(tmp_path, small_limits, kind, name):
    make, ext, read, error = _reader(tmp_path, kind, name)
    good = tmp_path / f"good{ext}"
    make(str(good))
    parts = _parts(good)
    main = "word/document.xml" if kind == "docx" else "xl/worksheets/sheet1.xml"
    bomb = dict(parts)
    bomb[main] = parts[main] + b" " * 600_000                    # 600 KB of padding packs to a few hundred bytes
    small_limits(ZIP_PART_LIMIT=500_000)
    with pytest.raises(error) as caught:
        read(make_zip(tmp_path / f"bomb{ext}", bomb))
    assert "unrealistic size" in str(caught.value)

    many = dict(parts)
    many.update({f"customXml/item{i}.xml": b"<a/>" for i in range(60)})
    small_limits(ZIP_MAX_ENTRIES=50)
    with pytest.raises(error) as caught:
        read(make_zip(tmp_path / f"many{ext}", many))
    assert "parts" in str(caught.value)

    limits.reload()
    with pytest.raises(error) as caught:
        read(_encrypted(make_zip(tmp_path / f"locked{ext}", parts)))
    assert "password" in str(caught.value)

    small_limits(OFFICE_MAX_BYTES=100)
    with pytest.raises(error) as caught:
        read(str(good))
    assert "'Excel or Word file' in Settings > File limits" in str(caught.value)


def test_zip_ratio_limit_is_only_over_the_limit(tmp_path, small_limits):
    """A part exactly at the unpacked / packed ratio limit is read; one just over it is refused."""
    from rstools.fsutil import UnsafeFileError, check_zip
    path = make_zip(tmp_path / "r.xlsx", {"xl/a.xml": b"<a>" + b" " * 20000 + b"</a>"})
    with zipfile.ZipFile(path) as z:
        info = z.getinfo("xl/a.xml")
        ratio = info.file_size / info.compress_size
        small_limits(ZIP_RATIO_FROM=1000, ZIP_RATIO_LIMIT=int(ratio) + 1)
        check_zip(z)                                         # under the limit
        small_limits(ZIP_RATIO_FROM=1000, ZIP_RATIO_LIMIT=int(ratio))
        with pytest.raises(UnsafeFileError):
            check_zip(z)


# --------------------------------------------------------------------------- #
# TEST-08: damaged and oversized PDFs for track maps and TPRs (MED-31)
# --------------------------------------------------------------------------- #
def _blank_pdf(path, pages):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(200, 200)
    pdf.save(str(path))
    pdf.close()
    return str(path)


def _limits_file(**values):
    """limits.json in the data folder: read by the helper processes too (limits.use is this process only)."""
    import json
    from rstools.branding import settings_dir
    os.makedirs(settings_dir(), exist_ok=True)
    Path(settings_dir(), limits.FILE_NAME).write_text(json.dumps(values), encoding="utf-8")
    limits.reload()


def test_corrupt_pdfs(tmp_path):
    from rstools.timetable.tpr import TPRError, read_tpr
    from rstools.trackmap import engine, lengths
    from rstools.trackmap.pdfmap import TrackMapError
    junk = tmp_path / "junk.pdf"
    junk.write_bytes(b"%PDF-1.7\n" + os.urandom(2000))
    blank = _blank_pdf(tmp_path / "blank.pdf", 1)
    for path in (str(junk), blank):
        with pytest.raises(TrackMapError):
            engine.add_pdf(path)
        with pytest.raises(TrackMapError):
            lengths.import_tpr(path)
    with pytest.raises(TPRError):
        read_tpr([str(junk)])

    many = _blank_pdf(tmp_path / "many.pdf", 5)
    _limits_file(PDF_MAX_PAGES=3)
    try:
        for read in (engine.add_pdf, lengths.import_tpr):
            with pytest.raises(TrackMapError, match="PDF pages' in Settings > File limits"):
                read(many)
        with pytest.raises(TPRError, match="PDF pages' in Settings > File limits"):
            read_tpr([many])
    finally:
        limits.reload()


def test_track_map_pdf_size_is_checked_before_it_is_opened(tmp_path, monkeypatch):
    """An oversized PDF is refused before PDFium opens it, even to see whether it is a TPR."""
    from rstools import isolate
    from rstools.trackmap import engine
    from rstools.trackmap.pdfmap import TrackMapError
    big = _blank_pdf(tmp_path / "big.pdf", 2)
    opened: list = []
    monkeypatch.setattr(isolate, "run", lambda fn, *a, **k: opened.append(fn))
    _limits_file(PDF_MAX_BYTES=100)
    try:
        with pytest.raises(TrackMapError, match="'PDF' in Settings > File limits"):
            engine.add_pdf(big)
    finally:
        limits.reload()
    assert not opened


# --------------------------------------------------------------------------- #
# TEST-04: settings CSVs with stray and missing fields (MED-07)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_settings_csv_with_extra_and_short_fields(tmp_path, encoding):
    from rstools import table_editor
    from rstools.berthing import mapping
    from rstools.statspack import fleet, stabling, units
    path = tmp_path / "list.csv"
    path.write_text("A,B\r\n1,2,3\r\n4\r\nCafé,x\r\n", encoding=encoding)
    expected = [{"A": "1", "B": "2"}, {"A": "4", "B": ""}, {"A": "Café", "B": "x"}]
    assert table_editor.read_csv(str(path)) == expected               # the Settings page opens
    assert stabling.read_rows(str(path)) == expected
    assert fleet._read_csv(str(path)) == (["A", "B"], expected)
    assert units._read_depot_rows(str(path)) == (["A", "B"], expected)
    berths = tmp_path / "berth_locations.csv"
    berths.write_text("Sheet,Berth,TIPLOC,Codes,Note\r\nBrighton,Plat 7,BRGHTN,7;7F,a note, with a comma\r\n"
                      "Hove,Siding 1\r\n", encoding=encoding)
    found = mapping.load(str(berths))                                 # every berthing run reads this
    assert not found.warning
    assert found.sheets["brighton"]["plat 7"].tiploc == "BRGHTN"


# --------------------------------------------------------------------------- #
# TEST-06 (CSV part): formula-like text in the settings CSVs stays text (MED-12)
# --------------------------------------------------------------------------- #
EVIL = ["=cmd|' /C calc'!A0", "+SUM(1,1)", "-2+3", "@SUM(A1)", "\tTAB"]


def test_csv_values_are_guarded_and_read_back():
    from rstools.csvfile import guard, unguard
    for value in EVIL:
        assert guard(value).startswith("'") and unguard(guard(value)) == value
    for value in ("-5", "+3", "-1.5", "1e3", "377/4", "Brighton", "", "'quoted"):
        assert guard(value) == value and unguard(value) == value          # numbers and plain text as they are


def test_every_settings_list_is_read_by_one_reader(tmp_path, monkeypatch):
    """IMP-14: the corridor groups, depot list and track map names are read by rstools.csvfile like the other
    settings lists: a guarded value comes back as written, a spaced heading is matched, a cp1252 file is read, and a
    groups file that is not a CSV gives the built-in groups (it stopped the run before)."""
    from rstools import csvfile
    from rstools.statspack import seats, units
    groups = tmp_path / "groups.csv"
    groups.write_text(csvfile.text(["Type", "Name", "Route stations", "Minimum route stations"],
                                   [{"Type": "Corridor", "Name": "-Test line", "Route stations": "Alpha; Beta",
                                     "Minimum route stations": "2"}]), encoding="utf-8-sig")
    assert groups.read_text(encoding="utf-8-sig").count("'-Test line") == 1          # written guarded
    assert [g.name for g in seats.load_groups(str(groups))] == ["-Test line"]       # read back as written
    groups.write_bytes(b"Type,Name\nCorridor," + b"x" * 200_000 + b"\n")      # a field past csv's limit: csv.Error
    built_in = [g.name for g in seats.load_groups(seats.DEFAULT_GROUPS)]
    assert [g.name for g in seats.load_groups(str(groups))] == built_in
    depots = tmp_path / "depots.csv"
    depots.write_bytes(" TIPLOC ,Depot\r\nTESTDEP,Caf\xe9 depot\r\n".encode("cp1252"))   # spaced heading, cp1252
    monkeypatch.setattr(units, "DEFAULT_DEPOTS", str(tmp_path / "none.csv"))
    table = units.Depots.load({}, str(depots))
    assert table.depot_of("TESTDEP") == "Café depot"


def _excel_formulas(path):
    """The cells Excel would run as a formula: values starting '=', '+', '-' or '@' that are not numbers."""
    import csv
    from rstools.csvfile import _number
    with open(path, newline="", encoding="utf-8-sig") as fh:
        cells = [c for row in csv.reader(fh) for c in row]
    return [c for c in cells if c and c[0] in "=+-@\t\r" and not _number(c)]


def test_formula_like_text_in_every_settings_csv_stays_text(tmp_path, monkeypatch):
    from rstools import table_editor
    from rstools.statspack import stabling
    from rstools.timetable import base
    from rstools.trackmap import mapnames
    from types import SimpleNamespace
    # the Settings tables (fleet, depots, units, map names: all saved through the table editor)
    cols = [table_editor.Column("Name"), table_editor.Column("Count", number=True)]
    p = str(tmp_path / "table.csv")
    assert table_editor.write_csv(p, cols, [{"Name": v, "Count": "-5"} for v in EVIL])
    assert not _excel_formulas(p)
    assert [r["Name"] for r in table_editor.read_csv(p)] == [v.strip() for v in EVIL]
    assert {r["Count"] for r in table_editor.read_csv(p)} == {"-5"}
    # stabling places learned from an XML's location names
    sp = str(tmp_path / "stabling.csv")
    added = stabling.add_rows([{"TIPLOC": f"X{i}", "Location": v, "Operator": "SNGX"} for i, v in enumerate(EVIL)],
                              sp)
    assert len(added) == len(EVIL) and not _excel_formulas(sp)
    assert {r["Location"] for r in stabling.read_rows(sp)} >= {v.strip() for v in EVIL}
    # TIPLOC names learned from an Attune print
    tip = tmp_path / "tiplocs.csv"
    monkeypatch.setattr(base, "_user_tiplocs", lambda: str(tip))
    rows = [SimpleNamespace(tiploc=f"EVIL{i}", name=v) for i, v in enumerate(EVIL)]
    base.learn_tiplocs([SimpleNamespace(rows=rows)])
    assert not _excel_formulas(str(tip))
    learned = base.load_tiplocs()
    assert [learned[f"EVIL{i}"] for i in range(len(EVIL))] == EVIL          # exactly as learned
    # the track map names list (saved through the table editor too)
    names = tmp_path / "names.csv"
    assert table_editor.write_csv(str(names), [table_editor.Column(c) for c in mapnames.COLUMNS],
                                  [{"XML location": "BRGHTN", "Map label": EVIL[0], "Notes": EVIL[3]}])
    assert not _excel_formulas(str(names))
    assert mapnames._rows(str(names))[0]["Map label"] == EVIL[0]


def test_learned_tiplocs_with_a_byte_order_mark_are_not_added_again(tmp_path, monkeypatch):
    """A TIPLOC list saved again from Excel (with a BOM) does not get every code added again on each run."""
    from types import SimpleNamespace
    from rstools.timetable import base
    tip = tmp_path / "tiplocs.csv"
    tip.write_text("TIPLOC,Name\r\nNEWCODE,New Place\r\n", encoding="utf-8-sig")
    monkeypatch.setattr(base, "_user_tiplocs", lambda: str(tip))
    monkeypatch.setattr(base, "load_tiplocs", lambda: {})               # as if not known yet
    base.learn_tiplocs([SimpleNamespace(rows=[SimpleNamespace(tiploc="NEWCODE", name="New Place")])])
    assert tip.read_text(encoding="utf-8-sig").count("NEWCODE") == 1


# --------------------------------------------------------------------------- #
# TEST-09: damaged comparison data and rule sets (LOW-08, LOW-31, LOW-44)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("damage", [
    {"rounds": [{}]}, {"rounds": "x"}, {"rounds": [{"round": "1", "colour": "FF0000"}]},
    {"changes": [1]}, {"changes": {"a": 1}}, {"changes": [{"category": "time", "nonsense": 1, "round": "x"}]},
    {"baseline": {"sheets": "x"}}, {"baseline": None}])
def test_damaged_meta_gives_a_plain_error(tmp_path, monkeypatch, damage):
    import test_compare as tc
    from cwn_compare import engine
    from cwn_compare.meta import read_meta_file
    from cwn_compare.options import Options
    from cwn_compare.engine import RunError
    o, u = str(tmp_path / "o.xlsx"), str(tmp_path / "u.xlsx")
    tc.make(o, tc.BTN_ORIG, tc.VIC_ORIG)
    rows, vic = tc._upd_rows()
    tc.make(u, rows, vic)
    first = engine.run(Options(original=o, updated=u, output_dir=str(tmp_path), output_name="r1"))
    meta = dict(read_meta_file(first["cwn"]), **damage)
    meta.pop("full_baseline", None)
    monkeypatch.setattr(engine, "read_meta_file", lambda path: meta)
    with pytest.raises(RunError, match="comparison data"):
        engine.run(Options(original=first["cwn"], updated=u, output_dir=str(tmp_path), output_name="r2",
                           mode="cumulative"))


@pytest.mark.parametrize("stored", [[], {"possessions": [1, "x", None]}, {"possessions": "x"},
                                    {"possessions": [{"route": 5, "ends": 3, "periods": [1], "windows": [None]}]},
                                    {"possessions": [], "files": [1], "warnings": "x"}])
def test_damaged_rule_sets(stored):
    import gzip
    import json
    from rstools import rules
    os.makedirs(rules._dir(), exist_ok=True)
    with gzip.open(os.path.join(rules._dir(), "bad.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump(stored, fh)
    rules._save_index({"section4": [{"name": "Bad", "file": "bad.json.gz", "added": "2027-01-01"}],
                       "active_section4": "Bad"})
    st = rules.load_set("Bad")                                       # no crash: nothing usable, or what is
    assert st is None or all(isinstance(p.route, str) for p in st.possessions)


def test_rule_set_gzip_bomb_is_not_unpacked(tmp_path, small_limits):
    import gzip
    from rstools import rules
    os.makedirs(rules._dir(), exist_ok=True)
    with gzip.open(os.path.join(rules._dir(), "bomb.json.gz"), "wb") as fh:
        fh.write(b'{"possessions": [], "pad": "' + b" " * 2_000_000 + b'"}')
    rules._save_index({"section4": [{"name": "Bomb", "file": "bomb.json.gz", "added": "2027-01-01"}],
                       "active_section4": "Bomb"})
    small_limits(RULESET_MAX_BYTES=1_000_000)
    assert rules.load_set("Bomb") is None
    limits.reload()
    assert rules.load_set("Bomb") is not None                        # under the default limit it is read


def test_damaged_live_progress_file_is_ignored(tmp_path):
    from rstools.live import progress
    for text in ("[1, 2", '{"confirmed": 5}', "null", '{"kind": "live_progress", "confirmed": 5, "files": [1]}',
                 '{"kind": "live_progress", "confirmed": {"k": [1]}, "changed": 3, "state": "x"}'):
        path = tmp_path / "p.json"
        path.write_text(text, encoding="utf-8")
        try:
            loaded = progress.load(str(path))
        except ValueError as exc:                                   # said plainly, never a crash
            assert "progress file" in str(exc)
            continue
        assert isinstance(loaded["confirmed"], dict) and isinstance(loaded["files"], dict)
        assert isinstance(loaded["changed"], list) and isinstance(loaded["state"], dict)


# --------------------------------------------------------------------------- #
# TEST-10: the File limits page with hostile values (LOW-19)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("typed,expected", [("inf", None), ("nan", None), ("1e400", None), ("-1", None),
                                            ("0", None), ("0.0000001", None), ("abc", None), ("1,024", 1024),
                                            (" 500 ", 500)])
def test_parse_limit_hostile_values(typed, expected):
    pytest.importorskip("tkinter")
    from rstools.settings_dialog import parse_limit
    assert parse_limit("PDF_MAX_PAGES", typed) == expected
    mb = parse_limit("XML_MAX_BYTES", typed)                          # sizes are typed in MB
    assert mb == (None if expected is None else expected * 1024 * 1024)


# --------------------------------------------------------------------------- #
# TEST-37: exports survive surrogates and control characters (LOW-16)
# --------------------------------------------------------------------------- #
ODD = "a\ud800b\x0bc\x0cd￾e\x07f"


def test_exports_survive_surrogates_and_control_chars(tmp_path):
    import openpyxl
    from rstools.docexport import Section, write_docx, write_pdf
    from rstools.fsutil import clean_cell
    from rstools.xlsave import save_workbook
    big = "x" * 1_000_000
    sec = Section(ODD, ["Head" + ODD, "Note"], [[ODD, "1"], [big, ODD], ["y " * 200_000, "z"]], note=ODD)
    write_docx(str(tmp_path / "out.docx"), "Title" + ODD, [sec])
    with zipfile.ZipFile(tmp_path / "out.docx") as z:
        from rstools import safexml
        safexml.fromstring(z.read("word/document.xml"))              # valid XML: Word opens it
    write_pdf(str(tmp_path / "out.pdf"), "Title" + ODD, [sec])
    assert (tmp_path / "out.pdf").read_bytes().startswith(b"%PDF")      # a 1 MB cell is cut short, not a crash
    assert clean_cell(ODD) == "abcdef"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = clean_cell(ODD)
    ws["A2"] = clean_cell(big[:32767])                               # Excel's longest cell text: kept whole
    ws["A3"] = clean_cell(big)                                       # longer: cut short, with a note
    save_workbook(wb, str(tmp_path / "out.xlsx"))
    back = openpyxl.load_workbook(tmp_path / "out.xlsx")
    assert back.active["A1"].value == "abcdef" and back.active["A2"].value == big[:32767]
    cut = back.active["A3"].value
    assert len(cut) == 32767 and cut.startswith("x" * 30000) and cut.endswith("1,000,000 characters, more than an "
                                                                              "Excel cell holds]")


# --------------------------------------------------------------------------- #
# TEST-07: a locked output or input is reported plainly (MED-11, LOW-01, LOW-38)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("job", ["cwn", "timetable", "berthing", "statspack"])
def test_locked_output_is_reported_plainly(tmp_path, monkeypatch, job):
    import multiprocessing

    import test_lifecycle as tl
    from rstools import fsutil
    from rstools.errors import user_errors
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: object())   # read here: no helper process
    make = {"cwn": tl._cwn_job, "timetable": tl._timetable_job, "berthing": tl._berthing_job,
            "statspack": tl._statspack_job}[job]
    run = make(str(tmp_path))
    before = {p: (tmp_path / p).read_bytes() for p in os.listdir(tmp_path)}

    def locked(tmp, final):
        raise PermissionError(13, "Permission denied", final)       # Excel holds the file
    monkeypatch.setattr(fsutil, "move_new", locked)
    with pytest.raises(user_errors()) as caught:
        run(lambda f, m: None, lambda m: None)
    assert "open in Excel" in str(caught.value), str(caught.value)
    assert {p: (tmp_path / p).read_bytes() for p in os.listdir(tmp_path)} == before   # no temp file, inputs unchanged


def test_locked_comparison_cwn_is_not_taken_for_an_ordinary_one(tmp_path, monkeypatch):
    import test_compare as tc
    from cwn_compare import meta
    from cwn_compare.loader import LoadError
    p = tmp_path / "c.xlsx"
    tc.make(str(p), tc.BTN_ORIG, tc.VIC_ORIG)
    assert meta.is_comparison_output(str(p)) is False
    real = zipfile.ZipFile

    def locked(path, *a, **k):
        if str(path).endswith("c.xlsx"):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **k)
    monkeypatch.setattr(zipfile, "ZipFile", locked)            # (meta imports zipfile when it is used)
    with pytest.raises(LoadError, match="open in Excel"):
        meta.is_comparison_output(str(p))
    assert meta.is_comparison_output(str(p), quiet=True) is False      # sorting dropped files: no message
    assert meta.is_comparison_output(str(tmp_path / "missing.xlsx")) is False


@pytest.mark.parametrize("problem", ["locked", "large"])
def test_unknown_extension_says_why_it_was_not_opened(tmp_path, monkeypatch, small_limits, problem):
    import test_compare as tc
    from cwn_compare.loader import LoadError, load_any
    p = tmp_path / "cwn.dat"
    tc.make(str(p), tc.BTN_ORIG, tc.VIC_ORIG)
    if problem == "large":
        small_limits(OFFICE_MAX_BYTES=100)
        match = "'Excel or Word file' in Settings > File limits"
    else:
        import openpyxl
        monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: (_ for _ in ()).throw(
            PermissionError(13, "Permission denied")))
        match = "open in Excel"
    with pytest.raises(LoadError, match=match):
        load_any(str(p))


def test_a_workbook_with_another_extension_is_read_as_asked(tmp_path):
    """LOW-13: a workbook whose extension is not a known one is read like a .xlsx: read-only when asked, keeping
    the text formatting within cells (a comparison CWN's struck-through values) and saying how far it has got."""
    import openpyxl
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from cwn_compare.loader import load_any
    wb = openpyxl.Workbook()
    wb.active["A1"] = CellRichText([TextBlock(InlineFont(strike=True), "05.10"), " 05.12"])
    wb.create_sheet("Sat")
    p = tmp_path / "cwn.dat"
    wb.save(p)
    rich = load_any(str(p), rich_text=True).active["A1"].value
    assert isinstance(rich, CellRichText) and str(rich) == "05.10 05.12"
    ro = load_any(str(p), read_only=True)
    try:
        assert ro.read_only
    finally:
        ro.close()
    seen = []
    load_any(str(p), progress=seen.append)
    assert seen and seen[-1] == 1.0 and seen == sorted(seen)


def test_an_output_too_large_for_the_format_is_reported(tmp_path):
    from rstools.fsutil import save_output
    from rstools.zipw import write_zip
    path = str(tmp_path / "huge.xlsx")
    with pytest.raises(RuntimeError, match="too large"):
        save_output(lambda: write_zip(path, [(f"p{i}.xml", b"") for i in range(0x10000)]), path, RuntimeError)
    assert os.listdir(tmp_path) == []


# --------------------------------------------------------------------------- #
# LOW-17, LOW-18, LOW-30, LOW-33: network paths, Downloads, sheet names, temporary files
# --------------------------------------------------------------------------- #
def test_network_paths_in_every_spelling(monkeypatch):
    from rstools import fsutil
    for p in ("\\\\server\\share\\out", "//server/share", "\\\\?\\UNC\\server\\share\\out"):
        assert fsutil.is_network_path(p), p
    assert not fsutil.is_network_path("/home/user/out") and not fsutil.is_network_path("")
    monkeypatch.setattr(fsutil.os, "name", "nt")                       # Windows: a drive mapped to a share
    monkeypatch.setattr(fsutil, "_drive_is_remote", lambda d: d.upper() == "Z:")
    monkeypatch.setattr(fsutil, "_real", lambda p: p)
    assert fsutil.is_network_path("Z:\\Plans") and fsutil.is_network_path("\\\\?\\Z:\\Plans")
    assert not fsutil.is_network_path("C:\\Plans") and not fsutil.is_network_path("\\\\?\\C:\\Plans")
    monkeypatch.setattr(fsutil, "_real", lambda p: "\\\\server\\share\\Plans" if p.endswith("Linked") else p)
    assert fsutil.is_network_path("C:\\Linked")                        # a junction to a share


def test_downloads_fallbacks_are_never_on_the_network(tmp_path, monkeypatch, real_downloads_dir):
    from rstools import fsutil
    home, local = tmp_path / "home", tmp_path / "local"
    (home / "Downloads").mkdir(parents=True)
    local.mkdir()
    monkeypatch.setattr(fsutil.os, "name", "posix")
    monkeypatch.setattr(fsutil.os.path, "expanduser", lambda p: str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    assert real_downloads_dir() == str(home / "Downloads")
    monkeypatch.setattr(fsutil, "is_network_path", lambda p: str(home) in p)     # the home folder is on a share
    assert real_downloads_dir() == str(local)


def test_history_is_never_a_sheet_name():
    from rstools.fsutil import sheet_title
    assert sheet_title("History") == "History (2)" and sheet_title("history") == "history (2)"
    assert sheet_title("History of BTN") == "History of BTN"


def test_write_json_never_writes_over_a_file_at_its_temporary_name(tmp_path, monkeypatch):
    """CLAUDE.md: an unrelated file at the temporary name is left unchanged (and the save says it failed)."""
    from rstools import fsutil
    probe = tmp_path / "~tpt000000000000.tmp"
    probe.write_text("someone else's file", encoding="utf-8")
    monkeypatch.setattr(fsutil, "temp_path", lambda path: str(probe))
    assert fsutil.write_json(str(tmp_path / "settings.json"), {"a": 1}) is False
    assert probe.read_text(encoding="utf-8") == "someone else's file"
    assert not (tmp_path / "settings.json").exists()


def test_error_log_entries_from_many_threads_are_all_kept(monkeypatch):
    import threading
    from rstools import errorlog
    def write_all():
        threads = [threading.Thread(target=errorlog.write, args=(f"entry {i:03d} " + "x" * 100,)) for i in range(60)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return Path(errorlog.log_path()).read_text(encoding="utf-8")
    text = write_all()
    assert all(f"entry {i:03d} " in text for i in range(60))
    assert all(line.count("=====") in (0, 2) for line in text.splitlines())    # no entry written into another
    monkeypatch.setattr(errorlog, "LOG_LIMIT", 4000)                   # trimmed often while threads write
    text = write_all()
    assert text.startswith("(older entries removed)") and len(text) < 4000 * 2
    assert all(line.count("=====") in (0, 2) for line in text.splitlines())


# --------------------------------------------------------------------------- #
# TEST-02: UTF-16 Attune XML (as some exports are saved)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("enc,bom", [("utf-16-le", True), ("utf-16-be", True), ("utf-16-le", False),
                                     ("utf-16-be", False)])
def test_utf16_attune_xml_files_are_read(tmp_path, enc, bom):
    import test_berthing as tb
    import test_stationbook as tsb
    from rstools.berthing.xmlread import read_xml
    from rstools.stationbook import read_plan
    from rstools.statspack.attune import parse_attune_xml

    def as_utf16(path):
        text = Path(path).read_text(encoding="utf-8").replace('encoding="UTF-8"', 'encoding="UTF-16"')
        out = Path(str(path).replace(".xml", f".{enc}.xml"))
        out.write_bytes((("﻿" if bom else "") + text).encode(enc))
        return str(out)
    plain = str(tmp_path / "plan.xml")
    tsb.write_xml(plain)
    wide = as_utf16(plain)
    assert sorted(read_plan(wide).trains) == sorted(read_plan(plain).trains) and read_plan(plain).trains
    a, b = parse_attune_xml(plain), parse_attune_xml(wide)
    assert sorted(a.trains) == sorted(b.trains) and a.trains and len(a.unit_diagrams) == len(b.unit_diagrams)
    berth = tmp_path / "berth.xml"
    berth.write_text(tb.xml(*tb.base_plan()), encoding="utf-8")
    assert len(read_xml(as_utf16(berth)).trains) == len(read_xml(str(berth)).trains)


# --------------------------------------------------------------------------- #
# TEST-40: every reader goes through the guards (checked in the source)
# --------------------------------------------------------------------------- #
_ROOT = Path(__file__).resolve().parent.parent
_SOURCES = sorted([*(_ROOT / "cwn_compare").rglob("*.py"), *(_ROOT / "rstools").rglob("*.py"),
                   _ROOT / "TrainPlanningTools.py"])
_GUARDS = {"check_office_file", "check_zip", "check_parts", "zip_read"}
# opens a zip or workbook that is not a user's input: the guards themselves, a zip this module has just written
# in memory, the app's own bundled template, and the app's own release zip (checked against GitHub's checksum before
# it is opened; rstools/install.py checks its names and sizes itself)
_OWN_FILES = {"rstools/fsutil.py", "rstools/xlsave.py", "rstools/timetable/output.py", "rstools/install.py"}


def _calls(tree):
    import ast
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            yield node, (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else "")


def test_readers_use_the_guards():
    import ast
    xml_calls, zip_calls, sizes = [], [], []
    for path in _SOURCES:
        rel = path.relative_to(_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {name for _n, name in _calls(tree)}
        for node, name in _calls(tree):
            if name in ("fromstring", "parse", "iterparse", "XML", "XMLParser", "parseString") and \
                    isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and \
                    node.func.value.id in ("ET", "ElementTree", "minidom", "expat", "pulldom") and \
                    rel != "rstools/safexml.py":
                checked = name == "iterparse" and node.args and any(
                    n2 == "check_file" for _c, n2 in _calls(node.args[0]))
                if not checked:
                    xml_calls.append(f"{rel}:{node.lineno} {name}")
            if name in ("load_workbook", "ZipFile") and rel not in _OWN_FILES:
                mode = node.args[1] if len(node.args) > 1 else next(
                    (k.value for k in node.keywords if k.arg == "mode"), None)
                writing = isinstance(mode, ast.Constant) and str(mode.value)[:1] in "wax"
                if not writing and not names & _GUARDS:
                    zip_calls.append(f"{rel}:{node.lineno} {name}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                parts = [node.left, *node.comparators]
                if any(isinstance(p, ast.Call) and getattr(p.func, "attr", "") == "getsize" for p in parts) and \
                        any(isinstance(p, ast.Constant) and isinstance(p.value, (int, float)) and p.value >= 1024
                            for p in parts) and rel != "rstools/limits.py":
                    sizes.append(f"{rel}:{node.lineno}")
    assert not xml_calls, f"XML parsed without rstools.safexml: {xml_calls}"
    assert not zip_calls, f"zip or workbook opened in a module without the archive guards: {zip_calls}"
    assert not sizes, f"a size limit written as a number, not in rstools/limits.py: {sizes}"


def test_a_section4_pdf_is_judged_from_its_first_page_without_reading_it_all(tmp_path, monkeypatch):
    """IMP-18: telling a dropped PDF is a Section 4 reads its first page from the file (pypdf, given a path, reads
    the whole file into memory first)."""
    import pypdf
    from rstools.timetable import sniff
    from reportlab.pdfgen import canvas
    path = str(tmp_path / "s4.pdf")
    c = canvas.Canvas(path)
    c.drawString(50, 750, "Section 4 Engineering Access Statement")
    c.showPage()
    c.drawString(50, 750, "page 2")
    c.save()
    given = []
    real = pypdf.PdfReader
    monkeypatch.setattr(pypdf, "PdfReader", lambda src, *a, **k: (given.append(src), real(src, *a, **k))[1])
    assert sniff.is_section4(path)
    assert given and not isinstance(given[0], (str, bytes, os.PathLike))


def test_a_progress_file_that_cannot_be_read_is_said_in_plain_words(tmp_path):
    """UI-9 (from 5.0.0's audit 5): the message carried Python's own words ('Expecting value: line 1 column 1')."""
    from rstools.live import progress
    path = tmp_path / "p.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        progress.load(str(path))
    assert str(exc.value) == "The progress file could not be read. Choose a progress file saved by Live View."
    with pytest.raises(ValueError) as exc:
        progress.load(str(tmp_path / "missing.json"))
    assert "Errno" not in str(exc.value) and "could not be read:" in str(exc.value)


def test_december_change_is_the_sunday_after_the_second_saturday():
    """CAL-5 (from 5.0.0's audit 5): the December change is a week after the second Sunday when 1 December is a
    Sunday (2019, 2024, 2030)."""
    from datetime import date

    from rstools import naming, rules
    assert [rules.change_dates(y)[1] for y in (2019, 2024, 2025, 2026, 2027, 2030)] == [
        date(2019, 12, 15), date(2024, 12, 15), date(2025, 12, 14), date(2026, 12, 13), date(2027, 12, 12),
        date(2030, 12, 15)]
    assert [rules.change_dates(y)[0] for y in (2022, 2026, 2027)] == [date(2022, 5, 15), date(2026, 5, 17),
                                                                      date(2027, 5, 16)]
    assert rules.timetable_of(date(2030, 12, 14)) == "MAY30" and rules.timetable_of(date(2030, 12, 15)) == "DEC30"
    assert naming.timetable_of(["08/12/2030"]) == "MAY30" and naming.timetable_of(["15/12/2024"]) == "DEC24"
