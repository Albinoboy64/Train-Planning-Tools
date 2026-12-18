"""The STP macro workbook's function 6 (rstools/stpmacro/vba/RsidRules.bas): RSIDs checked as the app checks them
(rstools/rsid.py), on made-up RSID lists (CSV and Excel) and a made-up VPT. The macro runs in LibreOffice where it is
installed (packaging/macro_check_fn6.py); the app's side runs everywhere."""
import datetime as dt
import sys

import pytest
from stpmacro_support import NEEDS_LIBREOFFICE, own_folders

import macro_check_fn6 as F
import test_rsid as T
import vpt_fixture


def write_xlsx(path, rows):
    """The RSID list as Excel: dates and times as Excel keeps them, the heading under a title row."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["RSID review"])
    ws.append(T.HEAD)
    for r in rows:
        cells = []
        for h in T.HEAD:
            v = r.get(h, "")
            if h in ("From", "To") and v:
                v = dt.datetime.strptime(v, "%d/%m/%Y")
            elif h == "Work Dep" and v:
                v = dt.time(int(v[:2]), int(v[3:5]))
            cells.append(v)
        ws.append(cells)
    wb.save(path)
    return str(path)


def write_vpt(path):
    return vpt_fixture.write(path, "20261213", "20270515", [
        T.vpt_row("1C04BS", "0618  ", "1", 62, 25200),
        T.vpt_row("1B04BS", "0618  ", "2", 62, 25200),
        T.vpt_row("1G20BS", "      ", " ", 62, 32400),
        T.vpt_row("1G21BS", "0211  ", " ", 62, 33000),
        T.vpt_row("1G21BT", "0213  ", " ", 64, 33000),          # (Saturday: another number)
        T.vpt_row("1G25BS", "0211  ", " ", 2, 34000),
        T.vpt_row("1G26BS", "5000  ", " ", 62, 35000),
        T.vpt_row("1G26BS", "5000  ", " ", 62, 35000, plan="P", uid="P1G26"),
        T.vpt_row("5D10BS", "      ", " ", 62, 36000, category="EE"),
        T.vpt_row("1X03BS", "0003  ", " ", 62, 36000, service=T.GX)])


@pytest.fixture
def files(tmp_path, monkeypatch):
    own_folders(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    return tmp_path


def test_stage14_the_app_finds_each_fault_the_macro_is_checked_against(files):
    summary, issues = F.app_issues(write_vpt(files / "plan.vpt"))
    assert summary == "8 of 9 passenger trains have an RSID; 2 errors, 2 to check."
    assert [(i[1], i[2]) for i in issues] == [       # (1G26BS's STP version shares its LTP version's UID: not twice)
        ("No RSID", "1G20BS"), ("Other days", "1G21BT"), ("Used twice", "1G25BS"), ("Range", "1G26BS")]


@NEEDS_LIBREOFFICE
@pytest.mark.parametrize("kind", ["csv", "xlsx", "vpt"])
def test_stage14_the_macro_finds_what_the_app_finds(files, kind):
    if kind == "vpt":
        path, earlier = write_vpt(files / "plan.vpt"), ""
    else:
        path = (T.write_csv if kind == "csv" else write_xlsx)(files / f"rsids.{kind}", T.WORLD)
        earlier = T.write_csv(files / "before.csv", [T.row("SN020000", "1A02BS", "SX", "06:05")])
    assert F.check_file(path, str(files / "out"), earlier) == []
