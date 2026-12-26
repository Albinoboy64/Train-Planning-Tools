"""Check platform workings (cwn_compare.workings_check, stage 14): clashes, trains leaving or arriving past another
in a shared platform, trains too long for the platform and arrivals inside the TPRs' re-occupation margin, on the
made-up workings of tests/workings_fixture.py with trains added to make each fault."""
import gzip
import json
import os

import openpyxl
import pytest

import workings_fixture as wf
from cwn_compare import workings_check as W
from rstools.trackmap import lengths as TL


@pytest.fixture
def data(tmp_path, monkeypatch):
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    TL._CACHE.clear()
    yield tmp_path
    TL._CACHE.clear()


def _keep_tpr(platforms, reoccupy):
    """Victoria's TPR lengths and re-occupation rows, as Settings > Track maps keeps them."""
    os.makedirs(os.path.dirname(TL.store_path()), exist_ok=True)
    with gzip.open(TL.store_path(), "wt", encoding="utf-8") as fh:
        json.dump({"london victoria central": {"name": "London Victoria (Central)", "platforms": platforms,
                                               "berths": {}, "turns": [], "reoccupy": reoccupy}}, fh)
    TL._CACHE.clear()


def _faults(day, rows):
    """Monday's tab gets one train in platform 16 while 1R06 is there, one into 10 a minute after 2F08 leaves,
    and two sharing 12 (12F in front) where the one behind leaves first."""
    if day != "MO":
        return rows
    return rows + [
        wf.r(id="1X01", time="05.30", line="DBF", plat="16", dest="Brighton", cars="4", unit="377", dep="04.30",
             frm="Brighton", due="05.00", in_id="1X00"),
        wf.r(id="1X03", time="07.50", line="DBS", plat="10", dest="Sutton", cars="4", unit="377", dep="07.00",
             frm="Sutton", due="07.21", in_id="1X02"),
        wf.r(id="1X05", time="08.30", line="DBF", plat="12", dest="Horsham", cars="4", unit="377", dep="07.30",
             frm="Horsham", due="08.00", in_id="1X04"),
        wf.r(id="1X07", time="08.50", line="DBF", plat="12F", dest="Littlehampton", cars="4", unit="377",
             dep="07.40", frm="Littlehampton", due="08.10", in_id="1X06"),
    ]


def test_stage14_each_fault_is_found_once_and_marked_on_its_platform_cell(data):
    src = str(data / "Victoria.xlsx")
    wf.make(src, "victoria", edit=_faults)
    out = str(data / "out")
    os.makedirs(out)
    got = W.run(src, out)
    seen = [(W.DAY_NAMES[f.day], f.plat, W.hhmm(f.time), f.kind, f.train, f.other) for f in got.findings]
    assert seen == [("Monday", "16", "05:00", W.CLASH, "1X01", "1R06"),
                    ("Monday", "10", "07:21", W.MARGIN, "1X03", "2F08"),
                    ("Monday", "12", "08:30", W.PAST, "1X05", "1X07")]
    assert got.summary == ("Checked 7 day tabs of the Victoria workings: 1 clash, 1 train leaving past another, "
                           "1 arrival inside the re-occupation margin.")
    assert "Arrives in platform 10 1 minute after 2F08 leaves; the default re-occupation margin is 3 minutes." \
        in [f.detail for f in got.findings]
    assert os.path.basename(got.path) == "Victoria (platform checks).xlsx"
    wb = openpyxl.load_workbook(got.path)
    assert wb.sheetnames[-1] == "Platform Checks"
    mo = wb[next(n for n in wb.sheetnames if n.split()[0] == "MO")]
    marked = {mo.cell(f.row, 4).value: (mo.cell(f.row, 4).fill.fgColor.rgb, mo.cell(f.row, 4).comment.text)
              for f in got.findings}
    assert marked["16"][0] == "00FFC7CE" and marked["10"][0] == "00FFEB9C"
    assert marked["12"][1].startswith("Leaves past a train: Leaves platform 12 at 08:30 while 1X07 stands in front")
    assert [c.value for c in wb["Platform Checks"]["A"] if c.value][-3:] == ["Monday"] * 3
    assert any("no platform lengths are kept for Victoria" in n for n in got.notes)


def test_stage14_the_tprs_give_the_lengths_and_margins_and_a_train_arriving_past(data):
    """With Victoria's TPR kept: 12 is 150 m, so two 4-car 377s (163 m) are too long, and platforms 9 to 12 have a
    4-minute margin. A train arriving in the back part past one already in front is found."""
    _keep_tpr({"12": 150.0}, [["Platforms 9 to 12 and 15 to 19 4*", 4.0], ["Platforms 13 and 14 to/from the Fast "
                                                                         "Line 3", 3.0]])

    def faults(day, rows):
        if day != "MO":
            return rows
        return rows + [
            wf.r(id="1X07", time="08.50", line="DBF", plat="12F", dest="Littlehampton", cars="4", unit="377",
                 dep="07.40", frm="Littlehampton", due="08.10", in_id="1X06"),
            wf.r(id="1X05", time="09.00", line="DBF", plat="12", dest="Horsham", cars="4", unit="377", dep="07.30",
                 frm="Horsham", due="08.20", in_id="1X04"),
            wf.r(id="1X09", time="09.30", line="DBF", plat="12", dest="Horsham", cars="4", unit="377", dep="08.30",
                 frm="Horsham", due="09.03", in_id="1X08")]
    src = str(data / "Victoria.xlsx")
    wf.make(src, "victoria", edit=faults)
    got = W.run(src, str(data))
    seen = [(f.plat, W.hhmm(f.time), f.kind, f.train) for f in got.findings]
    assert seen == [("12", "08:20", W.ARRIVES_PAST, "1X05"), ("12", "08:20", W.LONG, "1X05"),
                    ("12", "09:03", W.MARGIN, "1X09")]
    long = next(f for f in got.findings if f.kind == W.LONG)
    assert long.detail == "With 1X07 the trains in platform 12 are 163 m long; the platform is 150 m."
    assert next(f for f in got.findings if f.kind == W.MARGIN).detail == (
        "Arrives in platform 12 3 minutes after 1X05 leaves; the TPR's re-occupation margin is 4 minutes.")
    assert got.notes == ["Note: No length is held for platforms 10, 14, 15, 16 and 19, so trains there were not "
                         "checked against one."]


