"""Passenger associations, RSIDs and split dwells (rstools.associations): made-up trains, diagrams and trackers
only."""
import pytest

MON, SAT = "NNYNNNNNN", "NNNNNNNYN"


def leg(o, dep, d, arr):
    return f'<leg origin="{o}" dep="{dep}" dest="{d}" arr="{arr}"/>'


def train(tid, legs, days=MON, key="", plan="L"):
    return (f'<train id="{tid}" trainKey="{key or tid}" daysRun="{days}" planType="{plan}" validFrom="2026-05-17" '
            f'validUntil="2026-12-12">' + "".join(legs) + "</train>")


def move(tid, o, dep, d, arr, coupled=(), key=""):
    cp = "".join(f'<coupled position="{i + 1}"><diagram id="{n}"/><depot id="XX"/></coupled>'
                 for i, n in enumerate(coupled))
    return (f'<diagMovement><journey origin="{o}" dep="{dep}" dest="{d}" arr="{arr}">'
            f'<activity trainid="{tid}" trainKey="{key or tid}"/>{cp}</journey></diagMovement>')


def static(loc, time, act=" "):
    return f'<diagStatic loc="{loc}" time="{time}"><activity id="{act}"/></diagStatic>'


def diagram(num, moves, days=MON, kind="L"):
    return (f'<unitDiagram id="{num}" type="{kind}" daysrun="{days}"><depot id="XX"/><res id="377"/><details>'
            + "".join(moves) + "</details></unitDiagram>")


def write_xml(path, trains, diagrams, start="2026-05-17", end="2026-12-12"):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f'<diagramExchange startdate="{start}" enddate="{end}"><trainList>' + "".join(trains)
                 + '</trainList><locationList><location tiploc="JUNCTN" longDesc="Junction"/></locationList>'
                 + "<unitDiagramList>" + "".join(diagrams) + "</unitDiagramList></diagramExchange>")


def world(path, mark=True, portion_class="1"):
    """1A01 runs ORIGIN - JUNCTN - LONDON. 1B01 runs BRANCH - JUNCTN and attaches to it (diagram 2 joins diagram 1).
    1A02 runs LONDON - JUNCTN - ORIGIN and leaves diagram 2 at JUNCTN, which starts 1B02 JUNCTN - BRANCH."""
    pc = portion_class
    trains = [train("1A01XX", [leg("ORIGIN", "07:00:00", "JUNCTN", "07:20:00"), leg("JUNCTN", "07:25:00", "LONDON",
                                                                                      "08:00:00")]),
              train(f"{pc}B01XX", [leg("BRANCH", "06:50:00", "JUNCTN", "07:15:00")]),
              train("1A02XX", [leg("LONDON", "12:00:00", "JUNCTN", "12:35:00"), leg("JUNCTN", "12:40:00", "ORIGIN",
                                                                                      "13:00:00")]),
              train(f"{pc}B02XX", [leg("JUNCTN", "12:45:00", "BRANCH", "13:10:00")])]
    d1 = diagram("1", [move("1A01XX", "ORIGIN", "07:00:00", "JUNCTN", "07:20:00"),
                       move("1A01XX", "JUNCTN", "07:25:00", "LONDON", "08:00:00", ["1", "2"]),
                       move("1A02XX", "LONDON", "12:00:00", "JUNCTN", "12:35:00", ["1", "2"]),
                       move("1A02XX", "JUNCTN", "12:40:00", "ORIGIN", "13:00:00")])
    d2 = diagram("2", [move(f"{pc}B01XX", "BRANCH", "06:50:00", "JUNCTN", "07:15:00"),
                       static("JUNCTN", "07:15:00", "ATTTT" if mark else " "),
                       move("1A01XX", "JUNCTN", "07:25:00", "LONDON", "08:00:00", ["1", "2"]),
                       move("1A02XX", "LONDON", "12:00:00", "JUNCTN", "12:35:00", ["1", "2"]),
                       static("JUNCTN", "12:35:00", "DETTT" if mark else " "),
                       move(f"{pc}B02XX", "JUNCTN", "12:45:00", "BRANCH", "13:10:00")])
    write_xml(path, trains, [d1, d2])


def test_an_attach_and_a_detach_en_route_are_found(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x)
    got = find(x)
    att, det = sorted(got.assocs, key=lambda a: a.through_time)
    assert (att.kind, att.tiploc, att.through, att.portion) == ("ATT", "JUNCTN", "1A01XX", "1B01XX")
    assert att.days == frozenset({0}) and att.through_time == 7 * 3600 + 25 * 60
    assert att.portion_time == 7 * 3600 + 15 * 60 and att.date_ind == "S"
    assert (det.kind, det.through, det.portion) == ("DET", "1A02XX", "1B02XX")
    assert det.portion_time == 12 * 3600 + 45 * 60 and det.through_time == 12 * 3600 + 40 * 60
    assert att.marked and det.marked and not got.cross_check
    assert got.names["JUNCTN"] == "Junction" and got.dates == ("2026-05-17", "2026-12-12")


