"""A changes sheet (once the TOVR sheet) from Attune's changes report (rstools.timetable.tovr): the report read from
a PDF (wrapped train lines and page furniture), every kind of change worded as the planners word it, a train split
by its days shown as one split row, a day merge, a cancelled train and the one added in its place, the VPT's extra
detail, the operator filter, notes, the list of trains to check, the workbook's layout and the command line.
Synthetic reports, XMLs and VPTs only (CLAUDE.md)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

from rstools.timetable import tovr
import vpt_fixture

REPORT = [
    "Attune Changes Report",
    "Amended: 1A10XX SO 20:33 from Eastbourne to London Victoria (C)",
    "Changes at Pouparts Jn",
    "Journey Time changed from 1'30 to 1'00",
    "Added pass at Battersea Park 22:01:30 UBS",
    "Changes at Battersea Pier Jn.",
    "Line Code changed from UBF to UBS",
    "Changes at London Victoria (C)",
    "Platform changed from 10 to 12",
    "Amended: 1B20XX MO 05:43 from London Victoria (C) to Gatwick Airport",
    "Date Validity changed from 17/05/2027 -> 10/12/2027 SX to 17/05/2027 -> 06/12/2027 MO",
    "Changes at London Victoria (C)",
    "Platform changed from 13 to 14",
    "Page 1 of 2",
    "about:blank 09/12/2026",
    "Additional: 1B20XX MSX 05:43 from London Victoria (C) to Gatwick Airport",
    "Cancelled: 5C30XX ThO 21+03:00 from London Victoria (C) to Stewarts Lane",
    "T&RSMD",
    "Bid / Offer Status changed from OF to CA",
    "Additional: 5C31XX ThO 21+08:00 from London Victoria (C) to Stewarts Lane T&RSMD",
    "Amended: 5D40XX FSX 23+02:00 from Lovers Walk T&R.S.M.D to Hove",
    "Yard Sidings 3-6",
    "Changes at Hove Yard Sidings 3-6",
    "Platform changed from S4 to S5",
    "Amended: 5E50XX MSX 06:34 from Lovers Walk T&R.S.M.D to Brighton",
    "Changes at Lovers Walk T&R.S.M.D",
    "Departure Time changed from 06:42 to 06:34",
    "Amended: 1F60XX SX 09:00 from Brighton to London Victoria (C)",
    "Date Validity changed from 17/05/2027 -> 10/12/2027 SX to 17/05/2027 -> 06/12/2027 MO",
    "Additional: 1F60XX TWThO 09:00 from Brighton to London Victoria (C)",
    "Amended: 2G70XX Su 00+07:00 from Brighton to East Croydon",
    "Changes at Clapham Junction (C)",
    "Activity Code changed from T to T RM",
    "Amended: 1H80XX SX 07:00 from Brighton to London Victoria (C)",
    "Changes at Pouparts Jn",
    "Running Time changed from 3'00 to 3'30",
    "Page 2 of 2",
]


def write_report(path, lines=REPORT):
    """The report as a browser prints it: plain lines of text down each page."""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    y = 800
    for line in lines:
        c.drawString(40, y, line)
        y -= 14
        if line.startswith("about:blank"):
            c.showPage()
            y = 800
    c.showPage()
    c.save()
    return str(path)


def _leg(path_id, order, frm, to, start, end, plat="", stop=True, line=""):
    r = [""] * 30
    r[0], r[1], r[2], r[3], r[4] = "04", path_id, str(order), frm, to
    r[9], r[11], r[19], r[21], r[26] = str(end), str(start), plat, line, "S" if stop else "P"
    return ",".join(r)


def _train(tid, path_id, bits, legs):
    h = [""] * 48
    h[0], h[1], h[2], h[3], h[6], h[12], h[13] = "01", f"{tid:<8}", "20270517", "L", path_id, "20271210", str(bits)
    return [",".join(h)] + [_leg(path_id, i, *leg) for i, leg in enumerate(legs, 1)]


def write_vpt(path):
    """1A10XX passes Clapham and Pouparts on its way to Victoria; 1H80XX stops at Clapham after its retime at
    Pouparts;
    1B20XX's two parts start from different Victoria platforms."""
    t = 20 * 3600 + 33 * 60
    rows = (_train("1A10XX", "1", 64, [("EBOURNE", "CLPHMJC", t, t + 5400), ("CLPHMJC", "POUPRTJ", t + 5400,
                                                                               t + 5460, "", False),
                                       ("POUPRTJ", "VICTRIC", t + 5460, t + 5700, "", False)])
            + _train("1H80XX", "2", 62, [("BRGHTN", "POUPRTJ", 25200, 28800), ("POUPRTJ", "CLPHMJC", 28800, 28900,
                                                                               "", False),
                                         ("CLPHMJC", "VICTRIC", 29000, 29400, "4")])
            + _train("1B20XX", "3", 2, [("VICTRIC", "GTWK", 20580, 22000, "14")])
            + _train("1B20XX", "4", 60, [("VICTRIC", "GTWK", 20580, 22000, "15")])
            + _train("1F60XX", "5", 2, [("BRGHTN", "VICTRIC", 32400, 36000)]))
    return vpt_fixture.write(path, "20270517", "20271210", rows)


@pytest.fixture
def report(tmp_path):
    return write_report(tmp_path / "Attune changes.pdf")


def _by(rows):
    return {(r.tid, r.days): r for r in rows}


def test_the_report_is_read_with_its_wrapped_lines_and_page_furniture_left_out(report):
    got = tovr.parse(tovr.read_lines(report))
    assert [e.tid for e in got] == ["1A10XX", "1B20XX", "1B20XX", "5C30XX", "5C31XX", "5D40XX", "5E50XX", "1F60XX",
                                    "1F60XX", "2G70XX", "1H80XX"]
    assert got[3].dest == "Stewarts Lane T&RSMD" and got[5].dest == "Hove Yard Sidings 3-6"
    assert got[2].items == [] and got[3].time == 21 * 3600 + 3 * 60
    assert all("Page" not in i and "about:blank" not in i for e in got for _a, i in e.items)


