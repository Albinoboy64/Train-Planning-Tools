"""Diagrams run (rstools.statspack.units_ran): which unit worked each unit diagram on the days of the PTAC archive,
and where units were swapped. Synthetic only: small Consists books made here, and test_consists' archive file with
test_statspack's plan (BI1, one 377/4 on Monday and Tuesday; HE7, a 700/0 on Monday)."""
import datetime as dt
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.statspack import units_ran as R  # noqa: E402
from rstools.statspack.consists import Consists, Ran, Unit  # noqa: E402
from tests.test_consists import write_archive  # noqa: E402
from tests.test_statspack import opts, setup_plan  # noqa: E402

THU, FRI = dt.date(2026, 12, 3), dt.date(2026, 12, 4)


def hm(text):
    h, m = text.split(":")
    return int(h) * 3600 + int(m) * 60


def book(*trains):
    """trains: (headcode, date, time, [(unit, fleet, diagram)])."""
    out = Consists()
    for code, date, at, units in trains:
        ran = Ran(date, hm(at), "", tuple(Unit(n, f, 4, hm(at), hm(at) + 3600, dg) for n, f, dg in units))
        out.trains.setdefault((code, date.weekday()), []).append(ran)
    return out


def dg(key, fleet, start="05:00", end="23:00"):
    """A plan's diagram: its key, fleet and first and last times (minutes, past 24:00 for one that runs on)."""
    return SimpleNamespace(key=key, fleet=fleet, start_min=hm(start) // 60, end_min=hm(end) // 60)


def plan(*keys):
    return {3: [dg(k, f) for k, f in keys]}


def rows(report):
    return [dict(zip(report.headers, r)) for r in report.rows]


def test_each_diagram_gets_its_units_in_order_and_a_result():
    b = book(("1A01", THU, "05:00", [("377401", "377/4", "BI1")]),
             ("1A03", THU, "09:00", [("377401", "377/4", "BI1")]),
             ("1B01", THU, "06:00", [("377402", "377/4", "BI2")]),
             ("1B03", THU, "12:30", [("377403", "377/4", "BI2")]),     # swapped at 12:30
             ("1B05", THU, "15:00", [("377402", "377/4", "BI2")]),     # back to the first unit: not a new swap
             ("1C01", THU, "07:00", [("387101", "387/1", "BI3")]),     # another fleet all day
             ("1D01", THU, "07:00", [("377404", "377/4", "BI9")]),     # same depot, not in the plan
             ("1E01", THU, "07:00", [("700001", "700/0", "HE1")]))     # another depot: not listed
    reports, notes = R.diagrams_run(plan(("BI1", "377/4"), ("BI2", "377/4"), ("BI3", "377/4"), ("BI4", "377/4")), b)
    assert [r.name for r in reports] == ["Diagrams Run", "Unit Swaps", "Diagrams Run Summary"]
    got = {r["Diagram"]: r for r in rows(reports[0])}
    assert list(got) == ["BI1", "BI2", "BI3", "BI4", "BI9"]
    assert (got["BI1"]["Units that worked it"], got["BI1"]["Trains"], got["BI1"]["Result"]) == ("377401", 2,
                                                                                                 "As planned")
    assert got["BI2"]["Units that worked it"] == "377402, 377403 from 1B03 12:30"
    assert got["BI2"]["Result"] == "Unit swapped" and got["BI2"]["Trains"] == 3
    assert (got["BI3"]["Fleet run"], got["BI3"]["Result"]) == ("387/1", "Other fleet")
    assert (got["BI4"]["Units that worked it"], got["BI4"]["Result"]) == ("", "Not in the archive")
    assert (got["BI9"]["Planned fleet"], got["BI9"]["Result"]) == ("", "Not in the plan")
    assert rows(reports[1]) == [{"Date": "03/12/2026", "Day": "Thursday", "Rail period": "2026-27 P09 day 19",
                                 "Diagram": "BI2", "Planned fleet": "377/4",
                                 "Unit off": "377402", "Unit on": "377403", "Train": "1B03", "Time": "12:30"}]
    assert rows(reports[2])[0] == {"Date": "03/12/2026", "Day": "Thursday", "Rail period": "2026-27 P09 day 19",
                                   "Diagrams planned": 4,
                                   "Found in the archive": 3, "As planned": 1, "Unit swapped": 1, "Other fleet": 1,
                                   "Not in the archive": 1, "Not in the plan": 1}
    assert "03/12/2026" in notes[0] and len(notes) == 1


def test_only_full_days_of_the_chosen_weekdays_are_used_and_dates_outside_the_plan_are_said():
    many = [(f"1A{i:02d}", THU, "08:00", [(f"3774{i:02d}", "377/4", f"BI{i}")]) for i in range(1, 9)]
    b = book(*many, ("1Z01", FRI, "00:30", [("377499", "377/4", "BI1")]))   # a late message for Friday
    reports, notes = R.diagrams_run({3: [dg("BI1", "377/4")],
                                     4: [dg("BI1", "377/4")]}, b,
                                    (dt.date(2027, 5, 16), dt.date(2027, 12, 11)))
    assert {r["Date"] for r in rows(reports[0])} == {"03/12/2026"}
    assert any(n.startswith("Left out: 04/12/2026") for n in notes)
    assert any("outside this plan's dates (16/05/2027 to 11/12/2027)" in n for n in notes)
    reports, _n = R.diagrams_run({4: [dg("BI1", "377/4")]}, b)   # Friday only: left out
    assert reports[0].rows == [] and reports[2].rows == []


def test_unit_report_adds_the_diagrams_run_tabs(monkeypatch):
    from rstools.statspack.engine import StatsPackError, unit_reports
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        p = setup_plan(d)
        archive = write_archive(os.path.join(d, "passenger-consist-20261026.log.gz"))
        with pytest.raises(StatsPackError, match="PTAC archive"):
            unit_reports(p, opts(d, [0]), ["ran"], "week")
        paths, _w = unit_reports(p, opts(d, [0]), ["ran"], "week", consists=[archive])
        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames == ["Summary", "Diagrams Run", "Diagrams Run Summary", "Unit Swaps", "Notes"]
        sheet = [[c.value for c in r] for r in wb["Diagrams Run"].iter_rows()]
        head = next(r for r in sheet if r and r[0] == "Date")
        got = [dict(zip(head, r)) for r in sheet[sheet.index(head) + 1:] if r[0]]
        assert [(g["Date"], g["Diagram"], g["Units that worked it"], g["Result"]) for g in got] == [
            ("19/10/2026", "BI1", "377401", "As planned"), ("19/10/2026", "HE7", None, "Not in the archive"),
            ("26/10/2026", "BI1", "377301", "Other fleet"), ("26/10/2026", "HE7", None, "Not in the archive"),
            ("02/11/2026", "BI1", "377403", "As planned"), ("02/11/2026", "HE7", None, "Not in the archive"),
            ("09/11/2026", "BI1", "377404", "As planned"), ("09/11/2026", "HE7", None, "Not in the archive")]
        notes = " ".join(str(c.value) for r in wb["Notes"].iter_rows() for c in r if c.value)
        assert "Diagrams run: the PTAC archive's days 19/10/2026, 26/10/2026, 02/11/2026, 09/11/2026" in notes


def test_cli_checks_ran_and_the_consists_flag_first():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    with tempfile.TemporaryDirectory() as d:
        base = [sys.executable, script, "statspack", "--xml", os.path.join(d, "none.xml"),
                "--trent", os.path.join(d, "none.docx")]
        out = subprocess.run(base + ["--unit-reports", "ran"], capture_output=True, text=True)
        assert out.returncode != 0 and "needs --consists" in (out.stdout + out.stderr)
        out = subprocess.run(base + ["--unit-reports", "washes", "--consists", os.path.join(d, "a.log.gz")],
                             capture_output=True, text=True)
        assert out.returncode != 0 and "--unit-reports ran" in (out.stdout + out.stderr)


def test_window_rules_for_diagrams_run():
    from rstools.statspack import choices
    with tempfile.TemporaryDirectory() as d:
        state = choices.defaults()
        assert state["unit_reports"]["ran"] is False and state["unit_reports"]["washes"] is True
        state.update(mode="units", unit_reports={k: k == "ran" for k in state["unit_reports"]})
        assert "PTAC archive days" in choices.check(state, None, "after")
        day = write_archive(os.path.join(d, "passenger-consist-20261026.log.gz"))
        state["seats"] = {**state["seats"], "consists": [day]}
        assert choices.check(state, None, "after") == ""
        assert ("consists", day) in choices.recent_files(state)
        assert choices.pack_state(state, None)["which"] == []
        state["seats"]["consists"] = [os.path.join(d, "gone.log.gz")]
        assert "PTAC archive file could not be found" in choices.check(state, None, "after")


def test_work_after_midnight_belongs_to_the_night_before_s_diagram():
    """Wednesday's BI1 runs on to 24:46 (a train the archive dates Thursday 00:46); Thursday's BI1 starts at 04:35
    with another unit. That is no swap on Thursday: the 00:46 train is Wednesday's diagram's (audit 4)."""
    wed = THU - dt.timedelta(days=1)
    b = book(("1A01", wed, "18:00", [("387172", "387/2", "BI1")]),
             ("5P67", THU, "00:46", [("387172", "387/2", "BI1")]),
             ("1A03", THU, "04:35", [("387205", "387/2", "BI1")]),
             ("1A05", THU, "09:00", [("387205", "387/2", "BI1")]))
    per_day = {2: [dg("BI1", "387/2", "17:30", "24:50")], 3: [dg("BI1", "387/2", "04:30", "23:00")]}
    reports, _n = R.diagrams_run(per_day, b)
    got = {(r["Date"], r["Diagram"]): r for r in rows(reports[0])}
    thu = got[("03/12/2026", "BI1")]
    assert (thu["Units that worked it"], thu["Result"], thu["Trains"]) == ("387205", "As planned", 2)
    wednesday = got[("02/12/2026", "BI1")]
    assert (wednesday["Units that worked it"], wednesday["Result"], wednesday["Trains"]) == ("387172", "As planned",
                                                                                             2)
    assert rows(reports[1]) == []
    # without the night before's diagram running on, an early unit is still a swap on the day
    reports, _n = R.diagrams_run({2: [dg("BI1", "387/2", "17:30", "23:50")], 3: per_day[3]}, b)
    thu = {(r["Date"], r["Diagram"]): r for r in rows(reports[0])}[("03/12/2026", "BI1")]
    assert thu["Result"] == "Unit swapped"


def test_audit5_the_night_before_counts_though_its_day_is_not_chosen(monkeypatch):
    """STK-4: with only Thursday chosen, Wednesday's diagram running on to 24:46 was not known, so its 00:46 train
    was taken for Thursday's and a swap reported."""
    b = book(("5P67", THU, "00:46", [("387172", "387/2", "BI1")]), ("1A03", THU, "04:35", [("387205", "387/2", "BI1")]))
    chosen, nights = {3: [dg("BI1", "387/2", "04:30")]}, {2: [dg("BI1", "387/2", "17:30", "24:50")]}
    reports, _n = R.diagrams_run(chosen, b, None, nights)
    got = [(r["Date"], r["Units that worked it"], r["Result"]) for r in rows(reports[0])]
    assert got == [("03/12/2026", "387205", "As planned")] and reports[1].rows == []
    from rstools.statspack import units_ran
    from rstools.statspack.engine import unit_reports
    given = []
    real = units_ran.diagrams_run

    def spy(per_day, consists, dates=None, nights=None):
        given.append((sorted(per_day), sorted(nights or {})))
        return real(per_day, consists, dates, nights)
    monkeypatch.setattr(units_ran, "diagrams_run", spy)
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        archive = write_archive(os.path.join(d, "passenger-consist-20261026.log.gz"))
        unit_reports(setup_plan(d), opts(d, [0, 1]), ["ran"], "week", consists=[archive])
    assert given == [([0, 1], [6])]                              # (Sunday, the night before Monday)