def test_empty_stock_is_not_a_passenger_association(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x, portion_class="5")
    assert find(x).assocs == []


def test_a_join_with_no_mark_is_in_the_cross_check(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x, mark=False)
    got = find(x)
    assert len(got.assocs) == 2 and not any(a.marked for a in got.assocs)
    assert any("no ATTTT mark" in line and "1B01XX / 1A01XX at Junction" in line for line in got.cross_check)


def test_trains_that_end_together_or_start_together_are_not_en_route(tmp_path):
    """Two trains both ending at LONDON, their units forming 1C01 from there: a new train, no association."""
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    trains = [train("1A01XX", [leg("ORIGIN", "07:00:00", "LONDON", "08:00:00")]),
              train("1B01XX", [leg("BRANCH", "07:10:00", "LONDON", "08:05:00")]),
              train("1C01XX", [leg("LONDON", "08:30:00", "ORIGIN", "09:30:00")])]
    ds = [diagram("1", [move("1A01XX", "ORIGIN", "07:00:00", "LONDON", "08:00:00"),
                        move("1C01XX", "LONDON", "08:30:00", "ORIGIN", "09:30:00", ["1", "2"])]),
          diagram("2", [move("1B01XX", "BRANCH", "07:10:00", "LONDON", "08:05:00"),
                        move("1C01XX", "LONDON", "08:30:00", "ORIGIN", "09:30:00", ["1", "2"])])]
    write_xml(x, trains, ds)
    assert find(x).assocs == []


def test_a_split_after_midnight_runs_on_the_next_day_and_stp_is_left_out(tmp_path):
    """1A03 leaves LONDON on Monday at 23:50 and splits at JUNCTN at 00:20: the association is the through train's
    (Monday), the portion starts on Tuesday (date indicator N). An STP diagram is not read."""
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    trains = [train("1A03XX", [leg("LONDON", "23:50:00", "JUNCTN", "00:15:00"),
                               leg("JUNCTN", "00:20:00", "ORIGIN", "00:40:00")]),
              train("1B03XX", [leg("JUNCTN", "00:25:00", "BRANCH", "00:50:00")], days="NNNYNNNNN")]
    d2 = diagram("2", [move("1A03XX", "LONDON", "23:50:00", "JUNCTN", "00:15:00", ["1", "2"]),
                       static("JUNCTN", "00:15:00", "DETTT"),
                       move("1B03XX", "JUNCTN", "00:25:00", "BRANCH", "00:50:00")])
    stp = diagram("3", [move("1A03XX", "LONDON", "23:50:00", "JUNCTN", "00:15:00"),
                        move("1B03XX", "JUNCTN", "00:25:00", "BRANCH", "00:50:00")], kind="S")
    write_xml(x, trains, [d2, stp])
    got = find(x)
    (det,) = got.assocs
    assert det.kind == "DET" and det.days == frozenset({0}) and det.date_ind == "N"
    assert det.through_time == 24 * 3600 + 20 * 60 and det.portion_time == 25 * 60
    assert det.marked and det.diagrams == ("XX2",)


def test_an_xml_with_no_diagrams_is_refused(tmp_path):
    from rstools.associations.find import AssociationsError, find
    x = str(tmp_path / "plan.xml")
    write_xml(x, [train("1A01XX", [leg("A", "07:00:00", "B", "08:00:00")])], [])
    with pytest.raises(AssociationsError, match="no LTP unit diagrams"):
        find(x)


# --------------------------------------------------------------------------- VPT headers, the tracker and a run
MON_BIT = 2                                     # VPT days: Sunday = 1, Monday = 2, ... Saturday = 64


def vpt_train(tid, rsid, portion, o, ocrs, otime, d, dcrs, dtime, bits=MON_BIT):
    h = [""] * 48
    h[0], h[1], h[2], h[3], h[6], h[8], h[9] = "01", f"{tid:<8}", "20260517", "L", tid, o, d
    h[12], h[13], h[19], h[20], h[21], h[22] = "20261212", str(bits), ocrs, str(otime), dcrs, str(dtime)
    h[35], h[44] = rsid, portion
    return ",".join(h)


