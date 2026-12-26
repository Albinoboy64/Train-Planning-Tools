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
    assert got.notes[0].startswith("Note: The lengths of platform 12 are the TPRs' (under ")
    assert got.notes[1:] == ["Note: No length is held for platforms 10, 14, 15, 16 and 19, so trains there were not "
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


def _table(*entries):
    return {TL.norm_place(name): TL.StationLengths(name, dict(plats), {"Up Siding": 999} if not plats else {})
            for name, plats in entries}


def test_a_tpr_entry_for_part_of_a_station_gives_its_platforms_lengths():
    """(26 Dec 2026, the owner) A station whose own TPR entry has only its sidings, its platforms under a side, a level
    or a group of platforms: each part gives its own platforms. Every name and length here is invented."""
    table = _table(("Quillby", {}), ("Quillby (Western)", {"1": 991.0, "2": 992.0}),
                   ("Quillby (Northern Side)", {"10": 993.0}), ("Quillby Low Level", {"L": 994.0}),
                   ("Quillby (Platforms 20 to 22)", {"20": 995.0}))
    want = {"1": 991.0, "2": 992.0, "10": 993.0, "L": 994.0, "20": 995.0}
    for place in ("Quillby", "Quillby (N)", "Quillby (W)", "Quillby (Western)", "London Quillby"):
        assert TL.platforms_at(place, table)[0] == want, place
    assert TL.platforms_at("Quillby", table)[1]["10"] == "Quillby (Northern Side)"
    assert TL.platforms_at("Quillby Low Level", table)[0] == {"L": 994.0}        # (nothing of the other level's)
    # The station's own length wins; two parts that disagree on a platform give it none.
    table.update(_table(("Quillby", {"1": 981.0}), ("Quillby (Southern)", {"2": 982.0, "3": 983.0})))
    got, under = TL.platforms_at("Quillby", table)
    assert (got["1"], under["1"], got["3"]) == (981.0, "Quillby", 983.0) and "2" not in got and "2" not in under


@pytest.mark.parametrize("other", ["Quillby (Northshire)", "Quillby Parkway", "Quillby Central", "Quillby East",
                                   "Quillby Road (Western)", "New Quillby (Western)", "Quillby Siding Low Level",
                                   "Quillby (Painted Green)"])
def test_a_different_place_with_a_similar_name_gives_a_station_no_length(other):
    table = _table(("Quillby", {}), (other, {"1": 991.0}))
    assert TL.platforms_at("Quillby", table) == ({}, {})
    assert TL.platforms_at(other, table)[0] == {"1": 991.0}
    part = _table(("Quillby (Western)", {"1": 991.0}))
    for place in ("Quillby Wall Siding", "QUILLBY SIGNAL T999", "Quillby Parkway", "Quillby (Northshire)",
                  "Quillby Jn"):
        assert TL.platforms_at(place, part) == ({}, {}), place


def quillby(monkeypatch, margins=None):
    """The Victoria book's station called Quillby in the TPRs, its lengths under two parts of it: platform 12 (two
    trains share it at a time) is 9 m long, so far too short, in the part the look-up once missed. A place with a
    similar name says 3 m for platform 16. `margins`: {entry: its re-occupation rows}; None as an app that did not read
    them kept the file. All invented."""
    monkeypatch.setitem(W.TPR_NAMES, "Victoria", "Quillby")
    os.makedirs(os.path.dirname(TL.store_path()), exist_ok=True)
    entries = {"Quillby": {}, "Quillby (Western)": {"1": 991.0, "10": 992.0}, "Quillby (Northern)": {"12": 9.0},
               "Quillby Parkway": {"16": 3.0}}
    with gzip.open(TL.store_path(), "wt", encoding="utf-8") as fh:
        json.dump({TL.norm_place(n): {"name": n, "platforms": p, "berths": {} if p else {"Up Siding": 999},
                                      **({} if margins is None else {"reoccupy": margins.get(n, [])})}
                   for n, p in entries.items()}, fh)
    TL._CACHE.clear()


def test_the_workings_check_and_the_macros_take_a_part_of_a_stations_lengths(data, monkeypatch):
    """The TPR's length wins over the Appendix's, which fills a platform the TPRs do not give; the report says which
    came from where; the macros' data holds the TPRs' lengths the check used, and none of the Appendix's."""
    from rstools import stpmacro
    from rstools.network import appendix
    quillby(monkeypatch)
    src, out = str(data / "Victoria.xlsx"), str(data / "out")
    os.makedirs(out)
    wf.make(src, "victoria", edit=_faults)
    before = W.run(src, out)
    assert [f.plat for f in before.findings if f.kind == W.LONG] == ["12F"]
    appendix.save([{"file": "Made up.pdf", "size": 1, "mtime": 1, "pages": 1, "index": {}, "tables": [],
                    "lengths": {"Quillby": {"12": 998.0, "16": 2.0}}}])
    got = W.run(src, out)
    assert [f.plat for f in got.findings if f.kind == W.LONG] == ["16", "12F"]
    sheet = openpyxl.load_workbook(got.path)["Platform Checks"]
    text = " ".join(str(c.value) for row in sheet.iter_rows(max_row=3) for c in row if c.value)
    assert "The lengths of platforms 10 and 12 are the TPRs' (under Quillby (Northern) and Quillby (Western))." in text
    assert "The lengths of platform 16 are the Sectional Appendix's (Made up.pdf)" in text
    assert "No length is held for platforms 14, 15 and 19" in text
    lines = [x for x in stpmacro.data_lines() if x.startswith("length\tVictoria\t")]
    assert lines == ["length\tVictoria\t1\t991", "length\tVictoria\t10\t992", "length\tVictoria\t12\t9"]


MARGINS = {"Quillby (Western)": [("Any platform at all 41", 41.0)],
           "Quillby (Northern)": [("Platforms 12 and 16 43", 43.0), ("Platforms 1 and 12 42", 42.0)],
           "Quillby Parkway": [("Any platform at all 59", 59.0)]}       # (made up: no TPR gives 41 minutes)


def test_a_part_of_a_station_gives_its_own_platforms_their_margins():
    """(26 Dec 2026, the owner) Re-occupation rows under a side of a station: a row for all platforms is for those the
    side lists, and a row naming a platform is not for one another side lists."""
    table = _table(("Quillby", {}), ("Quillby (Western)", {"1": 991.0, "10": 992.0}),
                   ("Quillby (Northern)", {"12": 993.0}), ("Quillby Parkway", {"16": 994.0}))
    for name, rows in MARGINS.items():
        table[TL.norm_place(name)].reoccupy = rows

    def of(place, plat):
        return W.margin_for(W.Margins(place, table).rows(plat), plat)[0]
    for place in ("Quillby", "Quillby (N)"):
        assert [of(place, p) for p in ("1", "10", "12", "16", "20")] == [41.0, 41.0, 43.0, 43.0, W.DEFAULT_MARGIN]
    table[TL.norm_place("Quillby")].reoccupy = [("Any platform at all 42", 42.0)]   # (the station's own: everywhere)
    assert [of("Quillby", p) for p in ("1", "12", "20")] == [42.0, 43.0, 42.0]
    assert of("Quillby Parkway", "3") == 59.0


def test_the_workings_check_and_the_macros_use_a_part_of_a_stations_margins(data, monkeypatch):
    from rstools import stpmacro
    quillby(monkeypatch, MARGINS)
    src, out = str(data / "Victoria.xlsx"), str(data / "out")
    os.makedirs(out)
    wf.make(src, "victoria", edit=_faults)
    got = W.run(src, out)
    late = {(f.plat, f.train): f.detail for f in got.findings if f.kind == W.MARGIN}
    assert late[("10", "1X03")] == ("Arrives in platform 10 1 minute after 2F08 leaves; the TPR's re-occupation margin "
                                    "is 41 minutes.")
    assert not any("re-occupation" in x for x in got.notes + got.unchecked)
    lines = [x for x in stpmacro.data_lines() if x.startswith(("margin\tVictoria\t", "unread\tVictoria\t"))]
    assert lines == ["margin\tVictoria\t1\t41", "margin\tVictoria\t10\t41", "margin\tVictoria\t12\t43",
                     "margin\tVictoria\t16\t43"]
    assert stpmacro.unread_note() == ""


def test_tprs_kept_without_their_margins_are_said_and_what_to_do(data, monkeypatch):
    """A TPR added before the app read re-occupation margins: the run names its headings and says to add it again, not
    that the TPR gives none."""
    from rstools import stpmacro
    quillby(monkeypatch)
    src, out = str(data / "Victoria.xlsx"), str(data / "out")
    os.makedirs(out)
    wf.make(src, "victoria", edit=_faults)
    got = W.run(src, out)
    said = [x for x in got.unchecked if "without re-occupation margins" in x]
    assert said == ["The TPR figures kept for Quillby, Quillby (Northern) and Quillby (Western) were read by an "
                    "earlier version of the app, without re-occupation margins, so 3 minutes was used there. Add the "
                    "Timetable Planning Rules PDFs they came from again on the track map (Maps > Add PDFs...), then "
                    "run this check again."]
    assert f"Note: {said[0]}" in got.notes and not any("give no platform re-occupation" in x for x in got.notes)
    assert "unread\tVictoria\t*\tQuillby, Quillby (Northern) and Quillby (Western)" in stpmacro.data_lines()
    assert stpmacro.unread_note().endswith("(Maps > Add PDFs...), then make the workbook again.")
    # read, and none given: the TPRs' own silence, as before; a part whose platforms no train uses is not asked for
    quillby(monkeypatch, {})
    got = W.run(src, out)
    assert not got.unchecked and any("give no platform re-occupation margin for Victoria" in x for x in got.notes)
    table = _table(("Quillby (Western)", {"1": 991.0}), ("Quillby (Northern)", {"12": 992.0}))
    table[TL.norm_place("Quillby (Western)")].margins_read = False
    assert W.Margins("Quillby", table).unread({"12"}) == [] and W.Margins("Quillby", table).unread({"1"})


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