def test_every_change_is_worded_as_the_planners_word_it(report):
    rows = _by(tovr.rows_of(tovr.parse(tovr.read_lines(report))))
    assert rows[("1A10XX", "SO")].alteration == ("Retimed from Pouparts Jn, UBS from Battersea Pier Jn, Victoria "
                                                 "platform 12")
    assert (rows[("1A10XX", "SO")].origin, rows[("1A10XX", "SO")].dest) == ("Eastbourne", "Victoria")
    assert rows[("5D40XX", "FSX")].alteration == "Hove Yd siding 5" and rows[("5D40XX", "FSX")].origin == "Lovers Walk"
    assert rows[("5E50XX", "MSX")].alteration == "Starts 8 minutes earlier"
    assert rows[("2G70XX", "SU")].alteration == "Activity Code now T RM (was T) at Clapham Jn"
    assert rows[("2G70XX", "SU")].sheets == ("Sun",) and rows[("1A10XX", "SO")].sheets == ("Sat",)
    assert rows[("2G70XX", "SU")].dest == "E Croydon"
    assert rows[("1H80XX", "SX")].alteration == "Retimed from Pouparts Jn"


def test_a_train_split_by_its_days_is_one_row_under_the_days_it_ran(report):
    rows = tovr.rows_of(tovr.parse(tovr.read_lines(report)))
    split = [r for r in rows if r.tid == "1B20XX"]
    assert len(split) == 1 and split[0].days == "SX" and split[0].sheets == ("SX",)
    assert split[0].alteration == "Day split: MO and MSX. MO Victoria platform 14"
    part = [r for r in rows if r.tid == "1F60XX"]           # Friday is left out of both parts
    assert [(r.days, r.alteration) for r in part] == [("SX", "Day split: MO and TWThO. No longer runs FO")]


def test_a_cancelled_train_and_the_one_added_in_its_place_name_each_other(report):
    rows = _by(tovr.rows_of(tovr.parse(tovr.read_lines(report))))
    assert rows[("5C30XX", "ThO")].alteration == "Cancelled \u2013 replaced by 5C31XX"
    assert rows[("5C31XX", "ThO")].alteration == "Replaces 5C30XX"
    assert rows[("5C30XX", "ThO")].dest == "Stewarts Lane"


def test_days_changed_without_a_split_and_other_changes(tmp_path):
    lines = ["Amended: 1J90XX FSX 06:00 from Brighton to London Victoria (C)",
             "Date Validity changed from 17/05/2027 -> 10/12/2027 SX to 17/05/2027 -> 09/12/2027 FSX",
             "Amended: 1K91XX SX 06:30 from Brighton to London Victoria (C)",
             "Date Validity changed from 17/05/2027 -> 10/12/2027 SX to 04/10/2027 -> 10/12/2027 SX",
             "Changes at Hassocks", "Added stop at Hassocks 06:41:00",
             "Changes at Preston Park", "Removed stop at Preston Park 06:38:00",
             "Amended: 5L92XX SO 10:00 from Brighton to Lovers Walk T&R.S.M.D",
             "Bid / Offer Status changed from CA to OF", "Something new from Attune"]
    rows = _by(tovr.rows_of(tovr.parse(lines)))
    assert rows[("1J90XX", "SX")].alteration == "Now runs FSX"
    assert rows[("1K91XX", "SX")].alteration == ("Re-dated to start 4/10/27, Extra stop at Hassocks, Preston Park "
                                                 "stop removed")
    assert rows[("5L92XX", "SO")].alteration == "Reinstated, Something new from Attune"


def test_the_vpt_words_a_retime_by_the_stops_it_moves_and_compares_a_splits_parts(report, tmp_path):
    vpt = write_vpt(tmp_path / "plan.vpt")
    warnings = []
    rows = _by(tovr.rows_of(tovr.parse(tovr.read_lines(report)), tovr.Plan(vpt), warnings))
    assert rows[("1A10XX", "SO")].alteration.startswith("Retimed arrival at Victoria, UBS from Battersea Pier Jn")
    assert rows[("1H80XX", "SX")].alteration == "Retimed from Pouparts Jn"         # a stop after the retime
    assert rows[("1B20XX", "SX")].alteration == ("Day split: MO and MSX. MO Victoria platform 14. MSX Victoria "
                                                 "platform 15")
    assert any(w.startswith("5D40XX FSX 23.02 is not in the VPT") for w in warnings)
    assert not any(w.startswith(("5C30XX", "1B20XX", "1A10XX")) for w in warnings)   # (cancelled, or found)


def test_the_workbook_has_the_changes_sheet_layout(report, tmp_path):
    import openpyxl
    res = tovr.run(report, "", str(tmp_path), "TOVR 1")
    assert res.path == str(tmp_path / "TOVR 1.xlsx")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames == ["Summary", "SX", "Sat", "Sun"]
    assert wb["Summary"]["A2"].value == "Changes report: Attune changes.pdf." and wb.active.title == "Summary"
    for ws in wb.worksheets[1:]:
        assert [c.value for c in ws[1]] == list(tovr.HEADINGS)
        assert ws.freeze_panes == "A2" and ws["A1"].font.bold and ws["A1"].font.name == "Calibri"
        assert ws.column_dimensions["F"].width == pytest.approx(93.3)
    sx = [[c.value for c in row] for row in wb["SX"].iter_rows(min_row=2)]
    assert sx[0] == ["1B20XX", "SX", "05.43", "Victoria", "Gatwick", "Day split: MO and MSX. MO Victoria platform 14",
                     None]
    assert [r[0] for r in sx] == sorted(r[0] for r in sx)
    assert wb["SX"]["C2"].number_format == "@" and wb["SX"]["F2"].alignment.wrap_text
    assert "2 day splits" in res.summary and "1 cancelled" in res.summary


def test_the_same_report_gives_the_same_file(report, tmp_path):
    a, b = tovr.run(report, "", str(tmp_path), "a").path, tovr.run(report, "", str(tmp_path), "b").path
    assert _cells(a) == _cells(b)


def _cells(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    return [[[c.value for c in row] for row in ws.iter_rows()] for ws in wb.worksheets]


def test_a_pdf_that_is_not_a_changes_report_is_refused(tmp_path):
    other = write_report(tmp_path / "other.pdf", ["Section 4 possessions", "Nothing here"])
    with pytest.raises(tovr.TovrError, match="No Amended, Additional or Cancelled trains"):
        tovr.run(other, "", str(tmp_path))
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 not really")
    with pytest.raises(tovr.TovrError, match="could not be read"):
        tovr.run(str(bad), "", str(tmp_path))


def make_smoke(folder):
    """The exe smoke test's files (build_windows.bat, the workflow): changes.pdf and changes.vpt."""
    os.makedirs(folder, exist_ok=True)
    write_report(os.path.join(folder, "changes.pdf"))
    write_vpt(os.path.join(folder, "changes.vpt"))


def test_the_command_line_makes_the_changes_sheet(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), "--vpt", str(tmp_path / "changes.vpt"),
              "--out", str(tmp_path), "--name", "tovr"])
    out = capsys.readouterr().out
    assert (tmp_path / "tovr.xlsx").is_file() and "rows on the changes sheet" in out and "Warning: 5D40XX" in out
    with pytest.raises(SystemExit) as caught:
        cli.main(["changes-sheet", "--report", str(tmp_path / "changes.vpt")])
    assert caught.value.code == 2 and "--report takes .pdf files" in capsys.readouterr().err