def write_vpt(path, rsids=None):
    """The VPT of world(): RSIDs 1301 on the attach (up, towards London) and 2301 on the detach (down)."""
    r = {"1A01XX": ("1301", "1"), "1B01XX": ("1301", "2"), "1A02XX": ("2301", "1"), "1B02XX": ("2301", "2")}
    r.update(rsids or {})
    trains = [vpt_train("1A01XX", *r["1A01XX"], "ORIGIN", "ORI", 25200, "LONDON", "VIC", 28800),
              vpt_train("1B01XX", *r["1B01XX"], "BRANCH", "BRA", 24600, "JUNCTN", "JUN", 26100),
              vpt_train("1A02XX", *r["1A02XX"], "LONDON", "VIC", 43200, "ORIGIN", "ORI", 46800),
              vpt_train("1B02XX", *r["1B02XX"], "JUNCTN", "JUN", 45900, "BRANCH", "BRA", 47400)]
    with open(path, "w", encoding="latin-1", newline="") as fh:
        fh.write("\r\n".join(["00,VoyagerPlanTrainExport,2,20261126152819,AA,20260517,20261212,"] + trains) + "\r\n")


# A, B, C, D, E, F, G, H, I, J, K, L, M, N, O
WORLD_ROWS = [("1301", "1", "1A01", "X", "07.00", "ORI", "VIC", "JUN", "MO", "MAIN"),
              ("1301", "2", "1B01", "1A01", "06.50", "BRA", "JUN", "JUN", "MO", "ATT"),
              ("2301", "1", "1A02", "X", "12.00", "VIC", "ORI", "JUN", "MO", "MAIN"),
              ("2301", "2", "1A02", "1B02", "12.45", "JUN", "BRA", "JUN", "MO", "DET")]


