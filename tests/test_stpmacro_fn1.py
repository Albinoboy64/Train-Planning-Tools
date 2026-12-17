"""The STP macro workbook's function 1 (vba/Differences.bas: compare a CWN or platform workings with an earlier one)
run in LibreOffice beside the app's own comparison on made-up files: the same changes found and the same cells
marked (packaging/macro_check_fn1.py)."""
import os
import sys

import pytest

LIBREOFFICE = r"C:\Program Files\LibreOffice\program\python.exe"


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


@pytest.mark.skipif(not os.path.isfile(LIBREOFFICE),
                    reason="LibreOffice runs the macros here; without it the owner's Excel check covers them")
def test_stage14_the_macro_marks_the_changes_the_app_marks(tmp_path, monkeypatch):
    """Every pair compared by the macro (in LibreOffice) and by the app: the same changes, in the same order, and
    the same cells filled, struck through and noted."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "packaging"))
    import macro_check_fn1
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    files = tmp_path / "files"
    files.mkdir()
    pairs = _cwn_pairs(str(files)) + _workings_pairs(str(files))
    got = macro_check_fn1.check_pairs(pairs, str(tmp_path / "run"))
    assert {os.path.basename(p[0]): d for p, d in zip(pairs, got) if d} == {}