def test_the_timing_tools_rules_for_the_task(tmp_path):
    from rstools.timetable import choices
    pdf, vpt = str(tmp_path / "c.pdf"), str(tmp_path / "c.vpt")
    assert choices.drop_route([pdf, vpt], choices.TOVR) == "tovr"
    placed = choices.place_tovr([vpt, pdf])
    assert placed.files == {"report": pdf, "vpt": vpt} and placed.mode == choices.TOVR
    assert choices.place_tovr([str(tmp_path / "x.docx")]).warning == choices.TOVR_DROP
    assert choices.check_tovr({"report": "", "vpt": ""}) == "Choose the Attune changes report."
    write_report(pdf)
    assert choices.check_tovr({"report": pdf, "vpt": ""}) == ""
    look = choices.layout(choices.TOVR, "timetables")
    assert look.section == "tovr" and not look.formats and look.run_text == "Create changes sheet"
    state = {**choices.defaults(), "mode": choices.TOVR, "tv_report": pdf}
    assert choices.files_in_state(state) == [pdf]
    assert choices.name_hint(choices.TOVR, "", "", "", "", state) == "c \u2013 Changes sheet"
    assert choices.from_saved(choices.saved_state(state), choices.defaults())["tv_report"] == pdf


def _hourly_report():
    """Five Brighton to Victoria trains every 30 minutes moved to platform 13F, one of them with a retime too, and
    a train on another route with the same change."""
    lines = []
    for n, t in enumerate(("09:09", "09:39", "10:09", "10:39", "11:09")):
        lines += [f"Amended: 1W{15 + 2 * n}XX SX {t} from Brighton to London Victoria (C)",
                  "Changes at London Victoria (C)", "Platform changed from 13 to 13F"]
    lines[4:4] = ["Changes at Pouparts Jn", "Running Time changed from 3'00 to 3'30"]     # 1W17XX is retimed too
    lines += ["Amended: 1X10XX SX 09:30 from Gatwick Airport to London Victoria (C)", "Changes at London Victoria (C)",
              "Platform changed from 13 to 13F"]
    return lines


def test_a_standard_hour_change_is_merged_into_one_row():
    rows = tovr.merge_hours(tovr.rows_of(tovr.parse(_hourly_report())))
    assert [(r.tid, r.time, r.until) for r in rows if r.until is not None] == [
        ("1W19XX-1W23XX", 10 * 3600 + 9 * 60, 11 * 3600 + 9 * 60)]
    merged = next(r for r in rows if r.until is not None)
    assert merged.alteration == "Victoria platform 13F. Every 30 minutes, 3 trains: 1W19XX, 1W21XX, 1W23XX"
    assert len(merged.entries) == 3
    left = sorted(r.tid for r in rows if r.until is None)          # 09.09 is 30 minutes before 1W17XX, not 1W19XX
    assert left == ["1W15XX", "1W17XX", "1X10XX"]
    assert tovr._cells(merged)[2] == "10.09-11.09"


def test_a_split_or_a_replacement_is_never_merged(report):
    rows = tovr.rows_of(tovr.parse(tovr.read_lines(report)))
    assert [(r.tid, r.alteration) for r in tovr.merge_hours(rows)] == [(r.tid, r.alteration) for r in rows]


def _bid_vpt(path, extra=()):
    """A VPT of just the bid's trains: those the report has, and `extra` ones it does not."""
    rows = []
    for i, (tid, bits, start) in enumerate([("1A10XX", 64, 20 * 3600 + 33 * 60), ("1B20XX", 2, 20580),
                                            ("1B20XX", 60, 20580), ("1F60XX", 2, 32400), ("1F60XX", 28, 32400),
                                            ("5D40XX", 30, 23 * 3600 + 2 * 60), ("5E50XX", 60, 6 * 3600 + 34 * 60),
                                            ("2G70XX", 1, 7 * 60), ("1H80XX", 62, 25200), *extra], 1):
        rows += _train(tid, str(i), bits, [("BRGHTN", "VICTRIC", start, start + 3600)])
    return vpt_fixture.write(path, "20270517", "20271210", rows)


def test_the_vpt_check_says_why_the_counts_differ_and_lists_trains_with_no_entry(report, tmp_path):
    vpt = _bid_vpt(tmp_path / "bid.vpt", [("9Z99XX", 62, 30000)])
    entries = tovr.parse(tovr.read_lines(report))
    plan = tovr.Plan(vpt)
    rows = tovr.rows_of(entries, plan)
    lines = tovr.coverage(rows, plan, entries)
    assert lines[0] == f"The VPT has 10 trains and the changes sheet {len(rows)} rows."
    assert "2 day splits: each puts the two parts the VPT has on one row (2 rows fewer)." in lines
    assert "2 rows are for trains the VPT does not have (1 cancelled, 1 added or amended): 2 rows more." in lines
    assert "1 train in the VPT is not in the changes report, so it has no row (1 row fewer)." in lines
    assert lines[-1] == "No entry: 9Z99XX SX 08.20 Brighton to Victoria is in the VPT but not in the changes report."
    assert 10 - 2 + 2 - 1 == len(rows)                     # the terms add up to the rows
    full = tovr.coverage(rows, plan, [])
    assert not any(line.startswith("No entry") for line in tovr.coverage(rows, tovr.Plan(_bid_vpt(
        tmp_path / "all.vpt")), entries))
    assert full                                             # (a check with no entries still answers)


def test_a_whole_plan_vpt_is_noticed_not_listed(report, tmp_path):
    many = [(f"9Z{n:02d}XX", 62, 30000 + n) for n in range(60)]
    plan = tovr.Plan(_bid_vpt(tmp_path / "plan.vpt", many))
    entries = tovr.parse(tovr.read_lines(report))
    lines = tovr.coverage(tovr.rows_of(entries, plan), plan, entries)
    assert any("holds far more than the report's trains" in line for line in lines)
    assert not any(line.startswith("No entry") for line in lines)