def write_tracker(path, rows=WORLD_ROWS, grey=(), so=(), sun=()):
    """A tracker workbook: SX / SO / Sun tabs (rows of WORLD_ROWS' shape; `grey` the SX row numbers in grey
    font) and the RSID plan tab."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    wb.remove(wb.active)
    for title, body in (("SX", rows), ("SO", so), ("Sun", sun)):
        ws = wb.create_sheet(title)
        ws.append(["X", "X", "X", "X", 0, "X", "Headcode 1", "Headcode 2", "Time", "Dep", "Dest", "Location",
                   "Days Run", "Train Portion"])
        for n, (rs, portion, hc, partner, time, frm, to, loc, days, kind) in enumerate(body, start=2):
            ws.append([*(list(rs) or [""] * 4), "0", portion, hc, partner, time, frm, to, loc, days, kind])
            if n in grey:
                for c in range(1, 15):
                    ws.cell(n, c).font = Font(color="FF7F7F7F", italic=True)
    plan = wb.create_sheet("SN RSID Plan")
    plan.append(["2nd Digit", "1 (None)", "3 (Split/Att JUN)"])
    wb.save(path)


def files(tmp_path, rows=WORLD_ROWS, rsids=None, **kw):
    x, v, t = (str(tmp_path / n) for n in ("plan.xml", "plan.vpt", "tracker.xlsx"))
    world(x)
    write_vpt(v, rsids)
    write_tracker(t, rows, **kw)
    return t, x, v


def test_vpt_headers_give_the_rsid_portion_and_ends(tmp_path):
    from rstools.timetable.vpt import dates, headers
    v = str(tmp_path / "plan.vpt")
    write_vpt(v)
    (h,) = headers(v)["1B01XX"]
    assert (h.rsid, h.portion, h.origin_crs, h.dest, h.dest_crs) == ("1301", "2", "BRA", "JUNCTN", "JUN")
    assert h.days == frozenset({0}) and h.origin_time == 24600 and h.valid == ("2026-05-17", "2026-12-12")
    assert dates(v) == ("2026-05-17", "2026-12-12")


def test_the_tracker_pairs_each_att_and_det_row_with_its_main_row(tmp_path):
    """A DET row is written through train first, an ATT row portion first: the MAIN row's headcode is the through
    train either way. A 'NOT USED' row that is not greyed out is listed, and read as not in use."""
    from rstools.associations import tracker
    t = str(tmp_path / "t.xlsx")
    write_tracker(t, WORLD_ROWS + [("", "", "NOT USED", "", "", "", "", "JUN", "MO", "DET")])
    trk = tracker.read(t)
    assert sorted(b.key for b in trk.assocs if b.live) == [("SX", "ATT", "JUN", "1A01", "1B01"),
                                                           ("SX", "DET", "JUN", "1A02", "1B02")]
    assert trk.station_digits == {"JUN": "3"}
    assert trk.issues == ["SX row 6: 'NOT USED' is not a headcode, but the row is not greyed out"]


def test_a_tracker_time_that_is_not_a_time_is_listed(tmp_path):
    """Audit 2: the Time column is read with clock.typed_secs, so 05.70 or 27.15 is listed as a tracker issue (it
    was read as 06:10 or 27:15 before) while 1510 and 07:00 still read."""
    from rstools.associations import tracker
    assert [tracker._mins(t) for t in ("07.00", "07:00", "1510", "930", "05.70", "27.15", "x")] == \
        [420, 420, 910, 570, None, None, None]
    t = str(tmp_path / "t.xlsx")
    rows = list(WORLD_ROWS)
    rows[1] = ("1301", "2", "1B01", "1A01", "06.70", "BRA", "JUN", "JUN", "MO", "ATT")
    write_tracker(t, rows)
    assert tracker.read(t).issues == ["SX row 3 (1B01): Time '06.70' is not a time (00.00 to 24.00)"]


def test_a_mistyped_headcode_pairs_with_the_main_row_above(tmp_path):
    from rstools.associations import tracker
    t = str(tmp_path / "t.xlsx")
    rows = list(WORLD_ROWS)
    rows[1] = ("1301", "2", "1B01", "1A91", "06.50", "BRA", "JUN", "JUN", "MO", "ATT")
    write_tracker(t, rows)
    trk = tracker.read(t)
    assert ("SX", "ATT", "JUN", "1A01", "1B01") in [b.key for b in trk.assocs]
    assert any("names 1A91 as the through train, but the MAIN row above it (row 2) is 1A01" in i for i in trk.issues)


def test_a_timetable_that_matches_the_tracker_flags_only_the_split_dwell(tmp_path):
    from rstools.associations import engine
    base, x, v = files(tmp_path)
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in r.changes] == [] and r.rsid == [] and r.tracker_issues == []
    ((e, need),) = r.dwells                             # 1B02 leaves 5 minutes after 1A02: it needs a 5 min dwell
    assert e.a.portion == "1B02XX" and need == 300
    from openpyxl import load_workbook
    wb = load_workbook(r.path)
    assert wb.sheetnames[:6] == ["Summary", "Changes", "RSID issues", "Short dwells", "Cross-check", "Tracker issues"]
    ws = wb["SX"]
    assert ws.cell(1, 16).value == "Check (this run)"
    assert "Short dwell: 1B02 needs a 5 min dwell at JUN (TPS gives 1)" in [ws.cell(r_, 16).value
                                                                           for r_ in range(2, 6)]


def test_new_removed_and_rsid_issues_are_found(tmp_path):
    """The tracker has no attach but an association 1C01 / 1D01 that has gone; the VPT gives 1B01 the wrong
    portion and the detach an RSID numbered for the wrong station."""
    from rstools.associations import engine
    rows = WORLD_ROWS[2:] + [("1301", "1", "1C01", "X", "09.00", "ORI", "VIC", "JUN", "MO", "MAIN"),
                             ("1301", "2", "1D01", "1C01", "08.50", "BRA", "JUN", "JUN", "MO", "ATT")]
    base, x, v = files(tmp_path, rows, {"1B01XX": ("1301", "1"), "1A02XX": ("2501", "1"),
                                        "1B02XX": ("2501", "2")})
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert [(c.kind, c.text) for c in r.changes if c.kind != "Timing"] == [("New", ""), ("Removed", "")]
    texts = [(i.kind, i.text) for i in r.rsid]
    assert ("Portion", "1B01/1A01 at JUN: 1B01XX is the portion train, so its portion should be 2, not 1") in texts
    assert ("Plan", "1B02/1A02 at JUN: RSID 2501's second digit should be 3 for JUN") in texts
    assert ("Tracker", "1B02/1A02 at JUN: the tracker says 2301, the VPT 2501") in texts


def test_the_output_is_the_next_base(tmp_path):
    """A run's output read as the base of the next run of the same timetable finds nothing new."""
    from rstools.associations import engine
    rows = WORLD_ROWS[2:]
    base, x, v = files(tmp_path, rows)
    first = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in first.changes] == ["New"]
    second = engine.run(first.path, x, v, str(tmp_path / "out"))
    assert second.changes == [] and second.path != first.path


def test_a_greyed_association_in_the_timetable_is_back(tmp_path):
    from rstools.associations import engine
    base, x, v = files(tmp_path, grey=(2, 3))
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in r.changes] == ["Back"]


def test_small_hours_trains_are_filed_under_the_night_before():
    """A train starting after midnight Tuesday to Saturday is the night before's (SX); Sunday's stays Sunday."""
    from rstools.associations.check import days_text, service_days
    assert service_days(frozenset({1, 2, 3, 4, 5}), True) == {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}
    assert service_days(frozenset({6}), True) == {6: 6} and service_days(frozenset({5}), False) == {5: 5}
    assert days_text(frozenset(range(5))) == "SX" and days_text(frozenset({6})) == "SUN"
    assert days_text(frozenset({0})) == "MO"


