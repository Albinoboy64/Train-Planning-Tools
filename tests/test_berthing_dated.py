"""A berthing chart over chosen dates (rstools.berthing.dated, 4.60.0), from synthetic Attune XMLs only."""
import datetime as dt
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import dated, engine
from rstools.berthing.stays import Calendar
from test_berthing import base_plan, diagram, train, xml

D = dt.date


@pytest.fixture(autouse=True)
def _own_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))


def _write(path, text):
    path.write_text(text)
    return str(path)


def _units(ws, first_col=3):
    """Each unit cell's text (units and times) on a sheet, by column."""
    out = {}
    for row in ws.iter_rows(min_col=first_col):
        for c in row:
            if isinstance(c.value, str) and c.value[:1] in "(0123456789":
                out.setdefault(c.column, []).append(c.value)
    return out


def test_the_calendar_follows_dates_and_next_day_codes():
    cal = Calendar(dated.days_of(D(2027, 6, 4), D(2027, 6, 10)))
    assert cal.n == 8 and cal.weekday(0) == 4                     # a Friday first
    assert cal.next_day(0, "") == 1                                # the next day
    assert cal.next_day(0, "M") == 3                               # Monday's working: three nights on
    assert cal.next_day(6, "") == 7 and cal.next_day(7, "") is None     # nothing past the last morning
    assert cal.back(0, 1) is None and cal.back(3, 2) == 1
    week = Calendar()
    assert week.next_day(6, "") == 0 and week.gap(6, 0) == 1       # the standard week wraps


