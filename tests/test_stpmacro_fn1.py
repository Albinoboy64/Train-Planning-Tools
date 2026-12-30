"""The STP macro workbook's function 1 (vba/Differences.bas: compare a CWN or platform workings with an earlier one)
run in LibreOffice beside the app's own comparison on made-up files: the same changes found and the same cells
marked (packaging/macro_check_fn1.py)."""
import os

import pytest
from stpmacro_support import NEEDS_LIBREOFFICE, own_folders


def _cwn_pairs(d):
    """CWN pairs (newer, older) covering the kinds of change the comparison knows: retimes, platforms, stock,
    formations, cancelled and new trains, day variants split, merged and reordered, next-day workings."""
    import test_compare as C
    base = C.BTN_ORIG
    pairs = []

    def pair(name, btn_new, btn_old=base, vic_new=None, vic_old=None, **kw):
        new, old = os.path.join(d, name + " new.xlsx"), os.path.join(d, name + " old.xlsx")
        C.make(old, btn_old, vic_old or C.VIC_ORIG)
        C.make(new, btn_new, vic_new or C.VIC_ORIG, **kw)
        pairs.append((new, old))

    btn, vic = C._upd_rows()
    pair("every kind", btn, vic_new=vic, order=("Cover", "VIC", "BTN"), bold_all=True)
    o = [list(r) for r in base]
    o[2][1] = "SX"
    u = [list(r) for r in o]
    u[5][1] = "SO"
    u[6][8] = "99"
    fsx, fo = list(u[2]), list(u[2])
    fsx[1], fo[1], fo[3] = "FSX", "FO", "9"
    pair("split", u[:2] + [fsx, fo] + u[3:], o)
    o = [list(r) for r in base]
    o[2][1] = "FSX"
    fo = list(o[2])
    fo[1], fo[2] = "FO", "05.50"
    merged = [list(r) for r in base]
    merged[2][1] = "SX"
    pair("merged", merged, o[:3] + [fo] + o[3:])
    mo = C._berth_rows([("Berth BI150 06+10MO (2)", "146"), ("Berth BI149 06+10MO (1)", "147")])
    so = C._berth_rows([("Berth BI150 08+56SO (2)", "146"), ("Berth BI149 08+56SO (1)", "147")])
    t_mx, t_mo = list(base[2]), list(base[2])
    t_mx[1], t_mo[1], t_mo[2] = "MX", "MO", "05.50"
    t_mo2 = list(t_mo)
    t_mo2[3] = "9"
    rest = [list(r) for r in base[3:]]
    pair("variants", [list(r) for r in base[:2]] + [t_mo2, t_mx] + rest + so + mo,
         [list(r) for r in base[:2]] + [t_mx, t_mo] + rest + mo + so)
    variants = []
    for days in ("MO", "TO", "WO", "ThO"):
        v = list(base[2])
        v[1] = days
        variants.append(v)
    one = list(base[2])
    one[1], one[3] = "MTWThO", "6"
    pair("merged variants", [list(r) for r in base[:2]] + [one] + rest, [list(r) for r in base[:2]] + variants
         + rest)
    single = [list(r) for r in base]
    for r in single:
        r[1] = ""
    coded = [list(r) for r in base]
    for r in coded:
        r[1] = "WO"
    coded[0][3] = "9"
    pair("single day", coded, single)
    old_nw = [list(r) for r in base] + C._berth_rows([("Berth BI150 06+10MO (2)", "146"),
                                                      ("Berth BI149 06+10MO (1)", "147")])
    for name, lines in (("next workings", [("Berth SU305 05+32MO (1)", "147"), ("Berth LB12 07+00MO (2)", "146")]),
                        ("next working dropped", [("Berth SU305 05+32MO (1)", "147")]),
                        ("next working added", [("Berth BI149 06+10MO (1)", "147"), ("Berth XX9 09+00MO", "149")])):
        pair(name, [list(r) for r in base] + C._berth_rows(lines), old_nw)
    return pairs


def _workings_pairs(d):
    """Platform workings pairs: a platform change on every day tab, and trains cancelled, added, re-formed,
    re-berthed and given other stock, with a changed berthing arrangements section."""
    import workings_fixture as W

    def rich(tab, rows):
        out = []
        for row in rows:
            row = dict(row)
            if row.get("id") == "1W92":
                row["plat"] = "13"
            if row.get("id") == "1L04" and tab in ("MO", "TO"):
                continue
            if row.get("id") == "2F08":
                row["dep"], row["in_id"] = "06+30", "5F09"
            if str(row.get("dest", "")).startswith("Berth BI160"):
                row["dest"] = row["dest"].replace("BI160", "BI161")
            if row.get("id") == "1R06" and tab == "SO":
                row["unit"] = "387"
            out.append(row)
        if tab == "FO":
            out.append(W.r(id="2X99", time="08.15", line="DBS", plat="11", dest="Caterham", cars="8", unit="377",
                           frm="Berth"))
        return out

    W.make_smoke(d)
    pairs = [(os.path.join(d, "wk_b.xlsx"), os.path.join(d, "wk_a.xlsx"))]
    for station in ("victoria", "london bridge", "brighton"):
        old, new = os.path.join(d, station + " old.xlsx"), os.path.join(d, station + " new.xlsx")
        W.make(old, station, footer={"MO": [("Siding 1", "4 car 377"), ("Siding 2", "8 car 387")]})
        W.make(new, station, edit=rich, footer={"MO": [("Siding 1", "4 car 377 + 4 car 377"), ("Siding 3", "spare")]})
        pairs.append((new, old))
    return pairs