def make_smoke(folder):
    """The exe smoke test's files (build_windows.bat, the workflow): plan.xml, plan.vpt and tracker.xlsx."""
    import os
    os.makedirs(folder, exist_ok=True)
    world(os.path.join(folder, "assoc.xml"))
    write_vpt(os.path.join(folder, "assoc.vpt"))
    write_tracker(os.path.join(folder, "assoc_base.xlsx"), WORLD_ROWS[2:])


def test_the_command_line_saves_the_next_tracker(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    cli.main(["associations", "--base", str(tmp_path / "assoc_base.xlsx"), "--xml", str(tmp_path / "assoc.xml"),
              "--vpt", str(tmp_path / "assoc.vpt"), "--out", str(tmp_path), "--name", "next"])
    out = capsys.readouterr().out
    assert (tmp_path / "next.xlsx").is_file() and "timetable: 1 new; " in out and "0 removed" not in out
    with pytest.raises(SystemExit) as caught:
        cli.main(["associations", "--base", str(tmp_path / "assoc.xml"), "--xml", str(tmp_path / "assoc.xml"),
                  "--vpt", str(tmp_path / "assoc.vpt")])
    assert caught.value.code == 2 and "--base takes .xlsx or .xlsm files" in capsys.readouterr().err


def test_a_vpt_from_another_timetable_is_refused(tmp_path):
    from rstools.associations import engine
    from rstools.associations.find import AssociationsError
    base, x, v = files(tmp_path)
    with open(v, encoding="latin-1", newline="") as fh:
        text = fh.read().replace("20260517,20261212,", "20270516,20271211,", 1)
    with open(v, "w", encoding="latin-1", newline="") as fh:
        fh.write(text)
    with pytest.raises(AssociationsError, match="different timetables"):
        engine.run(base, x, v, str(tmp_path))


def test_live_view_shows_the_same_check(tmp_path):
    """The Side by side task runs the same check: the new attach, the split dwell and nothing else."""
    from rstools.live.adapters import compute
    from rstools.live.model import ADDED, ISSUE
    base, x, v = files(tmp_path, WORLD_ROWS[2:])
    res = compute("associations", {"a": [base], "xa": [x], "xb": [v]})
    assert [(i.group, i.state, i.label) for i in res.items] == [
        ("Changes \u2013 SX", ADDED, "1B01 / 1A01 at JUN"), ("Short dwells \u2013 SX", ISSUE, "1B02 / 1A02 at JUN")]


def _column(path, sheet, col):
    from openpyxl import load_workbook
    ws = load_workbook(path)[sheet]
    return [ws.cell(r, col).value for r in range(2, ws.max_row + 1)]


GONE = [("1301", "1", "1C01", "X", "09.00", "ORI", "VIC", "JUN", "MO", "MAIN"),
        ("1301", "2", "1D01", "1C01", "08.50", "BRA", "JUN", "JUN", "MO", "ATT")]


def test_a_removed_association_goes_straight_to_the_removed_tab(tmp_path):
    """Removed: listed on Changes and moved at once to the end of the Removed tab, where every later run keeps it
    (once)."""
    from rstools.associations import engine
    base, x, v = files(tmp_path, WORLD_ROWS + GONE)
    first = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in first.changes] == ["Removed"]
    assert _column(first.path, "Changes", 11) == ["Moved to the Removed tab"]
    assert "1D01" not in _column(first.path, "SX", 7)
    assert _column(first.path, "Removed", 7) == ["1C01", "1D01"]
    assert _column(first.path, "Removed", 16) == [None, "Removed: not in the 2026-05-17 to 2026-12-12 timetable"]
    second = engine.run(first.path, x, v, str(tmp_path / "out"))
    assert second.changes == [] and _column(second.path, "Removed", 7) == ["1C01", "1D01"]
    assert _column(second.path, "Removed", 16) == _column(first.path, "Removed", 16)


def test_rows_greyed_on_a_hand_made_tracker_go_to_the_removed_tab(tmp_path):
    from openpyxl import load_workbook
    from rstools.associations import engine
    base, x, v = files(tmp_path, WORLD_ROWS + GONE, grey=(6, 7))
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert r.changes == []
    wb = load_workbook(r.path)
    assert wb.sheetnames[6:] == ["SX", "SO", "Sun", "Removed", "SN RSID Plan"]
    assert "1C01" not in _column(r.path, "SX", 7)
    assert _column(r.path, "Removed", 7) == ["1C01", "1D01"]
    assert _column(r.path, "Removed", 16)[1] == "Greyed out on the base tracker (tracker)"
    assert wb["Removed"].cell(2, 7).font.i and wb["Removed"].cell(1, 16).value == "Removed"


