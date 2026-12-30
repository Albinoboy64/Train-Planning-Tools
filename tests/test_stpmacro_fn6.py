"""The STP macro workbook's function 6 (rstools/stpmacro/vba/RsidRules.bas): RSIDs checked as the app checks them
(rstools/rsid.py), on made-up RSID lists (CSV and Excel) and a made-up VPT. The macro runs in LibreOffice where it is
installed (packaging/macro_check_fn6.py); the app's side runs everywhere."""
import datetime as dt
import os
import re
import sys

import pytest
import rstools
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
    summary, issues, _unread = F.app_issues(write_vpt(files / "plan.vpt"))
    assert summary == "8 of 9 passenger trains have an RSID; 2 errors, 3 to check."
    assert [(i[1], i[2]) for i in issues] == [       # (1G26BS's STP version shares its LTP version's UID: not twice)
        ("Association", "1B04BS"), ("No RSID", "1G20BS"), ("Other days", "1G21BT"), ("Used twice", "1G25BS"),
        ("Range", "1G26BS")]


def every_rule():
    """Made-up rows breaking each of the later rules (STP, cancellations, date ranges, service groups, time bands),
    with an earlier timetable: (rows, earlier rows)."""
    r, s = T.row, T.stp_rows
    rows = [
        r("SN020800", "1A08BS", "SX", "08:00", uid="P11111"),
        s("", uid="P11111", stp="C"),                                                   # cancelled 4-8 January
        s("SN510000", head="2A08BS", dep="08:10", uid="N22222", stp="N", d="Haywards Heath"),   # not its RSID
        s("SN020800", head="1Z08BS", dep="15:00", uid="N55555", stp="N", o="Lewes", d="Seaford"),  # reused
        r("SN021200", "1A12BS", "SX", "09:00", uid="P33333"),
        s("SN021400", head="1A12BS", dep="09:00", uid="P33333", stp="O"),                # an overlay, changed
        s("SN029000", head="1T90BS", dep="03:00", uid="N44444", stp="N", o="Lewes", d="Seaford"),  # new, LTP range
        dict(r("SN021600", "1A16BS", "SX", "10:00"), To="31/01/2027"),
        dict(r("SN022000", "1A16BS", "SX", "10:00", uid="P1A16X"), From="01/02/2027"),     # another date range
        r("SN020400", "1A04BS", "SX", "06:30", o="Uckfield"),                              # not a group station
        r("SN029800", "1A06BS", "SX", "07:08"),                                            # retimed, changed
        r("SN020200", "1Z02BS", "SX", "06:01"),                                            # new headcode, kept
        r("SN029600", "1G12BS", "SX", "07:00", o="London Victoria", d="Gatwick Airport"),  # time band
        r("", "1G14BS", "SX", "11:00"),
        s("SN021900", head="1A16BS", dep="10:02", uid="N66666", stp="N"),                  # an LTP train's twin
        *T.WORLD[-4:]]                                                                      # the Q paths
    earlier = [r("SN020200", "1A02BS", "SX", "06:00"), r("SN020600", "1A06BS", "SX", "07:00"),
               r("SN027700", "1G14BS", "SX", "11:00"),
               dict(r("SN021600", "1A16BS", "SX", "10:00"), To="31/01/2027"),     # unchanged: each date range its own
               dict(r("SN022000", "1A16BS", "SX", "10:00", uid="P1A16X"), From="01/02/2027")]
    return rows, earlier


def write_vpt_night(path):
    """Portions either side of midnight, one of them missing its first partner, and a cancelled train's number."""
    late, early = T.night_rows()
    return vpt_fixture.write(path, "20261213", "20270515", [
        late, T.changed_dates(early, "20261227", "20270514"),
        T.cancelled(T.vpt_row("2H97BV", "1891  ", " ", 62, 84600)), T.vpt_row("2S97BV", "1891  ", " ", 62, 84600)])


def write_vpt_joins(path):
    return vpt_fixture.write(path, "20261213", "20270515", [
        T.vpt_row("1C04BS", "0618  ", "1", 62, 25200), T.vpt_row("1B04BS", "0618  ", "2", 62, 25200),
        T.vpt_row("1C06BS", "0620  ", " ", 62, 27000), T.vpt_row("1C08BS", "0622  ", "1", 62, 27000),
        T.vpt_row("1B08BS", "0622  ", "2", 62, 27000),
        T.leg("1C04", "HRSH", "T-D"), T.leg("1C06", "HRSH", "-U"), T.leg("1C08", "HRSH", "-UX")])