@NEEDS_LIBREOFFICE
@pytest.mark.parametrize("part", range(3))
def test_stage14_the_macro_marks_the_changes_the_app_marks(tmp_path, monkeypatch, part):
    """Every pair compared by the macro (in LibreOffice) and by the app: the same changes, in the same order, and
    the same cells filled, struck through and noted. (In three parts, 5.0.91: on a busy PC all of them in one
    LibreOffice took over the 5 minutes a stuck test is given.)"""
    import macro_check_fn1
    own_folders(monkeypatch, tmp_path)
    files = tmp_path / "files"
    files.mkdir()
    pairs = (_cwn_pairs(str(files)) + _workings_pairs(str(files)))[part::3]
    assert len(pairs) >= 4
    got = macro_check_fn1.check_pairs(pairs, str(tmp_path / "run"))
    assert {os.path.basename(p[0]): d for p, d in zip(pairs, got) if d} == {}


def _later_rule_pairs(d):
    """Pairs for the app's rules of 5.0.25 to 5.0.31: a cancelled train at '00.05 +1', one with no day code now split
    by days, an original with no LOC column, the day codes explained on the cover, and nothing in common."""
    import openpyxl
    import test_compare as C
    base = [list(r) for r in C.BTN_ORIG]
    pairs = []

    def pair(name, new_rows, old_rows, cover=("", ""), no_loc=False, order=("Cover", "BTN", "VIC")):
        paths = []
        for kind, rows, words in (("new", new_rows, cover[0]), ("old", old_rows, cover[1])):
            path = os.path.join(d, f"{name} {kind}.xlsx")
            C.make(path, rows, C.VIC_ORIG, order=order if kind == "new" else ("Cover", "BTN", "VIC"))
            wb = openpyxl.load_workbook(path)
            if words:
                wb["Cover"]["A3"] = words
            if kind == "old" and no_loc:
                for ws in wb.worksheets[1:]:
                    ws.delete_cols(len(C.HEAD))
            wb.save(path)
            paths.append(path)
        pairs.append(tuple(paths))

    def days(row, code, **kw):
        out = list(row)
        out[1] = code
        for c, v in kw.items():
            out[{"time": 2, "plat": 3}[c]] = v
        return out
    late = [C.T("2C98BT", "23.50", "5", "Hove", "377/3", "BTN", "311", "", "Berth", "", ""),
            C.T("2C99BT", "00.05 +1", "5", "Seaford", "377/3", "BTN", "312", "", "Berth", "", "")]
    pair("after midnight", base + late[:1], base + late)
    split = [days(base[2], "FO", plat="8"), days(base[2], "MTWThO")]
    pair("no day code", base[:2] + split + base[3:], base)
    pair("no loc", base, base, no_loc=True)
    coded = [days(r, "SX") if r[0] else r for r in base]
    key = "SX = Saturdays excepted, SO \u2013 Saturdays only, SuO: Sundays only"
    week_end = base[:2] + [days(base[2], "FO"), days(base[2], "SO", plat="8")] + coded[3:]
    pair("a key", week_end, base[:2] + [base[2]] + coded[3:], (key, key))
    pair("its own name", base[:2] + [days(base[2], "SO"), days(base[2], "FO", plat="8")] + base[3:], base,
         ("SO \u2013 Saturdays only", "SO \u2013 Saturdays only"))
    pair("two days named", week_end, base, ("MFO - Mondays & Fridays only", "FSX - Fridays and Saturdays excepted"))
    renamed = [(["9" + r[0][1:]] + r[1:]) if r[0] else r for r in base]
    pair("no train in common", renamed, base, order=("Cover", "BTN"))
    return pairs