def test_the_removed_tab_holds_every_day_and_keeps_each_row_s_day(tmp_path):
    """SX's greyed 1C01 / 1D01 (hand-made) and SO's 1C01 / 1D01 (gone from the timetable) share the Removed tab;
    each keeps its day tab (hidden column), so the next run finds nothing changed."""
    from rstools.associations import engine, tracker
    base, x, v = files(tmp_path, WORLD_ROWS + GONE, grey=(6, 7), so=GONE)
    first = engine.run(base, x, v, str(tmp_path / "out"))
    assert [(c.kind, c.tab) for c in first.changes] == [("Removed", "SO")]
    assert _column(first.path, "Removed", 7) == ["1C01", "1D01", "1C01", "1D01"]
    day = tracker.EXTRA_COL + tracker.EXTRA.index("Day tab")
    assert _column(first.path, "Removed", day) == ["SX", "SX", "SO", "SO"]
    second = engine.run(first.path, x, v, str(tmp_path / "out"))
    assert second.changes == [] and _column(second.path, "Removed", day) == ["SX", "SX", "SO", "SO"]


def test_an_association_on_the_removed_tab_in_the_timetable_is_back(tmp_path):
    from openpyxl import load_workbook
    from rstools.associations import engine
    base, x, v = files(tmp_path, WORLD_ROWS[2:])
    wb = load_workbook(base)
    ws = wb.create_sheet("SX removed")                   # as 3.42.78-79 wrote it: one tab per day
    ws.append(["X", "X", "X", "X", 0, "X", "Headcode 1"] + [""] * 8 + ["Removed"])
    for rs, portion, hc, partner, time, frm, to, loc, days, kind in WORLD_ROWS[:2]:
        ws.append([*rs, "0", portion, hc, partner, time, frm, to, loc, days, kind, "", "Removed: gone"])
    wb.save(base)
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert [(c.kind, c.text) for c in r.changes] == [
        ("Back", "on the tracker's Removed tab, but it is in the timetable")]
    assert "1B01" in _column(r.path, "SX", 7) and _column(r.path, "Removed", 7) == []
    assert "SX removed" not in load_workbook(r.path).sheetnames


def test_notes_new_since_the_base_are_marked(tmp_path):
    """Run on a hand-made tracker: nothing to compare, nothing marked. Run again on that output after taking the
    short dwell off it: the short dwell is new, in bold red on the tracker and marked on its list; the rest not."""
    from openpyxl import load_workbook
    from openpyxl.cell.rich_text import CellRichText
    from rstools.associations import engine, tracker
    base, x, v = files(tmp_path)
    first = engine.run(base, x, v, str(tmp_path / "out"))
    wb = load_workbook(first.path)
    assert wb["Short dwells"].cell(1, 9).value is None              # no 'New since the base' column
    same = engine.run(first.path, x, v, str(tmp_path / "out"))
    wb = load_workbook(same.path, rich_text=True)
    assert wb.sheetnames[:6] == ["Summary", "Changes", "RSID issues", "Short dwells", "Cross-check", "Tracker issues"]
    assert wb["Short dwells"].auto_filter.ref == "A1:I2"
    assert wb["Short dwells"].cell(1, 9).value == tracker.NEW_HEAD and wb["Short dwells"].cell(2, 9).value is None
    assert not any(isinstance(c, CellRichText) for c in _column(same.path, "SX", 16))
    wb = load_workbook(first.path)
    ws = wb["SX"]
    det = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 14).value == "DET")
    ws.cell(det, 16).value = None
    wb["Short dwells"].delete_rows(2)
    wb.save(first.path)
    second = engine.run(first.path, x, v, str(tmp_path / "out"))
    assert "New since the base: notes on 1 tracker row and 1 list row" in second.summary
    wb = load_workbook(second.path, rich_text=True)
    ws = wb["SX"]
    det = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 14).value == "DET")
    cell = ws.cell(det, 16)
    assert isinstance(cell.value, CellRichText) and cell.fill.fgColor.rgb == tracker.FILLS["note"]
    (block,) = [b for b in cell.value if not isinstance(b, str)]
    assert block.text.startswith("Short dwell: 1B02") and block.font.b
    assert wb["Short dwells"].cell(2, 9).value == "New"