def test_the_sectional_appendix_gives_the_lengths_the_tprs_do_not(data):
    """(26 Dec 2026, the owner) Read from the Appendix the planner has added, on that PC only: the platforms the TPRs
    have no length for take its length, those they have keep theirs, and the report says which came from where and
    which have none. The macros' data is not given them."""
    from rstools import stpmacro
    from rstools.network import appendix
    _keep_tpr({"10": 991.0, "12": 992.0}, [])           # (invented lengths, here and below)
    src, out = str(data / "Victoria.xlsx"), str(data / "out")
    os.makedirs(out)
    wf.make(src, "victoria", edit=_faults)
    before = W.run(src, out)
    used = {f.base for sm in W.day_tabs(W.parse_workbook(openpyxl.load_workbook(src))).values()
            for f in W.stays(sm, {}, {})}
    gone = sorted(used - {"10", "12"}, key=int)
    assert f"No length is held for platforms {', '.join(gone[:-1])} and {gone[-1]}, so" in " ".join(before.notes)
    held_back = stpmacro.data_lines()
    book = {"file": "Made up.pdf", "size": 1, "mtime": 1, "pages": 1, "index": {}, "tables": [],
            "lengths": {"Victoria": {"10": 1.0, "16": 2.0}, "Hove": {"9": 1.0}}}
    appendix.save([book])
    after = W.run(src, out)
    kinds = [(f.kind, f.plat) for f in after.findings if f.kind == W.LONG]
    assert kinds == [(W.LONG, "16")] and not any(f.kind == W.LONG for f in before.findings)
    said = "The lengths of platform 16 are the Sectional Appendix's (Made up.pdf), measured ramp to ramp"
    sheet = openpyxl.load_workbook(after.path)["Platform Checks"]
    text = " ".join(str(c.value) for row in sheet.iter_rows(max_row=4) for c in row if c.value)
    assert said in text and said in " ".join(after.notes) and not after.unchecked
    assert stpmacro.data_lines() == held_back


def test_stage14_a_margin_typed_for_platforms_the_tprs_do_not_cover():
    rows = [("Platforms 9 to 12 and 15 to 19 4*", 4.0), ("Platforms 13 and 14 to/from the Fast Line 3", 3.0),
            ("Platforms 13 and 14 to/from the Slow Line 4*", 4.0), ("Same direction 1½", 1.5)]
    assert W.margin_for(rows, "13") == (4.0, "Platforms 13 and 14 to/from the Slow Line 4*")
    assert W.margin_for(rows, "8") == (1.5, "Same direction 1½")
    assert W.margin_for(rows[:3], "8", 2.5) == (2.5, "")
    assert W._platforms_named("All platforms with following moves 2") is None
    assert W._platforms_named("Reoccupation of Platforms 5 or 6 when a change of direction") == {"5", "6"}
    # A row's own minutes are not a platform: 4 is not among 9 to 12 and 15 to 19, so it keeps its own row's 2½.
    assert W._platforms_named("Platforms 9 to 12 and 15 to 19 4*") == {str(n) for n in [9, 10, 11, 12, 15, 16, 17,
                                                                                         18, 19]}
    rows4 = [("Platforms 9 to 12 and 15 to 19 4*", 4.0), ("Reoccupation of Platforms 3 and 4 2½", 2.5)]
    assert W.margin_for(rows4, "4") == (2.5, "Reoccupation of Platforms 3 and 4 2½")


def test_stage14_the_tpr_reader_keeps_platform_re_occupation_rows():
    """A station's 'Platform Re-occupation' table: each row ends with its minutes; a line ending with a platform
    number ('Platforms 13 and 14 to/from the') goes on to the next; a table given twice is kept once."""
    st = (1, 12.0, True, "London Victoria (Central)")
    lines = [st, (1, 10.0, True, "Platform Re-occupation"), (1, 10.0, False, "Platforms 9 to 12 and 15 to 19 4*"),
             (1, 10.0, False, "Platforms 13 and 14 to/from the"), (1, 10.0, False, "Fast Line 3"),
             (1, 10.0, False, "Reoccupation of Platforms 3 and 4"), (1, 10.0, False, "in the same direction 2½"),
             (1, 10.0, True, "Platform Re-occupation"), (1, 10.0, False, "Platforms 9 to 12 and 15 to 19 4*")]
    got = TL.parse_lines(lines)
    assert [s.reoccupy for s in got] == [[("Platforms 9 to 12 and 15 to 19 4*", 4.0),
                                          ("Platforms 13 and 14 to/from the Fast Line 3", 3.0),
                                          ("Reoccupation of Platforms 3 and 4 in the same direction 2½", 2.5)]]
    assert got[0].turns == []
    assert TL.reoccupy_minutes("Platforms 1 and 2 2") == 2 and TL.reoccupy_minutes("Platforms 3 and 4") is None
