"""What keeps the STP macro workbook's runs short and small on 32-bit Excel (vba/Common.bas, XmlRead.bas,
Differences.bas), checked in LibreOffice on made-up files: records sorted by their places, tabs formatted far below
their last train, results put in a block at a time, the XML read once, and the settings put back after a fault."""
import os
import time

import pytest

from stpmacro_support import NEEDS_LIBREOFFICE, own_folders

PROBE = '''Attribute VB_Name = "Probe"
Option Explicit
Public Function Sorted(ByVal joined As String) As String
    Dim parts As Variant, keys() As String, idx() As Long, i As Long, n As Long
    parts = Split(joined, "|")
    n = UBound(parts) + 1
    ReDim keys(0 To n)
    ReDim idx(0 To n)
    For i = 0 To n - 1
        keys(i) = parts(i)
    Next i
    SortKeys keys, idx, n
    For i = 0 To n - 1
        If i > 0 Then Sorted = Sorted & ","
        Sorted = Sorted & CStr(idx(i))
    Next i
End Function
Public Function Numbers() As String
    Dim v As Variant
    For Each v In Array(-5, 0, 7, 1048576, 2147483647)
        Numbers = Numbers & NumKey(CLng(v)) & "," & CStr(CLng(CDbl(NumKey(CLng(v))) - 2147483648#)) & ";"
    Next v
End Function
Public Function LastRows(ByVal p As String) As String
    Dim wb As Workbook, i As Long
    Set wb = OpenInput(p, True)
    For i = 1 To wb.Worksheets.Count
        LastRows = LastRows & CStr(LastRow(wb.Worksheets(i))) & "/" & CStr(LastTextRow(wb.Worksheets(i))) & ";"
    Next i
    wb.Close False
End Function
Public Function BlockIn(ByVal p As String) As String
    Dim wb As Workbook, vals As Variant
    Set wb = Workbooks.Add
    ReDim vals(1 To 4, 1 To 2)
    vals(1, 1) = "=1+1"
    vals(1, 2) = "05/06"
    vals(2, 1) = "0012"
    vals(2, 2) = String(300, "x")
    vals(3, 1) = "@home"
    vals(4, 1) = "plain"
    vals(4, 2) = "-3"
    PutBlock wb.Worksheets(1), 2, 1, vals, 4, 2
    SaveNew wb, p
End Function
Public Function Settings() As String
    Settings = CStr(Application.EnableEvents) & "/" & CStr(Application.Calculation)
End Function
'''


@pytest.fixture
def modules(tmp_path):
    from rstools import stpmacro
    probe = tmp_path / "Probe.bas"
    probe.write_text(PROBE, encoding="ascii")
    return [*stpmacro.modules(), str(probe)]


@NEEDS_LIBREOFFICE
def test_the_shared_routines_sort_read_and_write_as_they_should(tmp_path, monkeypatch, modules):
    """Equal keys stay in the order they came (what the old record sorts did), numbers sort as numbers, a tab
    used far below its last text ends at that text, and a block written in one go keeps text as text."""
    import macro_check
    import openpyxl
    from openpyxl.comments import Comment
    own_folders(monkeypatch, tmp_path)
    keys = [f"{(i * 7) % 5}{'a' if i % 3 else 'B'}" for i in range(83)]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"], ws["C9"] = "first", "last"
    ws.cell(60000, 2).comment = Comment("far below", "TPT")
    wb.create_sheet("Empty")
    wb.save(tmp_path / "tall.xlsx")
    made = str(tmp_path / "block.xlsx")
    said = macro_check.run_vba(modules, [
        ("Probe", "Sorted", ["|".join(keys)]), ("Probe", "Sorted", ["b|a"]), ("Probe", "Sorted", ["one"]),
        ("Probe", "Numbers", []), ("Probe", "LastRows", [str(tmp_path / "tall.xlsx")]),
        ("Probe", "BlockIn", [made])], str(tmp_path), convert=[made])
    assert said[0] == ",".join(str(i) for i in sorted(range(len(keys)), key=lambda i: keys[i]))
    assert said[1:3] == ["1,0", "0"]
    pairs = [x.split(",") for x in said[3].split(";") if x]
    assert [int(n) for _k, n in pairs] == [-5, 0, 7, 1048576, 2147483647]
    assert [k for k, _n in pairs] == sorted(k for k, _n in pairs) and {len(k) for k, _n in pairs} == {10}
    assert said[4] == "60000/9;1/0;"
    got = [[c.value for c in row] for row in openpyxl.load_workbook(made).worksheets[0]["A2:B5"]]
    assert got == [["=1+1", "05/06"], ["0012", "x" * 300], ["@home", None], ["plain", "-3"]]