def _tracker(path):
    """A tracker in the planners' layout: rows already on it, a formatted blank tail and a stray cell far down."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SX"
    ws.append(list(tovr.HEADINGS))
    ws.append(["1A01XX", "SX", "06.00", "Brighton", "Victoria", "Victoria platform 12", "Signaller request"])
    ws.append(["1B20XX", "SX", "05.43", "Victoria", "Gatwick", "Day split: MO and MSX. MO Victoria platform 14", None])
    ws.append(["1H80XX", "SX", "07.00", "Brighton", "Victoria", "Gatwick platform 2", None])
    ws["A2"].fill = PatternFill("solid", fgColor="FFFFFF00")
    ws["F2"].font = Font(name="Arial", size=10, italic=True)
    ws.column_dimensions["F"].width = 80
    ws["E900"] = "Brighton"                                  # (a stray cell: never written over, never 'the end')
    sat = wb.create_sheet("Sat")
    sat.append(list(tovr.HEADINGS))
    wb.create_sheet("Notes")["A1"] = "Bid sent 1/12"
    wb.save(path)
    return str(path)


def test_adding_to_a_tracker_keeps_everything_it_has(report, tmp_path):
    import openpyxl
    tracker = _tracker(tmp_path / "May 26 tracker.xlsx")
    with open(tracker, "rb") as fh:
        before = fh.read()
    res = tovr.run(report, "", str(tmp_path), "", tracker=tracker)
    with open(tracker, "rb") as fh:
        assert fh.read() == before                                    # the tracker itself is not touched
    assert res.path == str(tmp_path / "May 26 tracker \u2013 updated.xlsx")
    old, new = openpyxl.load_workbook(tracker), openpyxl.load_workbook(res.path)
    assert new.sheetnames == ["SX", "Sat", "Notes", "Sun"]              # a Sun tab added for the Sunday train
    for ws in old.worksheets:
        for (r, c), cell in ws._cells.items():
            got = new[ws.title].cell(r, c)
            assert got.value == cell.value and repr(got.font) == repr(cell.font) and repr(got.fill) == repr(cell.fill)
    sx = new["SX"]
    assert sx.column_dimensions["F"].width == 80 and sx["E900"].value == "Brighton"
    added = [[c.value for c in row] for row in sx.iter_rows(min_row=5, max_row=sx.max_row) if row[0].value]
    assert [r[0] for r in added][:2] == ["1F60XX", "1H80XX"]
    assert "1B20XX" not in [r[0] for r in added]                 # word for word on it already
    assert sx["A5"].font.name == sx["A4"].font.name
    assert new["Sun"]["A1"].value == "TID" and new["Sun"]["A2"].value == "2G70XX"
    assert new["Sat"]["A2"].value == "1A10XX"
    assert "Nothing already on it was changed or removed" in res.summary and "1 row was on it already" in res.summary


def test_a_tracker_that_is_not_one_is_refused(report, tmp_path):
    import openpyxl
    bad = tmp_path / "bad.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "SX"
    wb.active["A1"] = "Not a tracker"
    wb.save(bad)
    with pytest.raises(tovr.TovrError, match="no TID heading"):
        tovr.run(report, "", str(tmp_path), tracker=str(bad))
    with pytest.raises(tovr.TovrError, match=r"\.xlsx"):
        tovr.run(report, "", str(tmp_path), tracker=str(tmp_path / "t.xlsm"))


def test_the_command_line_adds_to_a_tracker_and_merges(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    tracker = _tracker(tmp_path / "t.xlsx")
    cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), "--tracker", tracker, "--merge-hours",
              "--out", str(tmp_path), "--name", "added"])
    assert (tmp_path / "added.xlsx").is_file() and "added to the tracker" in capsys.readouterr().out


def test_the_tracker_box_and_merge_option_in_the_rules(tmp_path):
    from rstools.timetable import choices
    pdf, xl = str(tmp_path / "c.pdf"), str(tmp_path / "May tracker.xlsx")
    assert choices.place_tovr([pdf, xl]).files == {"report": pdf, "tracker": xl}
    assert choices.drop_route([xl], choices.TOVR) == "tovr"
    write_report(pdf)
    assert choices.check_tovr({"report": pdf, "vpt": "", "tracker": ""}) == ""
    assert "could not be found" in choices.check_tovr({"report": pdf, "vpt": "", "tracker": xl})
    state = {**choices.defaults(), "mode": choices.TOVR, "tv_report": pdf, "tv_tracker": xl, "tv_merge": True}
    assert choices.name_hint(choices.TOVR, "", "", "", "", state) == "May tracker \u2013 updated"
    assert choices.from_saved(choices.saved_state(state), choices.defaults())["tv_merge"] is True
    assert choices.from_settings(choices.settings_of(state))["tv_merge"] is True
    assert xl in choices.files_in_state(state)


def test_the_planners_own_words_go_in_other_information(report, tmp_path):
    import openpyxl
    plain = tovr.run(report, "", str(tmp_path), "plain")
    assert all(c.value is None for c in openpyxl.load_workbook(plain.path)["SX"]["G"][1:])
    res = tovr.run(report, "", str(tmp_path), "tagged", other="  TOVR   5 ")
    sx = openpyxl.load_workbook(res.path)["SX"]
    assert sx["G1"].value == "Other information" and {c.value for c in sx["G"][1:]} == {"TOVR 5"}
    added = tovr.run(report, "", str(tmp_path), "", tracker=_tracker(tmp_path / "t.xlsx"), other="=bad")
    sx = openpyxl.load_workbook(added.path)["SX"]
    assert sx["G2"].value == "Signaller request"                 # (the tracker's own rows are left as they are)
    assert sx["G5"].value == "'=bad" or str(sx["G5"].value).lstrip("'") == "=bad"


def test_the_note_says_how_to_make_the_report():
    from rstools.timetable import choices
    assert "Compare to previous timetable by date" in choices.TOVR_NOTE and "Print preview" in choices.TOVR_NOTE


def test_report_times_are_read_as_before():
    """Audit 4: the changes report's times are read by rstools.clock (they had a reader of their own); these are
    the results it gave: a working time's '+' is a separator, seconds are optional and anything after is ignored."""
    assert tovr.secs("05:43") == 5 * 3600 + 43 * 60
    assert tovr.secs("23+33:00") == 23 * 3600 + 33 * 60
    assert tovr.secs("22:01:30") == 22 * 3600 + 60 + 30
    assert tovr.secs("00:00") == 0 and tovr.secs("29:59:59") == 29 * 3600 + 59 * 60 + 59
    assert tovr.secs("05:43:3") == tovr.secs("05:43,") == tovr.secs("05:43") and tovr.secs("05+43+10") == 20580
    for bad in ("", "5:43", "05.43", "0543", " 05:43", "ab:cd"):
        with pytest.raises(ValueError):
            tovr.secs(bad)


