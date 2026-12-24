"""The STP macro workbook in real Excel (packaging/macro_check_excel.py runs these, with TPT_MACRO_IN=excel; an
ordinary run starts no Excel): the workbook as the app makes it compiles, a fault Excel's compiler refuses is found,
and every button runs."""
import glob
import os
import re

import pytest
from stpmacro_support import own_folders

import macro_check
import macro_check_excel as X
from rstools import stpmacro
from rstools.checkpc import excel

IN_EXCEL = pytest.mark.skipif(not macro_check.in_excel(), reason="packaging/macro_check_excel.py runs it in Excel")
BUTTONS = ("CompareFiles", "AddBerthingInfo", "FindMissing", "CheckChart", "CheckPlatformWorkings", "CheckRsids",
           "RunTrial")
_BOX = re.compile(r"^(\s*)MsgBox (.+), (?:IIf\(.*\)|vbInformation), .+$", re.M)


def quiet_modules(folder):
    """The macros with each message box written in a cell in its place (AZ1 of the front sheet), as a hidden Excel
    would wait on it; everything else is as shipped."""
    out = []
    boxes = 0
    for path in stpmacro.modules():
        with open(path, encoding="ascii") as fh:
            text, n = _BOX.subn(r'\1ThisWorkbook.Worksheets(1).Range("AZ1").Value = \2', fh.read())
        boxes += n
        assert "MsgBox" not in re.sub(r"'.*", "", text), f"a message box in {os.path.basename(path)} was not found"
        out.append(os.path.join(folder, os.path.basename(path)))
        with open(out[-1], "w", encoding="ascii") as fh:
            fh.write(text)
    # the test's own: fill in the front sheet, press a button, read its message
    out.append(os.path.join(folder, "Presser.bas"))
    with open(out[-1], "w", encoding="ascii") as fh:
        fh.write('Attribute VB_Name = "Presser"\nOption Explicit\n\n'
                 "Public Sub Fill(ByVal r As Long, ByVal path As String)\n"
                 "    ThisWorkbook.Worksheets(1).Cells(r, 2).Value = path\nEnd Sub\n\n"
                 "Public Function Press(ByVal button As String) As String\n"
                 '    ThisWorkbook.Worksheets(1).Range("AZ1").ClearContents\n'
                 "    Application.Run \"'\" & ThisWorkbook.Name & \"'!\" & button\n"
                 '    Press = CStr(ThisWorkbook.Worksheets(1).Range("AZ1").Value)\nEnd Function\n')
    assert boxes == 2
    return out


def test_every_message_box_and_button_is_known_to_the_excel_check(tmp_path):
    """The check presses every button on the front sheet, with each message box written in a cell in its place."""
    with open(os.path.join(stpmacro.VBA, "Front.bas"), encoding="ascii") as fh:
        front = fh.read()
    assert set(re.findall(r'^    RunRow ws, \d+, "[^"]+", "(\w+)"', front, re.M)) | {"RunTrial"} == set(BUTTONS)
    texts = []
    for path in quiet_modules(str(tmp_path)):
        with open(path, encoding="ascii") as fh:
            texts.append(fh.read())
    assert sum(t.count('Range("AZ1").Value = ') for t in texts) == 2


@IN_EXCEL
def test_the_workbook_the_app_makes_compiles_in_excel(tmp_path, monkeypatch):
    own_folders(monkeypatch, tmp_path)
    os.makedirs(tmp_path / "out")
    book = stpmacro.build(str(tmp_path / "out"), "Macros", run=lambda script, *a, **k: excel.run(
        X.REAL_FOLDERS + script, *a, **k))
    assert X.run_vba([], [], str(tmp_path), book=book, compile_all=True) == []


@IN_EXCEL
def test_a_fault_only_excels_compiler_refuses_is_found(tmp_path, monkeypatch):
    """The fault of 5.0.0 to 5.0.39: an array's item given to a typed ByRef parameter, in a procedure nothing runs."""
    own_folders(monkeypatch, tmp_path)
    bad = tmp_path / "Bad.bas"
    bad.write_text('Attribute VB_Name = "Bad"\nOption Explicit\n\nPublic Sub Hidden1()\n    Dim v As Variant\n'
                   '    v = Array("a")\n    Takes v(0)\nEnd Sub\n\nPrivate Sub Takes(s As String)\nEnd Sub\n',
                   encoding="ascii")
    with pytest.raises(RuntimeError, match=r"not compiled: Bad: Takes v\(0\)"):
        X.run_vba([str(bad)], [], str(tmp_path), compile_all=True)


@IN_EXCEL
def test_every_button_runs_in_excel(tmp_path, monkeypatch):
    """Each button as a planner presses it: the files on the front sheet, the message said, the new files saved."""
    import test_compare as C
    import test_rsid as T
    import test_stpmacro_fn3 as F3
    import test_workings_check as W
    import workings_fixture as wf
    own_folders(monkeypatch, tmp_path)
    d = str(tmp_path / "files")
    os.makedirs(d)
    files = {5: wf.make(os.path.join(d, "Victoria.xlsx"), "victoria", edit=W._faults),
             7: os.path.join(d, "new.xlsx"), 8: os.path.join(d, "old.xlsx"), 9: os.path.join(d, "plan.xml"),
             10: os.path.join(d, "chart.xlsx"), 11: os.path.join(d, "list.csv")}
    C.make(files[7], [list(r) for r in C.BTN_ORIG][1:], C.VIC_ORIG)
    C.make(files[8], C.BTN_ORIG, C.VIC_ORIG)
    with open(files[9], "w", encoding="utf-8") as fh:
        fh.write(F3.plan_xml())
    F3.write_chart(files[10])
    T.write_csv(files[11], [T.row("SN022200", "1A22BS", "SX", "08:00")])
    before = set(os.listdir(d))
    calls = [("Front", "SetUp", ["5.0.0", stpmacro.write_data(str(tmp_path))])]
    calls += [("Presser", "Fill", [r, path]) for r, path in files.items()]
    calls += [("Presser", "Press", [b]) for b in BUTTONS]
    said = dict(zip(BUTTONS, X.run_vba(quiet_modules(str(tmp_path)), calls, str(tmp_path),
                                         compile_all=True)[-len(BUTTONS):], strict=True))
    assert said.pop("RunTrial").startswith("The macros ran.")
    for button, words in said.items():
        assert "Saved" in words and "could not be" not in words and "stopped" not in words, (button, words)
    made = {os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(d), "*"))} - before
    assert len(made) >= 6, made