@NEEDS_LIBREOFFICE
def test_a_cwn_formatted_far_below_its_trains_is_compared_as_the_app_compares_it(tmp_path, monkeypatch):
    """Tabs whose used range runs far below the last train (here by a note, as LibreOffice, unlike Excel, does not
    count a cell that is only coloured), with trains taken out that go back onto the copy."""
    import macro_check_fn1
    import openpyxl
    import test_compare as C
    from openpyxl.comments import Comment
    own_folders(monkeypatch, tmp_path)
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    many = []                                            # (enough trains for the stores to grow and be cut back)
    for i in range(90):
        many.append([f"2X{i:02d}", *C.BTN_ORIG[0][1:]])
        many.append(C.U("(377/4", "XBI", f"{200 + i})"))
    fewer = many[6:100] + many[112:]
    fewer[-1] = C.U("(377/4", "LIT", "289)")             # (a unit row near the end: found again by its diagram)
    C.make(old, C.BTN_ORIG + many, C.VIC_ORIG)
    C.make(new, C.BTN_ORIG[:2] + C.BTN_ORIG[4:] + fewer, C.VIC_ORIG[1:])
    for path in (old, new):
        wb = openpyxl.load_workbook(path)
        for ws in wb.worksheets:
            ws.cell(60000, 3).comment = Comment("far below", "TPT")
        wb.save(path)
    assert macro_check_fn1.check(new, old, str(tmp_path / "run")) == []


@NEEDS_LIBREOFFICE
def test_the_xml_is_read_once_for_a_run(tmp_path, monkeypatch, modules):
    """A run that needs the XML's activities, trains and unit diagrams reads the file once (each reading of a
    48 MB XML takes several times its size in memory)."""
    import macro_check
    import test_stpmacro_fn3 as T
    from cwn_compare import __version__
    from rstools import stpmacro
    own_folders(monkeypatch, tmp_path)
    plan, reads = tmp_path / "week.xml", tmp_path / "reads.txt"
    plan.write_text(T.plan_xml(), encoding="utf-8")
    load = "    loaded = d.Load(near)"
    (tmp_path / "vba").mkdir()
    counted, places = [], 0
    for path in modules:
        with open(path, encoding="ascii") as fh:
            text = fh.read()
        places += text.count(load)
        mine = tmp_path / "vba" / os.path.basename(path)
        mine.write_text(text.replace(load, f'    Open "{reads}" For Append As #9\n    Print #9, "read"\n'
                                           f'    Close #9\n{load}'), encoding="ascii")
        counted.append(str(mine))
    assert places == 1                                   # the one place an XML is read
    (tmp_path / "out").mkdir()
    said = macro_check.run_vba(counted, [
        ("Front", "SetUp", [__version__, stpmacro.write_data(str(tmp_path))]),
        ("Missing", "MissingFor", [str(plan), "", "", str(tmp_path / "out")])], str(tmp_path))
    assert said[1].startswith("6 activities")
    assert reads.read_text().split() == ["read"]