# ------------------------------------------------------------------------------------------------------ 4.37.7
MERGE = ["Amended: 1M10XX FSX 06:00 from Brighton to London Victoria (C)",
         "Date Validity changed from 17/05/2027 -> 09/12/2027 FSX to 17/05/2027 -> 10/12/2027 SX",
         "Changes at London Victoria (C)", "Platform changed from 13 to 15",
         "Cancelled: 1M10XX FO 06:05 from Brighton to London Victoria (C)",
         "Amended: 2N20XX MO 10:00 from Brighton to Hove",
         "Date Validity changed from 17/05/2027 -> 06/12/2027 MO to 17/05/2027 -> 07/12/2027 MTO",
         "Cancelled: 2N21XX TO 10:10 from Brighton to Hove",
         "Amended: 2P30XX SO 12:00 from Brighton to Hove",
         "Date Validity changed from 22/05/2027 -> 11/12/2027 SO to 16/05/2027 -> 12/12/2027 SSu"]


def test_a_day_merge_is_one_row_under_the_new_days():
    """An FO train cancelled and the FSX one extended to SX: one row, SX vice FSX and FO. A cancelled train of
    another TID on the same route within the quarter hour is named; days gained with nothing cancelled are said."""
    warnings = []
    rows = _by(tovr.rows_of(tovr.parse(MERGE), None, warnings))
    row = rows[("1M10XX", "SX")]
    assert row.alteration == ("Day merge: now runs SX vice FSX and FO. Victoria platform 15. FO started 06.05")
    assert row.sheets == ("SX",) and len(row.entries) == 2 and ("1M10XX", "FO") not in rows
    other = rows[("2N20XX", "MTO")]
    assert other.alteration == "Day merge: now runs MTO vice MO and TO (2N21XX). TO started 10.10"
    assert other.related == ["2N21XX"] and ("2N21XX", "TO") not in rows
    assert rows[("2P30XX", "SO")].alteration == "Now runs SSu"
    assert any(w.startswith("2P30XX SO 12.00 now runs SSu (was SO), but no train") for w in warnings)
    assert all(r.until is None for r in tovr.merge_hours(list(rows.values())))
    assert "1 day merge" not in tovr.kinds_text(list(rows.values())) and "2 day merges" in tovr.kinds_text(
        list(rows.values()))


def test_changes_that_once_slipped_through_are_shown_or_warned():
    lines = ["Amended: 5Q40XX SX 10:00 from Brighton to Hove", "Bid / Offer Status changed from OF to CA",
             "Amended: 5Q41XX SX 11:00 from Brighton to Hove",
             "Reinstated: 5Q42XX SX 12:00 from Brighton to Hove",
             "Additional: 5Q43XX SX 13:00 from Brighton to Hove", "Changes at Hove", "Platform changed from 1 to 2",
             "Additional: 5Q43XX SX 13:00 from Brighton to Hove", "Changes at Hove", "Platform changed from 1 to 2",
             "Page 1 of 3", "Page 3 of 3"]
    warnings = []
    entries = tovr.unique(tovr.parse(lines), warnings)
    rows = _by(tovr.rows_of(entries, None, warnings))
    assert rows[("5Q40XX", "SX")].alteration == "Bid / Offer status now CA (was OF)"
    assert rows[("5Q41XX", "SX")].alteration == "Amended \u2013 no detail in the report"
    assert rows[("5Q42XX", "SX")].alteration == "Reinstated"
    assert len([e for e in entries if e.tid == "5Q43XX"]) == 1
    said = " ".join(warnings)
    for words in ("5Q41XX SX 11.00 is amended, but the report says nothing", "listed as Reinstated",
                  "5Q43XX SX 13.00 is in the report twice", "5Q43XX SX 13.00 is additional, and the report lists"):
        assert words in said, words
    assert tovr.missing_pages(lines) == [2] and tovr.missing_pages(REPORT) == []


def test_a_daily_train_is_on_every_tab_and_days_not_read_are_named():
    """5.0.36: 'Daily', 'SUN' and any code not read all went on the SX tab only, and nothing said so."""
    lines = [f"Additional: 1A0{n}XX {days} 05:02 from Brighton to Hove"
             for n, days in enumerate(["Daily", "SUN", "Su", "SX", "MSX", "MTWThFO", "EWD"], 1)]
    warnings = []
    rows = {r.tid: r.sheets for r in tovr.rows_of(tovr.parse(lines), None, warnings)}
    assert rows == {"1A01XX": ("SX", "Sat", "Sun"), "1A02XX": ("Sun",), "1A03XX": ("Sun",), "1A04XX": ("SX",),
                    "1A05XX": ("SX",), "1A06XX": ("SX",), "1A07XX": ("SX",)}
    assert warnings == ["1A07XX EWD 05.02: its days (EWD) could not be read, so it is on the SX tab only. Check which "
                        "tabs it belongs on."]
    # a Daily train cut to SX with its Saturday part added is one split row, on the tabs of the days it ran
    split = tovr.parse(["Amended: 1B01XX SX 06:00 from Brighton to Hove",
                        "Date Validity changed from 17/05/2027 -> 10/12/2027 Daily to 17/05/2027 -> 10/12/2027 SX",
                        "Additional: 1B01XX SO 06:00 from Brighton to Hove"])
    (row,) = tovr.rows_of(split, None, warnings)
    assert row.sheets == ("SX", "Sat", "Sun") and row.days == "Daily"
    assert row.alteration.startswith("Day split: SX and SO") and len(warnings) == 1


@pytest.mark.parametrize("line", ["Departure Time changed from -- to 05:02:00", "Departure Time changed from 05:01 to",
                                  "Departure Time changed from 05:01 to n/a"])