def test_a_dated_week_matches_the_standard_chart(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    std = engine.generate([plan], out_dir=str(tmp_path), name="week")
    res = dated.generate([plan], D(2027, 1, 1), D(2027, 1, 8), out_dir=str(tmp_path), name="dated")
    a, b = openpyxl.load_workbook(std.chart), openpyxl.load_workbook(res.chart)
    ws = b["Brighton"]
    heads = [ws.cell(r, c).value for r in range(1, 4) for c in range(3, 21)]
    assert "FRI 01/01 FINISH" in heads and "SAT 02/01 START" in heads and "SAT 09/01 START" in heads
    assert _units(a["Brighton"]) == _units(ws)                     # Friday to Friday: the same cells
    assert "A dated chart of 8 nights" in res.summary or "8 nights" in res.summary


def test_stp_runs_only_on_its_own_dates(tmp_path):
    trains, diagrams = base_plan()
    ltp = _write(tmp_path / "ltp.xml", xml(trains, diagrams))
    s_trains, s_diagrams = base_plan(arrive="03:03:00", plan="S")
    stp = _write(tmp_path / "stp.xml", xml(s_trains, s_diagrams, start="2027-01-05", end="2027-01-05"))
    res = dated.generate([ltp, stp], D(2027, 1, 4), D(2027, 1, 6), out_dir=str(tmp_path), name="stp")
    ws = openpyxl.load_workbook(res.chart)["Brighton"]
    texts = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    assert any("03+03" in t for t in texts)                        # Tuesday's STP arrival
    assert sum("02+02" in t for t in texts) == 2                   # Monday's and Wednesday's LTP ones
    assert "STP" in res.summary


def test_a_timetable_change_ties_the_old_working_to_the_new(tmp_path):
    old_t, old_d = base_plan()
    old = _write(tmp_path / "dec.xml", xml(old_t, old_d, start="2026-12-13", end="2027-05-15"))
    # the new timetable's unit comes in later and leaves on its own working the next morning
    new_t = [train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", "02:45:00", "", "1")]),
             train("2S04BS", "2", [("BRGHTN", "06:10:00", "HOVE", "06:15:00", "1", "")])]
    new_d = [diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", "02:45:00", "5H73BV", "1", [])], "BI10 06:10"),
             diagram(10, "387/3", [("BRGHTN", "06:10:00", "HOVE", "06:15:00", "2S04BS", "2", [])], "Stabld")]
    new = _write(tmp_path / "may.xml", xml(new_t, new_d, start="2027-05-16", end="2027-12-11"))
    res = dated.generate([old, new], D(2027, 5, 14), D(2027, 5, 16), out_dir=str(tmp_path), name="change")
    ws = openpyxl.load_workbook(res.chart)["Brighton"]
    texts = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    assert any("02+02" in t for t in texts) and any("02+45" in t for t in texts)
    assert any("0610" in t for t in texts)                        # Sunday's new working leaves
    assert "across the change" in " ".join(res.notes)


def test_dates_no_file_covers_ask_for_more_files(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    with pytest.raises(dated.NeedsFiles) as got:
        dated.generate([plan], D(2027, 5, 10), D(2027, 5, 20), out_dir=str(tmp_path), name="past")
    assert got.value.missing == [(D(2027, 5, 16), D(2027, 5, 20))]          # the nights asked for, no more
    assert "16/05/2027 to 20/05/2027" in str(got.value) and "Add the Attune XML" in str(got.value)
    assert not os.path.exists(tmp_path / "past.xlsx")


def test_audit5_an_stp_file_does_not_cover_dates_the_ltp_one_does_not(tmp_path):
    """STK-3: an STP file for the next timetable's first week made those nights count as covered, and the chart was
    made with only the units that change in it."""
    ltp = _write(tmp_path / "ltp.xml", xml(*base_plan(), start="2026-12-13", end="2027-05-15"))
    stp = _write(tmp_path / "stp.xml", xml(*base_plan(plan="S"), start="2027-05-16", end="2027-05-22")
                 .replace('type="L"', 'type="S"'))
    with pytest.raises(dated.NeedsFiles) as got:
        dated.generate([ltp, stp], D(2027, 5, 14), D(2027, 5, 18), out_dir=str(tmp_path), name="past")
    assert got.value.missing == [(D(2027, 5, 16), D(2027, 5, 18))]
    assert "The files cover 13/12/2026 to 15/05/2027. An STP file holds only" in str(got.value)
    res = dated.generate([stp], D(2027, 5, 17), D(2027, 5, 19), out_dir=str(tmp_path), name="stp only")
    assert any(w.startswith("Only STP files were given") for w in res.warnings)
    res = dated.generate([ltp], D(2027, 5, 10), D(2027, 5, 12), out_dir=str(tmp_path), name="ltp only")
    assert not any("Only STP files" in w for w in res.warnings)


def test_weekly_sheets_cut_the_period_into_weeks(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    res = dated.generate([plan], D(2027, 1, 6), D(2027, 1, 18), out_dir=str(tmp_path), name="weeks", sheets="both")
    wb = openpyxl.load_workbook(res.chart)
    assert {"Brighton", "Brighton 06.01", "Brighton 08.01", "Brighton 15.01"} <= set(wb.sheetnames)
    assert dated.weeks(dated.days_of(D(2027, 1, 6), D(2027, 1, 18))) == [(0, 3), (2, 10), (9, 13)]
    only = dated.generate([plan], D(2027, 1, 6), D(2027, 1, 18), out_dir=str(tmp_path), name="w2", sheets="weekly")
    assert "Brighton" not in openpyxl.load_workbook(only.chart).sheetnames


def test_wrong_choices_are_refused_in_words(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    with pytest.raises(dated.DatedError, match="the wrong way round"):
        dated.generate([plan], D(2027, 1, 8), D(2027, 1, 1), out_dir=str(tmp_path))
    with pytest.raises(dated.DatedError, match="400 nights"):
        dated.generate([plan], D(2027, 1, 1), D(2028, 6, 1), out_dir=str(tmp_path))


def test_the_window_reads_the_nights_typed():
    from cwn_compare.stock_state import period_dates
    assert period_dates("04/06/2027 to 17/06/2027") == (D(2027, 6, 4), D(2027, 6, 17))
    assert period_dates("04/06/2027") == (D(2027, 6, 4), D(2027, 6, 4))
    for bad, words in (("", "Type the nights"), ("4 June", "not a date"),
                       ("17/06/2027 to 04/06/2027", "the wrong way round")):
        with pytest.raises(ValueError, match=words):
            period_dates(bad)


def test_the_command_line_makes_a_dated_chart(tmp_path, capsys):
    import TrainPlanningTools as app
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    app.berthing_cli(["--xml", plan, "--period", "2027-01-01:2027-01-03", "--sheets", "both", "--out",
                      str(tmp_path), "--name", "cli"])
    assert "Saved:" in capsys.readouterr().out and (tmp_path / "cli.xlsx").exists()
    for args, words in ((["--sheets", "weekly"], "--sheets needs --period"),
                        (["--period", "2027-01-01:2027-01-03", "--split-dates"], "cannot be used with --period")):
        with pytest.raises(SystemExit):
            app.berthing_cli(["--xml", plan, "--out", str(tmp_path), *args])
        assert words in capsys.readouterr().err


def test_audit5_a_chart_to_a_timetables_last_night_needs_no_later_file(tmp_path):
    """Stage 14 review of 4.60.0: the morning after the last night was asked of the files too, so a chart ending on
    a timetable's last night was refused unless the next timetable was given."""
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    res = dated.generate([plan], D(2027, 5, 8), D(2027, 5, 15), out_dir=str(tmp_path), name="whole")
    assert os.path.exists(res.chart) and "8 nights" in res.summary


def test_audit5_units_on_the_morning_after_are_not_counted_and_a_friday_end_has_no_sheet_of_its_own(tmp_path):
    """Stage 14 review of 4.60.0: stays starting on the morning after the last night (not on the chart) were
    counted as units with no next-day working and as stays placed; a period ending on a Friday night gave a
    one-night weekly sheet of that Friday, already the week before's closing night."""
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    res = dated.generate([plan], D(2027, 1, 1), D(2027, 1, 8), out_dir=str(tmp_path), name="fri", sheets="both")
    # (32: the built-in chart has Hove's Up Loop since 5.0.0, Q-029, so BI10 ending at Hove platform 1 is shown)
    assert any(w.startswith("32 units on the chart end a diagram without a next-day working") for w in res.warnings)
    assert dated.weeks(dated.days_of(D(2027, 1, 1), D(2027, 1, 8))) == [(0, 8)]
    names = openpyxl.load_workbook(res.chart).sheetnames
    assert "Brighton 01.01" in names and "Brighton 08.01" not in names


def _sw_cif(path):
    """SW's 1X50 arrives at Brighton platform 7 at 23:00 on weekdays and the unit forms 1X51 at 06:00."""
    import others_fixture as F
    return F.make_cif(path, [
        F.schedule("Z10001", "1X50", "1111100", "SW", [("HOVE", "", "2250", ""), ("BRGHTN", "2300", "", "7")]),
        F.schedule("Z10002", "1X51", "1111100", "SW", [("BRGHTN", "", "0600", "7"), ("HOVE", "0610", "", "")])])


def test_stage14_a_dated_chart_marks_activities_and_rules_on_their_own_dates(tmp_path):
    """The owner (17 Dec 2026): a dated chart has the missing activities and berthing rules too. The plan's
    diagrams have no STABLD, so every unit that ends is filled and listed once, its dates as one run."""
    from rstools.berthing import activities as A, rules as R
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    res = dated.generate([plan], D(2027, 1, 6), D(2027, 1, 18), out_dir=str(tmp_path), name="marks",
                         activity_colours=dict(A.COLOURS), rule_colours=dict(R.RULE_COLOURS))
    wb = openpyxl.load_workbook(res.chart)
    fills = {c.fill.fgColor.rgb[-6:] for row in wb["Brighton"].iter_rows() for c in row
             if c.value and c.fill.fill_type == "solid"}
    notes = [str(c.value) for c in wb["Notes"]["A"] if c.value]
    cover = [str(c.value) for row in wb["Cover"].iter_rows() for c in row if c.value]
    assert A.COLOURS["stabled"] in fills
    assert "Missing activities and berthing rules broken:" in notes
    line = next(n for n in notes if n.startswith("Brighton, 1,") and "BI1 " in n)
    assert "Wednesday 06/01 to Monday 18/01" in line and "Tuesday 19/01" not in line   # (the last date: a morning)
    assert any(t.startswith("Missing activities (each listed in the Notes)") for t in cover)
    assert not any("are not shown on a dated chart" in w for w in res.warnings)


def test_stage14_a_date_only_one_version_misses_is_listed_on_that_date_alone(tmp_path):
    """An STP version on Tuesday 05/01 ends without STABLD; the LTP one keeps it: only Tuesday is listed."""
    from rstools.berthing import activities as A
    trains, diagrams = base_plan()
    kept = [d.replace('<activity id=" ">', '<activity id="STABLD">') for d in diagrams]
    s_trains, s_diagrams = base_plan(arrive="03:03:00", plan="S")
    ltp = _write(tmp_path / "ltp.xml", xml(trains, kept))
    stp = _write(tmp_path / "stp.xml", xml(s_trains, s_diagrams, start="2027-01-05", end="2027-01-05"))
    res = dated.generate([ltp, stp], D(2027, 1, 4), D(2027, 1, 7), out_dir=str(tmp_path), name="one",
                         activity_colours=dict(A.COLOURS))
    notes = [str(c.value) for c in openpyxl.load_workbook(res.chart)["Notes"]["A"] if c.value]
    dated_lines = [n for n in notes if "Stabled –" in n]
    assert dated_lines and all(", Tuesday 05/01:" in n for n in dated_lines)


def test_stage14_other_operators_run_on_their_weekdays_and_the_front_page_has_each_date(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    cif = _sw_cif(str(tmp_path / "sw.cif"))
    res = dated.generate([plan], D(2027, 1, 8), D(2027, 1, 12), out_dir=str(tmp_path), name="front",
                         others=[cif], summary=True)
    wb = openpyxl.load_workbook(res.chart)
    assert wb.sheetnames[1] == "Summary"
    ws = wb["Brighton"]
    heads = {ws.cell(r, c).value: c for r in range(1, 4) for c in range(3, 14) if ws.cell(r, c).value}
    by_col = {c.column: c.value for row in ws.iter_rows() for c in row if str(c.value).startswith("1X5")}
    # Friday 08/01 and Monday 11/01, Tuesday 12/01 are weekdays: in at 23:00; Saturday and Sunday: no train in
    assert by_col[heads["FRI 08/01 FINISH"]] == "1X50 2300" and by_col[heads["MON 11/01 FINISH"]] == "1X50 2300"
    assert by_col.get(heads["SAT 09/01 FINISH"]) == "1X50 Berth"
    page = wb["Summary"]
    row = next(r for r in range(1, 20) if page.cell(r, 1).value == "Siding location")
    dates = [page.cell(row, c).value for c in range(3, 3 + 4 * 6, 4)]
    assert dates == ["Fri 08/01", "Sat 09/01", "Sun 10/01", "Mon 11/01", "Tue 12/01", "Wed 13/01"]
    first = next(r for r in range(row, row + 40) if page.cell(r, 1).value == "Brighton – Platforms")
    assert page.cell(first, 3).value is None                     # no morning before the first night
    assert str(page.cell(first, 4).value).startswith("=COUNTIF('Brighton'!")
    assert any("Other operator SW" in w for w in res.warnings)


def test_stage14_the_front_page_reads_each_date_from_its_own_week_sheet(tmp_path):
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    res = dated.generate([plan], D(2027, 1, 6), D(2027, 1, 18), out_dir=str(tmp_path), name="wk",
                         sheets="weekly", summary=True)
    page = openpyxl.load_workbook(res.chart)["Summary"]
    rows = [r for r in range(1, 80) if page.cell(r, 1).value == "Brighton – Platforms"]
    assert len(rows) == 1                                        # one row for the location, not one a week
    formulas = " ".join(str(page.cell(rows[0], c).value) for c in range(3, 3 + 4 * 14))
    assert "'Brighton 06.01'!" in formulas and "'Brighton 08.01'!" in formulas and "'Brighton 15.01'!" in formulas


def test_stage14_the_command_line_takes_the_chart_options_with_a_period(tmp_path, capsys):
    import TrainPlanningTools as app
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    app.berthing_cli(["--xml", plan, "--period", "2027-01-08:2027-01-10", "--summary", "--mark-activities",
                      "--out", str(tmp_path), "--name", "cli"])
    wb = openpyxl.load_workbook(tmp_path / "cli.xlsx")
    assert "Summary" in wb.sheetnames
    capsys.readouterr()
    with pytest.raises(SystemExit):
        app.berthing_cli(["--xml", plan, "--period", "2027-01-08", "--colour-key", "--out", str(tmp_path)])
    assert "--colour-key cannot be used with --period" in capsys.readouterr().err


def test_audit5_the_note_names_a_timetable_change_in_date_order(tmp_path):
    """STK-19: the timetables were put in order by name, so December 2026 to May 2027 could read backwards."""
    old = _write(tmp_path / "a.xml", xml(*base_plan(), start="2026-05-17", end="2026-12-12"))
    new = _write(tmp_path / "b.xml", xml(*base_plan(), start="2026-12-13", end="2027-05-15"))
    later = _write(tmp_path / "c.xml", xml(*base_plan(), start="2027-05-16", end="2027-12-11"))
    for files, first, words in (([old, new], D(2026, 12, 10), "May 2026 to December 2026"),
                                ([later, new], D(2027, 5, 13), "December 2026 to May 2027")):
        res = dated.generate(files, first, first + dt.timedelta(days=5), out_dir=str(tmp_path), name="x")
        assert any(words in n for n in [*res.warnings, *res.notes]), (res.warnings, res.notes)


@pytest.mark.parametrize("sheets", ["whole", "weekly", "both"])
def test_phase4_a_dated_chart_is_read_back_and_given_a_round(tmp_path, sheets):
    """It was refused: 'No berthing chart sheets were found'."""
    from test_nextday import moved_cells
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    late_trains, late_diagrams = base_plan(arrive="03:03:00")
    late = _write(tmp_path / "late.xml", xml(late_trains, late_diagrams))
    chart = dated.generate([plan], D(2027, 1, 1), D(2027, 1, 14), out_dir=str(tmp_path), name="d", sheets=sheets).chart
    path = chart
    for n in range(2):                                          # (nothing to change: nothing moves, twice over)
        path = engine.add_round(path, [plan], [plan], "FF92D050", str(tmp_path), f"round{n}").chart
        assert moved_cells(chart, path) == set()
    r = engine.add_round(path, [plan], [late], "FF92D050", str(tmp_path), "changed")
    wb = openpyxl.load_workbook(r.chart)
    marked = [c.value for ws in wb if ws.title not in ("Cover", "Notes") for row in ws.iter_rows() for c in row
              if c.value and c.fill.fill_type and c.fill.fgColor.rgb == "FF92D050"]
    assert marked and all("03+03" in str(v) for v in marked if "+" in str(v))
    assert {n.split()[0] for n in moved_cells(chart, r.chart)} == {"Brighton"}


def test_phase4_a_dated_chart_is_not_compared_with_other_nights(tmp_path):
    from rstools.berthing.xmlread import BerthingError
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    a = dated.generate([plan], D(2027, 1, 1), D(2027, 1, 7), out_dir=str(tmp_path), name="a").chart
    b = dated.generate([plan], D(2027, 1, 8), D(2027, 1, 14), out_dir=str(tmp_path), name="b").chart
    with pytest.raises(BerthingError, match="different nights"):
        engine.compare_charts(a, b, "FF92D050", str(tmp_path), "cmp")


def test_phase4_a_dated_chart_with_nights_the_xml_does_not_cover_is_refused(tmp_path):
    from rstools.berthing.xmlread import BerthingError
    trains, diagrams = base_plan()
    plan = _write(tmp_path / "plan.xml", xml(trains, diagrams))
    short = _write(tmp_path / "short.xml", xml(trains, diagrams, start="2027-01-01", end="2027-01-03"))
    chart = dated.generate([plan], D(2027, 1, 1), D(2027, 1, 7), out_dir=str(tmp_path), name="a").chart
    with pytest.raises(BerthingError, match="nights the updated XML does not cover"):
        engine.add_round(chart, [plan], [short], "FF92D050", str(tmp_path), "round")