@NEEDS_LIBREOFFICE
def test_a_run_that_fails_puts_excels_settings_back_and_names_its_step(tmp_path, monkeypatch, modules):
    """The planner's own settings return after a fault and nothing half-made is left. A working folder an earlier
    run left behind is cleared; one made today stays, as another Excel may be in the middle of a run with it (the
    copy it was using vanished in 1 run in 5 beside another before 5.0.40 went out)."""
    import macro_check
    import test_compare as C
    from cwn_compare import __version__
    from rstools import stpmacro
    own_folders(monkeypatch, tmp_path)
    good, bad = str(tmp_path / "good.xlsx"), tmp_path / "bad.xlsx"
    C.make(good, C.BTN_ORIG, C.VIC_ORIG)
    # (a broken workbook, which Excel and LibreOffice both refuse: plain text LibreOffice opens as a text file and
    #  leaves open, and it keeps Calculation by workbook, so the setting read back was not always the same one's)
    bad.write_bytes(b"PK\x03\x04" + bytes(60))
    made = str(tmp_path / "copy.xlsx")
    temp = tmp_path / "temp"
    for name in ("~tpt-compare-000000001", "~tpt-compare-000000002"):
        (temp / name).mkdir(parents=True)
        (temp / name / "copy.xlsx").write_bytes(b"a copy")
    os.utime(temp / "~tpt-compare-000000001", (time.time() - 3 * 86400,) * 2)
    monkeypatch.setenv("TEMP", str(temp))
    said = macro_check.run_vba(modules, [
        ("Front", "SetUp", [__version__, stpmacro.write_data(str(tmp_path))]), ("Probe", "Settings", []),
        ("Differences", "CompareWith", [good, str(bad), made]), ("Common", "RunDone", ["Compare"]),
        ("Probe", "Settings", [])], str(tmp_path))
    assert said[2] and "Saved:" not in said[2]
    assert said[4] == said[1]
    assert not os.path.exists(made)
    assert [x for x in os.listdir(temp) if x.startswith("~tpt-compare-")] == ["~tpt-compare-000000002"]
    assert (temp / "~tpt-compare-000000002" / "copy.xlsx").exists()


@NEEDS_LIBREOFFICE
def test_files_on_a_shared_drive_are_read_and_saved_on_this_pc_first(tmp_path, monkeypatch, modules):
    """With every folder taken for a shared drive: the same changes are found, a read-only file included, the outputs
    arrive beside the input, and each copy is a step of its own in Last run. (That the copies are cleared was checked
    in Excel: LibreOffice still has them open.)"""
    import stat

    import macro_check
    import test_compare as C
    from cwn_compare import __version__
    from rstools import stpmacro
    own_folders(monkeypatch, tmp_path)
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    C.make(old, C.BTN_ORIG, C.VIC_ORIG)
    C.make(new, C.BTN_ORIG[:2] + C.BTN_ORIG[3:], C.VIC_ORIG)
    os.chmod(old, stat.S_IREAD)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setenv("TEMP", str(temp))
    (tmp_path / "vba").mkdir()
    shared, rule = [], '    If Left$(p, 2) = "\\\\" Then\n        OnShare = True\n'
    for path in modules:
        with open(path, encoding="ascii") as fh:
            text = fh.read()
        mine = tmp_path / "vba" / os.path.basename(path)
        if os.path.basename(path) == "Common.bas":
            assert text.count(rule) == 1
            text = text.replace(rule, "    If True Then\n        OnShare = True\n")
            text += "\nPublic Function LastSteps() As String\n    LastSteps = pgLast\nEnd Function\n"
        mine.write_text(text, encoding="ascii")
        shared.append(str(mine))
    try:
        said = macro_check.run_vba(shared, [
            ("Front", "SetUp", [__version__, stpmacro.write_data(str(tmp_path))]),
            ("Differences", "CompareWith", [new, old, ""]), ("Common", "RunDone", ["Compare"]),
            ("Common", "LastSteps", [])], str(tmp_path))
    finally:
        os.chmod(old, stat.S_IREAD | stat.S_IWRITE)
    assert " found on " in said[1] and "Report: " in said[1], said[1]
    places = [x.split(": ", 1)[1] for x in said[1].split("\n") if x.startswith(("Saved: ", "Report: "))]
    assert len(places) == 2 and all(os.path.getsize(p) > 4000 for p in places)
    assert "copying from the shared drive" in said[3] and "copying to the shared drive" in said[3]