def test_a_new_start_time_that_cannot_be_read_is_copied_and_named(line):
    """5.0.36: 'from -- to 05:02:00' stopped the whole run, and a line cut short was copied with nothing said."""
    lines = ["Amended: 1A07XX SX 05:02 from Brighton to Hove", "Changes at Brighton", line,
             "Platform changed from 1 to 2",
             "Amended: 1A08XX SX 06:00 from Brighton to Hove", "Changes at Brighton",
             "Departure Time changed from 05:58 to 06:00"]
    warnings = []
    rows = _by(tovr.rows_of(tovr.parse(lines), None, warnings))
    assert rows[("1A07XX", "SX")].alteration == f"Brighton platform 2, Brighton: {line}"
    assert rows[("1A08XX", "SX")].alteration == "Starts 2 minutes later"
    assert warnings == [f"1A07XX SX 05.02: its new start time could not be read, so Alteration has the report's own "
                        f"line ({line}). Check it in Attune."]


def _op_xml(path):
    """1A10XX worked by a 377 (Southern), 1H80XX by a 700 (Thameslink), 5C31XX by a 387/2 (Gatwick Express)."""
    def d(num, res, tid):
        return (f'<unitDiagram id="{num}" type="L" daysrun="1111100"><depot id="XX"/><res id="{res}"/><details>'
                f'<diagMovement><journey origin="BRGHTN" dep="07:00:00" dest="VICTRIC" arr="08:00:00">'
                f'<activity trainid="{tid}" trainKey="{num}"/></journey></diagMovement></details></unitDiagram>')
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<diagramExchange startdate="2027-05-16" enddate="2027-12-11"><trainList>'
                 '<train id="1A10XX" trainKey="1" daysRun="0000010" planType="L" validFrom="2027-05-17" '
                 'validUntil="2027-12-10" bus="false" provisional="false"></train></trainList><unitDiagramList>'
                 + d("1", "377/4", "1A10XX") + d("2", "700/0", "1H80XX") + d("3", "387/2", "5C31XX")
                 + "</unitDiagramList></diagramExchange>")
    return str(path)


def test_the_xml_keeps_the_operators_chosen(report, tmp_path):
    xml = _op_xml(tmp_path / "plan.xml")
    from rstools import attune_xml
    ops = tovr.operators_from(attune_xml.records(xml))
    assert ops["1A10XX"] == {"Southern"} and ops["1H80XX"] == {"Thameslink"} and ops["5C31XX"] == {"Gatwick Express"}
    logged = []
    got = tovr.prepare(report, xml=xml, operators=["Southern", "Gatwick Express"], log=logged.append)
    tids = {r.tid for r in got.rows}
    assert "1H80XX" not in tids and "1A10XX" in tids and got.left_out == 1
    assert "5C30XX" in tids                         # (cancelled: replaced by a Gatwick Express train)
    assert "1B20XX" in tids and any(m.startswith("Note: 1B20XX") for m in logged)     # (not in the XML: kept)
    every = tovr.prepare(report, xml=xml, operators=list(tovr.OPERATORS))
    assert len(every.rows) == len(every.every) and every.left_out == 0
    bad = tmp_path / "bad.xml"
    bad.write_text("<diagramExchange><train", encoding="utf-8")
    with pytest.raises(tovr.TovrError, match="could not be read as an Attune XML"):
        tovr.prepare(report, xml=str(bad), operators=["Southern"])


def test_notes_go_in_their_rows_other_information(report, tmp_path):
    import openpyxl
    got = tovr.prepare(report)
    keys = {tovr.row_key(r): r for r in got.rows}
    key = next(k for k in keys if k.startswith("1A10XX"))
    assert key == "1A10XX SO 20.33"
    res = tovr.run(report, "", str(tmp_path), "noted", other="Bid 5", notes={key: " Driver   request "})
    sat = openpyxl.load_workbook(res.path)["Sat"]
    row = next(r for r in sat.iter_rows(min_row=2, values_only=True) if r[0] == "1A10XX")
    assert row[6] == "Bid 5 \u2013 Driver request"
    assert {r[6] for r in openpyxl.load_workbook(res.path)["SX"].iter_rows(min_row=2, values_only=True)} == {"Bid 5"}
    alone = tovr.run(report, "", str(tmp_path), "note only", notes={key: "=x"})
    cell = next(r for r in openpyxl.load_workbook(alone.path)["Sat"].iter_rows(min_row=2, values_only=True)
                if r[0] == "1A10XX")[6]
    assert str(cell).lstrip("'") == "=x"


def test_a_list_of_trains_is_checked_against_the_sheet_and_attune(report, tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["Headcode", "Note"])
    for tid in ("1A10XX", "1H80", "9Z99XX", "5C30XX", "1B20XX"):
        wb.active.append([f" {tid} ", "x"])
    lst = tmp_path / "bid trains.xlsx"
    wb.save(lst)
    assert tovr.train_ids(str(lst)) == ["1A10XX", "1H80", "9Z99XX", "5C30XX", "1B20XX"]
    csv = tmp_path / "list.csv"
    csv.write_text("TID\n1A10XX,1H80XX\nnot 1A10XXX\n", encoding="utf-8")
    assert tovr.train_ids(str(csv)) == ["1A10XX", "1H80XX"]
    xml = _op_xml(tmp_path / "plan.xml")
    got = tovr.prepare(report, xml=xml, operators=["Southern"], trains=str(lst))
    said = got.trains
    assert said[0].startswith("5 trains in the list to check: 3 trains not on the sheet, 2 trains not in Attune")
    assert "Not on the changes sheet: 9Z99XX (the changes report does not list it)." in said
    assert "Not on the changes sheet: 1H80 (the operator filter left it out)." in said
    assert "Not in Attune: 9Z99XX is in the list but not in the plan's XML or VPT." in said
    assert "Not on the changes sheet: 5C30XX (the operator filter left it out)." in said
    assert not any(x.startswith("Not in Attune: 5C30XX") for x in said)   # (cancelled: gone, as it should be)
    assert "Not in Attune: 1B20XX is in the list but not in the plan's XML or VPT." in said
    alone = tovr.prepare(report, trains=str(lst))
    assert alone.trains[0] == "5 trains in the list to check: 1 train not on the sheet." and not any(
        x.startswith("Not in Attune") for x in alone.trains)
    res = tovr.run(report, "", str(tmp_path), "checked", trains=str(lst))
    assert "1 train not on the sheet" in res.summary
    empty = tmp_path / "empty.txt"
    empty.write_text("nothing here", encoding="utf-8")
    with pytest.raises(tovr.TovrError, match="No TIDs or headcodes"):
        tovr.prepare(report, trains=str(empty))