def test_a_return_working_is_not_an_association(tmp_path):
    """1B02 is formed of the stock left at JUNCTN and runs back to LONDON, the way 1A02 came in: no association."""
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    trains = [train("1A02XX", [leg("LONDON", "12:00:00", "JUNCTN", "12:35:00"), leg("JUNCTN", "12:40:00", "ORIGIN",
                                                                                    "13:00:00")]),
              train("1B02XX", [leg("JUNCTN", "13:05:00", "LONDON", "13:40:00")])]
    d2 = diagram("2", [move("1A02XX", "LONDON", "12:00:00", "JUNCTN", "12:35:00", ["1", "2"]),
                       move("1B02XX", "JUNCTN", "13:05:00", "LONDON", "13:40:00")])
    write_xml(x, trains, [d2])
    assert find(x).assocs == []


def test_a_new_start_time_is_highlighted_with_the_old_one_beside_it(tmp_path):
    """The tracker says 1B01 starts 06.48; the timetable says 06.50: the time column has 06.50, highlighted, and
    the check column says what it was. An unchanged time (written 0700 on the tracker) is left alone."""
    from openpyxl import load_workbook
    from rstools.associations import engine
    from rstools.associations.tracker import FILLS
    rows = list(WORLD_ROWS)
    rows[0] = ("1301", "1", "1A01", "X", "0700", "ORI", "VIC", "JUN", "MO", "MAIN")
    rows[1] = ("1301", "2", "1B01", "1A01", "06.48", "BRA", "JUN", "JUN", "MO", "ATT")
    base, x, v = files(tmp_path, rows)
    ws = load_workbook(engine.run(base, x, v, str(tmp_path / "out")).path)["SX"]
    by_hc = {(ws.cell(r, 7).value, ws.cell(r, 14).value): r for r in range(2, ws.max_row + 1)}
    att, main = by_hc[("1B01", "ATT")], by_hc[("1A01", "MAIN")]
    assert ws.cell(att, 9).value == "06.50" and ws.cell(att, 9).fill.fgColor.rgb == FILLS["time"]
    assert ws.cell(att, 16).value.startswith("Time was 06.48")
    assert ws.cell(main, 9).fill.fgColor.rgb != FILLS["time"] and not ws.cell(main, 16).value


def test_trains_that_swap_roles_are_not_reported_retimed(tmp_path):
    """The base has 1B01 carrying on and 1A01 joining it; the timetable has them the other way round. That is a
    change, but each train starts when it did, so nothing is retimed."""
    from openpyxl import load_workbook
    from rstools.associations import engine
    rows = [("1301", "1", "1B01", "X", "06.50", "BRA", "JUN", "JUN", "MO", "MAIN"),
            ("1301", "2", "1A01", "1B01", "07.00", "ORI", "VIC", "JUN", "MO", "ATT")] + WORLD_ROWS[2:]
    base, x, v = files(tmp_path, rows)
    r = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in r.changes] == ["Changed"] and "other way round" in r.changes[0].text
    assert not any("Time was" in (t or "") for t in _column(r.path, "SX", 16))
    ws = load_workbook(r.path)["SX"]
    assert all(ws.cell(n, 9).font.b is not True for n in range(2, ws.max_row + 1))


def test_an_association_s_two_trains_with_blank_portions_are_not_a_duplicate(tmp_path):
    from rstools.associations import engine
    base, x, v = files(tmp_path, rsids={"1A01XX": ("1301", ""), "1B01XX": ("1301", "")})
    r = engine.run(base, x, v, str(tmp_path / "out"))
    kinds = [i.kind for i in r.rsid]
    assert "Duplicate" not in kinds and kinds.count("Portion") == 2


def test_each_tab_opens_at_its_top_with_the_header_frozen(tmp_path):
    """The base's own view (its first row shown, its selection) can be below the rows written now: LibreOffice
    then opened the frozen pane there. Each tab opens at A2 under a frozen header, and only the first tab is
    selected."""
    from openpyxl import load_workbook
    from openpyxl.worksheet.views import Selection
    from rstools.associations import engine
    base, x, v = files(tmp_path)
    wb = load_workbook(base)
    for ws in wb.worksheets:
        ws.sheet_view.topLeftCell = "A75"
        ws.sheet_view.selection = [Selection(activeCell="G442", sqref="G442:G443")]
    wb["SN RSID Plan"].sheet_view.tabSelected = True
    wb.save(base)
    out = load_workbook(engine.run(base, x, v, str(tmp_path / "out")).path)
    for ws in out.worksheets:
        assert bool(ws.sheet_view.tabSelected) == (ws is out.worksheets[0]), ws.title
        if ws.title == "SN RSID Plan":
            continue
        assert ws.sheet_view.topLeftCell is None and ws.freeze_panes == "A2", ws.title
        assert [s.activeCell for s in ws.sheet_view.selection] == ["A2"], ws.title


