"""The railway calendar (rstools.raildate) and mileage by rail period. The dates and answers below were looked up on
2026-12-08 with OpenTrainTimes' Rail Date API (Rail Data Marketplace); they include period 1 ending on each
weekday it can (26 April to 2 May), period 13 at its longest and a 29 February."""
import datetime as dt
import os
import subprocess
import sys
import tempfile

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import raildate as R  # noqa: E402
from tests.test_statspack import opts, setup_plan  # noqa: E402

API = {"1996-04-28": ("1996-97", 1, 2, 1), "2001-04-01": ("2001-02", 2, 1, 1), "2009-03-31": ("2008-09", 3, 13, 31),
       "2011-05-01": ("2011-12", 4, 2, 1), "2015-05-02": ("2015-16", 5, 1, 32), "2018-09-15": ("2018-19", 5, 6, 28),
       "2022-04-30": ("2022-23", 6, 1, 30), "2023-04-25": ("2023-24", 6, 1, 25), "2024-06-01": ("2024-25", 7, 3, 7),
       "2025-03-01": ("2024-25", 7, 12, 28), "2025-03-31": ("2024-25", 7, 13, 30), "2025-04-30": ("2025-26", 7, 2, 4),
       "2026-12-08": ("2026-27", 7, 9, 24), "2027-05-01": ("2027-28", 7, 1, 31), "2029-04-29": ("2029-30", 8, 2, 1),
       "2032-02-29": ("2031-32", 8, 13, 1), "2034-06-01": ("2034-35", 9, 3, 5)}


@pytest.mark.parametrize("day", sorted(API))
def test_the_calendar_agrees_with_the_rail_date_api(day):
    got = R.rail_date(dt.date.fromisoformat(day))
    assert (got.financial_year, got.control_period, got.period, got.day) == API[day]


def test_every_year_has_13_periods_end_to_end():
    for year in range(1994, 2040):
        spans = [R.span(year, p) for p in range(1, 14)]
        assert spans[0][0] == dt.date(year, 4, 1) and spans[-1][1] == dt.date(year + 1, 3, 31)
        assert all(b[0] - a[1] == dt.timedelta(days=1) for a, b in zip(spans, spans[1:]))
        assert all((e - s).days == 27 and s.weekday() == 6 for s, e in spans[1:12])
        assert 26 <= (spans[0][1] - spans[0][0]).days + 1 <= 32 and spans[0][1].weekday() == 5
        for s, e in spans:
            assert R.rail_date(s).day == 1 and R.rail_date(e) == R.rail_date(e)
            assert (R.rail_date(e).period, R.rail_date(e).day) == (R.rail_date(s).period, (e - s).days + 1)


def test_periods_are_typed_and_named_as_planners_write_them():
    for text in ("2026-27 P09", "2026/27 p9", "P9 2026-27", "2026-2027 period 9", " 2026-27  P 09 "):
        assert R.parse_period(text) == (2026, 9), text
    for text, msg in (("2026-28 P09", "not a period"), ("2026-27 P14", "1 to 13"), ("P9", "not a period"),
                      ("", "not a period")):
        with pytest.raises(R.RailDateError, match=msg):
            R.parse_period(text)
    assert R.period_label(2026, 9) == "2026-27 P09" and R.label_of(dt.date(2026, 12, 8)) == "2026-27 P09 day 24"
    assert R.label_of(None) == "" and R.rail_date(dt.date(1990, 6, 1)).control_period == 0
    assert R.periods_between(dt.date(2027, 3, 1), dt.date(2027, 4, 2)) == [(2026, 12), (2026, 13), (2027, 1)]


def test_mileage_for_one_rail_period_and_the_whole_timetable_by_period():
    from rstools.statspack import period as pm
    from rstools.statspack.engine import StatsPackError, period_mileage
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)                     # 13/12/2026 - 15/05/2027; Mondays 80 miles, Tuesdays 50
        assert pm.rail_periods(plan.trent) == ["2026-27 P10", "2026-27 P11", "2026-27 P12", "2026-27 P13",
                                               "2027-28 P01", "2027-28 P02"]
        out, _w, summary = period_mileage(plan, opts(d, [0]), "rail_period", "test", rail="2026-27 P10")
        assert summary.startswith("2026-27 P10 (13/12/2026 - 09/01/2027): 28 days, 520.00 unit miles")
        assert os.path.basename(out[0]).startswith("DEC26 Mileage 2026-27 P10")
        assert "Mileage by Rail Period" not in openpyxl.load_workbook(out[0]).sheetnames
        _o, _w, summary = period_mileage(plan, opts(d, [0]), "rail_period", "test", rail="P2 2027-28")
        assert summary.startswith("2027-28 P02 (02/05/2027 - 15/05/2027): 14 days")     # cut to the timetable
        for rail, msg in (("2027-28 P05", "outside the timetable"), ("P5", "not a period"), ("", "Choose or type")):
            with pytest.raises(StatsPackError, match=msg):
                period_mileage(plan, opts(d, [0]), "rail_period", "test", rail=rail)
        whole, _w, _s = period_mileage(plan, opts(d, [0]), "timetable", "test")
        wb = openpyxl.load_workbook(whole[0])
        assert wb.sheetnames[:3] == ["Glossary", "Mileage by Date", "Mileage by Rail Period"]
        sheet = [r for r in wb["Mileage by Rail Period"].iter_rows(values_only=True)]
        head = next(i for i, r in enumerate(sheet) if r[0] == "Rail period")
        body = {r[0]: r for r in sheet[head + 1:] if r[0]}
        assert list(body) == ["2026-27 P10", "2026-27 P11", "2026-27 P12", "2026-27 P13", "2027-28 P01",
                              "2027-28 P02", "Total"]
        assert body["2026-27 P10"][3] == 28 and body["2026-27 P10"][6] == 520
        assert body["2027-28 P01"][1].date() == dt.date(2027, 4, 1) and body["2027-28 P01"][3] == 31
        assert body["Total"][3] == 154 and body["Total"][6] == 2860


def test_rail_period_rules_in_the_window_and_on_the_command_line():
    from rstools.statspack import choices
    from tests import test_statspack as ts
    with tempfile.TemporaryDirectory() as d:
        ts.write_xml(os.path.join(d, "a.xml"))
        ts.write_docx(os.path.join(d, "a.docx"), ts.plan_lines())
        state = choices.defaults()
        state.update(mode="mileage", mileage={**state["mileage"], "kind": "rail_period"},
                     files={"xml_a": os.path.join(d, "a.xml"), "trent_a": os.path.join(d, "a.docx")})
        assert "Choose or type the rail period" in choices.check(state, None)
        state["mileage"]["rail"] = "2026-27 P14"
        assert "1 to 13" in choices.check(state, None)
        state["mileage"]["rail"] = "2026-27 P10"
        assert choices.check(state, None) == ""
        assert choices.normalise(choices.saved_state(state))["mileage"]["rail"] == "2026-27 P10"
        assert choices.cleared(state)["mileage"]["rail"] == ""
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    with tempfile.TemporaryDirectory() as d:
        base = [sys.executable, script, "statspack", "--xml", os.path.join(d, "none.xml"),
                "--trent", os.path.join(d, "none.docx")]
        for extra, msg in ((["--mileage-period", "rail_period"], "needs one"),
                           (["--rail-period", "2026-27 P09"], "used with --mileage-period"),
                           (["--mileage-period", "rail_period", "--rail-period", "P99"], "not a period")):
            out = subprocess.run(base + extra, capture_output=True, text=True)
            assert out.returncode != 0 and msg in (out.stdout + out.stderr), extra