def test_the_command_line_takes_the_new_name_and_options(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    xml = _op_xml(tmp_path / "plan.xml")
    cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), "--xml", xml, "--operators",
              "southern", "--trains", str(tmp_path / "changes.vpt"), "--out", str(tmp_path), "--name", "cs"])
    out = capsys.readouterr().out
    assert (tmp_path / "cs.xlsx").is_file() and "of other operators left out" in out and "in the list to check" in out
    for argv, said in ((["--operators", "Southern"], "--operators needs --xml"),
                       (["--xml", xml, "--operators", "Northern Rail"], "not a GTR operator: Northern Rail")):
        with pytest.raises(SystemExit) as caught:
            cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), *argv])
        assert caught.value.code == 2 and said in capsys.readouterr().err


def test_the_rules_for_the_new_boxes(tmp_path):
    from rstools.timetable import choices
    pdf, vpt, xml, xl = (str(tmp_path / n) for n in ("c.pdf", "c.vpt", "c.xml", "list.xlsx"))
    assert choices.drop_route([xml, str(tmp_path / "l.csv")], choices.TOVR) == "tovr"
    assert choices.place_tovr([pdf, xml, vpt]).files == {"report": pdf, "vpt": vpt, "xml": xml}
    assert choices.place_tovr([xl], "trains").files == {"trains": xl}
    assert choices.place_tovr([vpt], "trains").files == {"trains": vpt}
    assert choices.place_tovr([xl]).files == {"tracker": xl}                 # (dropped on the page: the tracker)
    assert choices.place_tovr([pdf], "trains").files == {"report": pdf}     # (not a list: placed by its type)
    assert choices.operators_text(["Thameslink", "Southern"]) == "Southern, Thameslink"
    assert choices.operators_text(list(tovr.OPERATORS)) == ""
    assert choices.operators_chosen("") == list(tovr.OPERATORS) == choices.operators_chosen("Nobody")
    state = {**choices.defaults(), "mode": choices.TOVR, "tv_report": pdf, "tv_xml": xml, "tv_trains": xl,
             "tv_ops": "Southern"}
    assert choices.from_settings(choices.settings_of(state))["tv_ops"] == "Southern"
    back = choices.from_saved(choices.saved_state(state), choices.defaults())
    assert (back["tv_xml"], back["tv_trains"], back["tv_ops"]) == (xml, xl, "Southern")
    assert choices.files_in_state(state) == [pdf, xml, xl]
    assert choices.check_tovr({"report": "", "xml": xml}) == "Choose the Attune changes report."


# ------------------------------------------------------------------ 4.37.7: the report read more carefully
def test_a_wrapped_change_a_web_footer_and_hidden_characters_are_read_as_one():
    lines = ["Amended: 1F60XX SX 09:00 from Brighton to London Victoria (C)",
             "Date Validity changed from 17/05/2027 -> 10/12/2027 SX to",
             "https://attune.example/report?id=7",
             "17/05/2027 -> 06/12/2027 MO",
             "Changes at Bright\u00adon",
             "Platform changed from 3 to\u200b 4",
             "Amended: 1Q99XX SX 09:00 frm Brighton to London Victoria (C)"]
    unread: list = []
    entries = tovr.parse(lines, unread)
    e = entries[0]
    said = [" ".join(item) for item in e.items]
    assert len(entries) == 1 and e.tid == "1F60XX"
    assert any("06/12/2027 MO" in c for c in said) and not any("http" in c for c in said)
    assert any("Brighton" in c for c in said) and not any("\u00ad" in c or "\u200b" in c for c in said)
    assert unread and unread[0].startswith("Amended: 1Q99XX")       # (not read as a train: warned, not lost)


# ------------------------------------------------------------------ 4.37.7: against the plan NR already have
def test_a_train_back_as_the_previous_plan_has_it_is_found(report, tmp_path):
    now = write_vpt(tmp_path / "now.vpt")
    old = write_vpt(tmp_path / "old.vpt")
    got = tovr.prepare(report, now, previous=[old])
    by = _by(got.rows)
    assert by[("1H80XX", "SX")].as_before and by[("1H80XX", "SX")].before == "the same as the previous plan"
    assert by[("5C30XX", "ThO")].as_before and "added since, and now cancelled" in by[("5C30XX", "ThO")].before
    assert not by[("1B20XX", "SX")].before                         # (a day split: left to the planner)
    assert got.before[0].startswith("Against the previous plan: 3 rows back as NR already have them")
    with open(old, encoding="latin-1") as fh:
        text = fh.read().replace(",4,", ",5,", 1)                          # (1H80XX's platform at Clapham)
    with open(old, "w", encoding="latin-1", newline="") as fh:
        fh.write(text)
    by = _by(tovr.prepare(report, now, previous=[old]).rows)
    assert not by[("1H80XX", "SX")].as_before
    assert by[("1H80XX", "SX")].before == "differs from the previous plan: platform at Clapham Jn"
    alone = tovr.prepare(report, previous=[old])
    assert any("add the VPT or XML of the plan now as well" in w for w in alone.warnings)
    with pytest.raises(tovr.TovrError, match="not an Attune Voyager plan train export"):
        bad = tmp_path / "bad.vpt"
        bad.write_text("not a vpt", encoding="utf-8")
        tovr.prepare(report, now, previous=[str(bad)])


def test_the_tracker_copy_names_rows_that_can_come_off_and_second_changes(report, tmp_path):
    tracker = _tracker(tmp_path / "tracker.xlsx")
    now, old = write_vpt(tmp_path / "now.vpt"), write_vpt(tmp_path / "old.vpt")
    logged: list = []
    res = tovr.run(report, now, str(tmp_path), "", tracker=tracker, previous=[old], log=logged.append)
    off = [m for m in logged if m.startswith("Can come off the tracker:")]
    assert len(off) == 1 and "1H80XX" in off[0] and "SX" in off[0]
    assert any("second change" in m and "1A01XX" not in m for m in logged)
    assert "can come off" in res.summary