def test_stage14_every_later_rule_is_found_by_the_app(files):
    rows, earlier = every_rule()
    _summary, issues, _unread = F.app_issues(T.write_csv(files / "every.csv", rows),
                                             T.write_csv(files / "before.csv", earlier))
    kinds = {(i[2], i[1]) for i in issues}
    assert {("2A08BS", "STP"), ("1Z08BS", "Reused"), ("1A12BS", "STP"), ("1T90BS", "STP"), ("1A16BS", "STP"),
            ("1A16BS", "Other days"), ("1A04BS", "Service group"), ("1A06BS", "Changed"), ("1G12BS", "Time band"),
            ("9N05BS", "Q path")} <= kinds
    assert ("1Z02BS", "Changed") not in kinds
    assert sum((i[2], i[1]) == ("1A16BS", "Changed") for i in issues) == 1        # (the STP train alone)
    _summary, issues, _unread = F.app_issues(write_vpt_joins(files / "joins.vpt"))
    assert [(i[1], i[2]) for i in issues] == [("Association", "1B08BS"), ("Association", "1C06BS")]


@NEEDS_LIBREOFFICE
@pytest.mark.parametrize("kind", ["csv", "xlsx", "vpt", "every", "joins", "night", "week"])
def test_stage14_the_macro_finds_what_the_app_finds(files, kind):
    if kind == "vpt":
        path, earlier = write_vpt(files / "plan.vpt"), ""
    elif kind == "joins":
        path, earlier = write_vpt_joins(files / "joins.vpt"), ""
    elif kind == "night":
        path, earlier = write_vpt_night(files / "night.vpt"), ""
    elif kind == "week":
        path, earlier = T.week_list(files / "week.csv"), ""
    elif kind == "every":
        rows, before = every_rule()
        path, earlier = T.write_csv(files / "every.csv", rows), T.write_csv(files / "before.csv", before)
    else:
        path = (T.write_csv if kind == "csv" else write_xlsx)(
            files / f"rsids.{kind}", [*T.WORLD, T.row("SN022200", "1A22BS", "SX", "00:00")])
        earlier = T.write_csv(files / "before.csv", [T.row("SN020000", "1A02BS", "SX", "06:05")])
    assert F.check_file(path, str(files / "out"), earlier) == []


def odd_rows():
    """Rows with dates as Excel or another program may write them, and some that cannot be read."""
    rows = [dict(T.row(f"SN02{n:02d}00", f"1A{n:02d}BS", "SX", "08:00"), From=first, To=last)
            for n, first, last in ((2, "14-Dec-2026", "15 May 2027"), (4, "14-Dec-26", "15-May-27"),
                                   (6, "2026-12-14 00:00:00", "2027-05-15T00:00"), (8, "14/12/26", "15/05/2027"),
                                   (10, "31-Feb-2027", "15/05/2027"), (12, "14 December 2026", "15/05/2027"),
                                   (14, "", "15/05/2027"), (16, "14 Dec 26", "15/05/2027"), (18, "?", "?"),
                                   (20, "tba", "tba"))]
    rows.append(dict(T.row("SN022200", "1A22BS", "SX", "08:00"), Days="weekdays"))
    return rows


@NEEDS_LIBREOFFICE
def test_audit5_the_macro_says_which_rows_it_could_not_read(files):
    """(5.0.25 in the app) Rows with dates in another form were left out without a word, and a file with no GTR
    passenger train said that no errors were found."""
    path = T.write_csv(files / "odd.csv", odd_rows())
    earlier = T.write_csv(files / "before.csv", odd_rows()[4:6] + odd_rows()[:1])
    _summary, _issues, unread = F.app_issues(path, earlier)
    assert [u.split(" the app")[0] for u in unread] == ["6 trains have dates", "1 train has a day code",
                                                        "2 trains in the earlier timetable have dates"]
    assert F.check_file(path, str(files / "out"), earlier) == []
    empty = T.write_csv(files / "ecs.csv", [T.row("", "5A02BS", "SX", "08:00", cat="EE")])
    assert F.app_issues(empty)[2] == ["Nothing was checked: there is no GTR passenger train in the file."]
    assert F.check_file(empty, str(files / "out2")) == []
    others = T.write_csv(files / "others.csv", [T.row("", "1A02BS", "SX", "08:00", service="24462000")])
    assert F.app_issues(others)[2] == ["Nothing was checked: there is no GTR passenger train in the file."]
    assert F.check_file(others, str(files / "out3")) == []


def test_audit5_every_macro_function_gives_its_own_result():
    """STK-7: SameJourney set 'Like_', a name it had before, so the macro stopped with a compile error (Option
    Explicit). Every function in the macro's modules sets its own name."""
    folder = os.path.join(os.path.dirname(rstools.__file__), "stpmacro", "vba")
    found = 0
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), encoding="ascii") as fh:
            text = fh.read()
        for func, body in re.findall(r"^\s*(?:Public |Private )?Function (\w+)\(.*?$(.*?)^\s*End Function", text,
                                     re.M | re.S):
            found += 1
            assert re.search(rf"(?:^|\bThen |\bElse |: |\bSet )\s*{func} = ", body, re.M), f"{name}: {func}"
    assert found > 50