# --------------------------------------------------------------------------- LOW-148: formulas and ranges kept
def test_the_next_tracker_keeps_the_bases_formulas_validations_and_formats(tmp_path):
    """LOW-148: the base is read with its formulas (not the values Excel last saved), and a drop-down list or
    conditional format down a day tab's column reaches the rows the new list adds."""
    from openpyxl import load_workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    from rstools.associations import engine
    base, x, v = files(tmp_path, WORLD_ROWS[2:])
    wb = load_workbook(base)
    wb["SN RSID Plan"]["D1"] = "=1+1"
    ws = wb["SX"]
    last = ws.max_row
    dv = DataValidation(type="list", formula1='"Yes,No"')
    dv.add(f"M2:M{last}")
    ws.add_data_validation(dv)
    ws.conditional_formatting.add(f"N2:N{last}", CellIsRule(operator="equal", formula=['"Split"'],
                                                            fill=PatternFill("solid", fgColor="FFFF00")))
    ws.conditional_formatting.add("A1:A1", CellIsRule(operator="equal", formula=['"X"'],
                                                      fill=PatternFill("solid", fgColor="00FF00")))
    wb.save(base)
    out = engine.run(base, x, v, str(tmp_path / "out"))
    assert [c.kind for c in out.changes] == ["New"]
    got = load_workbook(out.path)
    assert got["SN RSID Plan"]["D1"].value == "=1+1"
    sx = got["SX"]
    assert sx.max_row > last
    ends = [int(str(r).split(":")[-1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
            for d in sx.data_validations.dataValidation for r in d.sqref.ranges]
    assert ends and min(ends) >= sx.max_row
    formats = {str(cf.sqref) for cf in sx.conditional_formatting}
    assert f"N2:N{sx.max_row}" in formats and "A1" in formats      # the header's own format stays on its row


def test_a_workbook_that_is_not_a_tracker_is_refused(tmp_path):
    """Another workbook chosen as the tracker (a CWN, a train list) is refused in plain words, not read as a tracker
    of 0 associations (the user run's T4); a real tracker's run reports its progress."""
    from openpyxl import Workbook

    from rstools.associations import engine
    from rstools.associations.find import AssociationsError
    base, x, v = files(tmp_path)
    other = str(tmp_path / "SNGX SO Proof.xlsx")
    wb = Workbook()
    wb.active.title = "BTN"
    wb.create_sheet("SUO").append(["Train ID", "1A01"])         # (a CWN's station tab named like a day tab)
    wb.save(other)
    with pytest.raises(AssociationsError, match="'SNGX SO Proof.xlsx' is not an associations tracker: it has no "
                                                "SX, SO or Sun tab with the Headcode columns"):
        engine.run(other, x, v, str(tmp_path))
    steps, said = [], []
    res = engine.run(base, x, v, str(tmp_path), log=said.append, progress=lambda f, m: steps.append(m))
    assert steps[0] == "Reading the base tracker..." and steps[-1] == "Saving the tracker..."
    assert said[0].endswith(": 2 associations") and res.summary.startswith("2 associations in the timetable")


def test_a_tracker_time_held_as_a_whole_number_is_read_as_hhmm():
    """1510 typed into a Time cell is the number 1510 to Excel (0030 is 30): it is 15.10, as the text '1510' is,
    not 1510 hours (audit 4). A number with a point stays h.mm, and 1575 is still not a time."""
    from rstools.associations.tracker import _mins, _time
    assert [_time(v) for v in (1510, 537, 30, 2400, 5.37, 5, 1575)] == \
        ["15.10", "05.37", "00.30", "24.00", "05.37", "05.00", "15.75"]
    assert _mins(_time(1510)) == 15 * 60 + 10 and _mins(_time(1575)) is None


def test_a_row_s_days_are_put_on_the_tab_they_belong_to():
    """Read through rstools.days: SuX and FSO span tabs, so neither is Sunday's or the weekday tab's as the
    tracker's own reading had them (audit 4); MX and ThX are within the weekdays, as the tracker writes them."""
    from rstools.associations.tracker import _days_tab
    got = {c: _days_tab(c) for c in ("SX", "SO", "SU", "Sun", "MO", "MX", "TThO", "ThX", "SuX", "FSO", "SSuO", "")}
    assert got == {"SX": "SX", "SO": "SO", "SU": "Sun", "Sun": "Sun", "MO": "SX", "MX": "SX", "TThO": "SX",
                   "ThX": "SX", "SuX": "", "FSO": "", "SSuO": "", "": ""}