@NEEDS_LIBREOFFICE
def test_audit5_the_macro_follows_the_apps_later_rules(tmp_path, monkeypatch):
    """Rules the app was given from 5.0.25 to 5.0.31 and the macro was not until 5.0.44: with a train at '+1'
    cancelled, two real CWNs differed in 1,372 places."""
    import openpyxl

    import macro_check
    import macro_check_fn1
    import test_compare as C
    import workings_fixture as W
    from cwn_compare import __version__
    from cwn_compare.model import TWO_KINDS
    from rstools import stpmacro
    own_folders(monkeypatch, tmp_path)
    files = tmp_path / "files"
    files.mkdir()
    pairs = _later_rule_pairs(str(files))
    first = [os.path.basename(n) for n, o in pairs if macro_check_fn1._first_said(n, o)]
    assert first == ["no train in common new.xlsx"]
    got = macro_check_fn1.check_pairs(pairs, str(tmp_path / "run"))
    assert {os.path.basename(p[0]): d for p, d in zip(pairs, got) if d} == {}
    # a CWN and platform workings; and two CWNs with no tab in common
    book, other = W.make(str(files / "workings.xlsx")), str(files / "other.xlsx")
    wb = openpyxl.load_workbook(pairs[0][1])
    del wb["VIC"]
    wb["BTN"].title = "HOV"
    wb.save(other)
    only = str(files / "only.xlsx")
    C.make(only, C.BTN_ORIG, C.VIC_ORIG)
    said = macro_check.run_vba(stpmacro.modules(), [
        ("Front", "SetUp", [__version__, stpmacro.write_data(str(tmp_path))]),
        ("Differences", "CompareWith", [book, only, str(tmp_path / "a.xlsx")]),
        ("Differences", "CompareWith", [other, only, str(tmp_path / "b.xlsx")])], str(tmp_path))
    assert said[1] == TWO_KINDS
    assert said[2].split("\n")[0] == macro_check_fn1._first_said(other, only) != ""


@NEEDS_LIBREOFFICE
def test_phase7_the_macros_notes_go_beside_the_planners_own_column(tmp_path, monkeypatch):
    """(5.0.36, CWN-8 in the macro) Change notes were written over a Remarks column right of the CWN. They go in the
    next free column, as the app's do. And what cannot be compared is said in the app's words, with what to do."""
    import openpyxl

    import macro_check
    import macro_check_fn1
    import test_compare as C
    from cwn_compare import __version__
    from rstools import stpmacro
    own_folders(monkeypatch, tmp_path)
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    btn, vic = C._upd_rows()
    C.make(old, C.BTN_ORIG, C.VIC_ORIG)
    C.make(new, btn, vic)
    wb = openpyxl.load_workbook(new)
    ws = wb["BTN"]
    from cwn_compare.model import parse_sheet
    head = parse_sheet(ws).header_row
    ws.cell(head, 16, "Remarks")
    ws.cell(head + 1, 16, "Agreed with NR")
    wb.save(new)
    made = str(tmp_path / "copy.xlsx")
    said = macro_check.run_vba(stpmacro.modules(), [
        ("Front", "SetUp", [__version__, stpmacro.write_data(str(tmp_path))]),
        ("Differences", "CompareWith", [new, old, made]), ("Differences", "DifferencesLastMarks", []),
        ("Differences", "CompareWith", [new, new, made]),
        ("Differences", "CompareWith", [new, str(tmp_path / "gone.xlsx"), made]),
        ("Differences", "CompareWith", [new, old, made]),
        ("Common", "CouldNot", ["The RSIDs could not be checked", "Disk full"]),
        ("Common", "LockedSaid", ["The", "MO, TO", "marked"]),
        ("Common", "LockedSaid", ["The chart's", "Hove", "marked"])], str(tmp_path), convert=[made])
    notes = {tuple(x.split("\t")[1:4:2]) for x in said[2].splitlines() if x.startswith("note\t")}
    assert notes == {("BTN", "17")}
    rows = [r for ws in openpyxl.load_workbook(made).worksheets
            for r in ws.iter_rows(min_col=16, max_col=17, values_only=True) if any(r)]
    assert ("Remarks", "Change notes") in rows and any(r[0] == "Agreed with NR" for r in rows)
    assert said[3] == ("The two files are the same file, so there is nothing to compare. Choose another file to "
                       "compare with.")
    assert said[4] == ("gone.xlsx could not be found. Check it has not been moved or renamed, then choose it again.\n"
                       + str(tmp_path / "gone.xlsx"))
    assert said[5].startswith("copy.xlsx is there already, so nothing was saved. Move or rename it, then press")
    assert said[6] == ("The RSIDs could not be checked: Disk full. It stopped while writing the change report.\n"
                       "Your own files are as they were. Close any other "
                       "workbooks, then press the button again.")
    do = "Remove the password in Excel (Review > Unprotect Sheet), then press the button again."
    assert said[7:] == [f"The MO, TO tabs are protected with a password, so they were not marked. {do}",
                        f"The chart's Hove tab is protected with a password, so it was not marked. {do}"]
    assert macro_check_fn1.check(new, old, str(tmp_path / "both")) == []