# ------------------------------------------------------------------ 4.37.7: the planner's review, kept
def test_the_review_rewords_leaves_off_and_is_kept_for_the_report(report, tmp_path):
    import openpyxl
    got = tovr.prepare(report)
    keys = [tovr.row_key(r) for r in got.rows]
    a10 = next(k for k in keys if k.startswith("1A10XX"))
    h80 = next(k for k in keys if k.startswith("1H80XX"))
    res = tovr.run(report, "", str(tmp_path), "reviewed", notes={a10: "Driver request"},
                   edits={a10: "Victoria platform 12 =now"}, leave=[h80])
    wb = openpyxl.load_workbook(res.path)
    row = next(r for r in wb["Sat"].iter_rows(min_row=2, values_only=True) if r[0] == "1A10XX")
    assert str(row[5]).lstrip("'") == "Victoria platform 12 =now" and row[6] == "Driver request"
    assert "1H80XX" not in {r[0] for ws in wb.worksheets for r in ws.iter_rows(min_row=2, values_only=True)}
    assert tovr.load_review(report) == {}
    assert tovr.save_review(report, {a10: {"note": "Driver request", "alteration": "", "leave": False},
                                     h80: {"note": "", "alteration": "", "leave": True},
                                     "empty": {"note": "", "alteration": "", "leave": False}})
    kept = tovr.load_review(report)
    assert set(kept) == {a10, h80} and kept[a10]["note"] == "Driver request" and kept[h80]["leave"] is True
    other = write_report(tmp_path / "Another report.pdf", REPORT[:4])
    assert tovr.load_review(other) == {}                                  # (kept for its own report only)


def test_the_operator_column_is_added_when_ticked(report, tmp_path):
    import openpyxl
    xml = _op_xml(tmp_path / "plan.xml")
    res = tovr.run(report, "", str(tmp_path), "ops", xml=xml, operator_column=True)
    sat = openpyxl.load_workbook(res.path)["Sat"]
    head = [c.value for c in sat[1]]
    assert head[-1] == tovr.OPERATOR_HEADING and head[:-1] == list(tovr.HEADINGS)
    row = next(r for r in sat.iter_rows(min_row=2, values_only=True) if r[0] == "1A10XX")
    assert row[-1] == "Southern"
    plain = openpyxl.load_workbook(tovr.run(report, "", str(tmp_path), "plain", xml=xml).path)["Sat"]
    assert [c.value for c in plain[1]] == list(tovr.HEADINGS)
    with pytest.raises(tovr.TovrError):
        tovr.run(report, "", str(tmp_path), "no xml", operator_column=True)


def test_the_command_line_takes_the_previous_plan_and_operator_column(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    old = write_vpt(tmp_path / "old.vpt")
    xml = _op_xml(tmp_path / "plan.xml")
    cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), "--vpt", str(tmp_path / "changes.vpt"),
              "--xml", xml, "--operator-column", "--previous", old, "--out", str(tmp_path), "--name", "pp"])
    assert (tmp_path / "pp.xlsx").is_file() and "previous plan" in capsys.readouterr().out.lower()
    for argv, said in ((["--operator-column"], "--operator-column needs --xml"),
                       (["--previous", old], "--previous needs --vpt or --xml")):
        with pytest.raises(SystemExit) as caught:
            cli.main(["changes-sheet", "--report", str(tmp_path / "changes.pdf"), *argv])
        assert caught.value.code == 2 and said in capsys.readouterr().err


def test_the_rules_take_several_previous_plan_files(tmp_path):
    from rstools.timetable import choices
    from rstools.timetable.choices import SEP
    a, b = tmp_path / "a.xml", tmp_path / "b.cif"
    a.write_text("<x/>", encoding="utf-8")
    b.write_text("HD", encoding="utf-8")
    placed = choices.place_tovr([str(a), str(b)], box="previous")
    assert placed.files == {"previous": SEP.join([str(a), str(b)])}
    files = {"report": write_report(tmp_path / "r.pdf"), "previous": SEP.join([str(a), str(b)])}
    assert choices.check_tovr(files) == ""
    assert "could not be found" in choices.check_tovr({**files, "previous": str(tmp_path / "gone.xml")})
    assert "needs the plan's Attune XML" in choices.check_tovr(files, operator_column=True)
    assert choices.from_settings({"tv_opcol": True})["tv_opcol"] is True
    saved = choices.from_saved({"tv_opcol": True, "tv_previous": str(a)}, choices.defaults())
    assert saved["tv_opcol"] is True and saved["tv_previous"] == str(a)


# ------------------------------------------------------------------ 4.37.7: Side by side
def test_side_by_side_shows_the_same_rows_with_the_previous_plan_beside_them(report, tmp_path):
    from rstools.sidebyside import adapters
    now, old = write_vpt(tmp_path / "now.vpt"), write_vpt(tmp_path / "old.vpt")
    res = adapters.compute("changes", {"a": [report], "xb": [now], "tb": [old]}, {})
    rows = tovr.prepare(report, now, previous=[old]).rows
    assert [i.label for i in res.items] == [f"{r.tid} {r.days} {tovr.hhmm(r.time)}" for r in rows]
    assert res.columns == ["Detail", "Previous plan", "Now"]
    h80 = next(i for i in res.items if i.label.startswith("1H80XX"))
    assert h80.status.startswith("Back as NR have it") and h80.group == "Amended"
    assert any(r.group == "details" and r.cells[1] == r.cells[2] for r in h80.rows)
    groups = {i.group for i in res.items}
    assert {"Day splits", "Cancelled", "Additional", "Amended"} <= groups


def test_the_runs_log_lines_start_warning_or_note_and_count_the_warnings():
    """The window and the command line log the same lines, each starting Warning: or Note: (once *List check:*,
    *VPT check:* and *Previous plan:*), and the window's warning count is the backend's."""
    from rstools.timetable import tovr
    got = tovr.Prepared(rows=[], every=[], entries=[], warnings=["two rows for 1A01"],
                        checked=["No entry for 1B02", "Every train in the VPT is on the sheet."],
                        trains=["Not in Attune: 1C03 is in the list but not in the plan's XML or VPT.",
                                "Every train in the list is on the sheet."],
                        before=["Against the previous plan: 1 row back as NR already have it."])
    lines, nwarn = got.log_lines()
    assert lines == ["Warning: two rows for 1A01",
                     "Warning: Not in Attune: 1C03 is in the list but not in the plan's XML or VPT.",
                     "Note: Every train in the list is on the sheet.",
                     "Note: Against the previous plan: 1 row back as NR already have it."]
    assert nwarn == 2
    lines, nwarn = got.log_lines(vpt_check=True)
    assert lines[1:3] == ["Warning: No entry for 1B02", "Note: Every train in the VPT is on the sheet."]
    assert nwarn == 3
