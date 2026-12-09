"""A TOVR sheet from Attune's changes report (rstools.timetable.tovr): the report read from a PDF (wrapped train
lines and page furniture), every kind of change worded as the planners word it, a train split by its days shown as
one split row, a cancelled train and the one added in its place, the VPT's extra detail, the workbook's layout and
the command line. Synthetic reports and VPTs only (CLAUDE.md)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

from rstools.timetable import tovr  # noqa: E402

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
    with open(path, "w", encoding="latin-1", newline="") as fh:
        fh.write("\r\n".join(["00,VoyagerPlanTrainExport,2,20261126152819,AA,20270517,20271210,", *rows]) + "\r\n")
    return str(path)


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
    assert rows[("5C30XX", "ThO")].alteration == "Cancelled - replaced by 5C31XX"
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


def test_the_workbook_has_the_tovr_layout(report, tmp_path):
    import openpyxl
    res = tovr.run(report, "", str(tmp_path), "TOVR 1")
    assert res.path == str(tmp_path / "TOVR 1.xlsx")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames == ["SX", "Sat", "Sun"]
    for ws in wb.worksheets:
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


def test_the_command_line_makes_the_tovr(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    cli.main(["tovr", "--report", str(tmp_path / "changes.pdf"), "--vpt", str(tmp_path / "changes.vpt"),
              "--out", str(tmp_path), "--name", "tovr"])
    out = capsys.readouterr().out
    assert (tmp_path / "tovr.xlsx").is_file() and "trains on the TOVR" in out and "WARNING: 5D40XX" in out
    with pytest.raises(SystemExit) as caught:
        cli.main(["tovr", "--report", str(tmp_path / "changes.vpt")])
    assert caught.value.code == 2 and "--report takes .pdf files" in capsys.readouterr().err


def test_the_timing_tools_rules_for_the_task(tmp_path):
    from rstools.timetable import choices
    pdf, vpt = str(tmp_path / "c.pdf"), str(tmp_path / "c.vpt")
    assert choices.drop_route([pdf, vpt], choices.TOVR) == "tovr"
    placed = choices.place_tovr([vpt, pdf])
    assert placed.files == {"report": pdf, "vpt": vpt} and placed.mode == choices.TOVR
    assert choices.place_tovr([str(tmp_path / "x.xml")]).warning == choices.TOVR_DROP
    assert choices.check_tovr({"report": "", "vpt": ""}) == "Choose the Attune changes report."
    write_report(pdf)
    assert choices.check_tovr({"report": pdf, "vpt": ""}) == ""
    look = choices.layout(choices.TOVR, "timetables")
    assert look.section == "tovr" and not look.formats and look.run_text == "Create TOVR sheet"
    state = {**choices.defaults(), "mode": choices.TOVR, "tv_report": pdf}
    assert choices.files_in_state(state) == [pdf]
    assert choices.name_hint(choices.TOVR, "", "", "", "", state) == "c - TOVR"
    assert choices.from_saved(choices.saved_state(state), choices.defaults())["tv_report"] == pdf
