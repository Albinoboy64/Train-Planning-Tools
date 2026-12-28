"""GTR passenger loadings in the capacity report (rstools.statspack.loadings), from a small synthetic workbook laid
out as GTR's is. The plan is test_statspack's: 1A02BI on Monday leaves Haywards Heath 05:40 and Gatwick Airport 05:52,
passes East Croydon and ends at London Victoria 06:40, as one 377/4."""
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
import tempfile

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.statspack import loadings as L
from tests.test_statspack import opts, setup_plan

HEAD = ["Unique ID (UID)", "Train ID", "Date", "Day of Count", "Station CRS", "Station name",
        "Station Scheduled Arrival DateTime", "Booked train formation", "Number of Cars", "Standard seating capacity",
        "Maximum standing capacity", "First class seating capacity", "Total load"]
MON1, MON2, MON3, TUE = dt.date(2026, 10, 19), dt.date(2026, 10, 26), dt.date(2026, 11, 2), dt.date(2026, 10, 20)


def row(code, date, crs, name, hhmm, load, form="377/4"):
    h, m = map(int, hhmm.split(":"))
    return ["X1", code, dt.datetime(date.year, date.month, date.day), date.strftime("%A"), crs, name,
            dt.datetime(date.year, date.month, date.day, h, m), form, 4, 223, 145, 20, load]


ROWS = [
    row("1A02", MON1, "HHE", "Haywards Heath", "05:40", 100),
    row("1A02", MON1, "GTW", "Gatwick Airport", "05:52", 150),
    row("1A02", MON1, "GTW", "Gatwick Airport", "05:52", 50),       # a second portion: added to the first
    row("1A02", MON2, "HHE", "Haywards Heath", "05:40", 130),
    row("1A02", MON2, "GTW", "Gatwick Airport", "05:53", 120),      # a minute off the plan: still matched
    row("1A02", MON2, "VIC", "London Victoria", "06:40", 999),      # where it ends: not a count of a stop it leaves
    row("1A02", MON3, "GTW", "Gatwick Airport", "06:10", 700),      # 18 minutes off: another train
    row("1A02", TUE, "GTW", "Gatwick Airport", "05:52", 500),       # another day of the week
]


def write_book(path, rows=ROWS, head=HEAD, sheets=("Wk1",)):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, title in enumerate(sheets):
        ws = wb.create_sheet(title)
        ws.append(head)
        for r in rows[i::len(sheets)]:
            ws.append(r)
    wb.save(path)
    return path


def test_read_adds_portions_and_keeps_the_day_of_the_week():
    with tempfile.TemporaryDirectory() as d:
        book = L.read_file(write_book(os.path.join(d, "P08.xlsx"), sheets=("Wk1", "Wk2")))
    assert book.rows == len(ROWS) and book.added == 1 and book.span == "19/10/2026 to 02/11/2026"
    gatwick = sorted((secs, c.date, c.load, c.formation, c.capacity) for secs, c in book.at("1A02", 0, "GTW"))
    assert gatwick[0] == (5 * 3600 + 52 * 60, MON1, 200, "377/4+377/4", 2 * 388)
    assert [c.load for _s, c in book.at("1a02", 1, "GTW")] == [500]
    assert book.names["GTW"] == "Gatwick Airport"


def test_377_1s_are_read_as_the_377_4s_they_are_diagrammed_as():
    """GTR diagrams its 377/1s as 377/4s (the owner, 4.35.18), so a counted 377/1 never shows in an output."""
    rows = [row("1A02", MON1, "GTW", "Gatwick Airport", "05:52", 80, "377/1+377/4"),
            row("1A02", MON2, "GTW", "Gatwick Airport", "05:52", 90, "377/1 + 377/3")]
    with tempfile.TemporaryDirectory() as d:
        book = L.read_file(write_book(os.path.join(d, "P08.xlsx"), rows))
    assert sorted(c.formation for _s, c in book.at("1A02", 0, "GTW")) == ["377/4 + 377/3", "377/4+377/4"]


def test_train_load_matches_time_stops_and_formation():
    with tempfile.TemporaryDirectory() as d:
        book = L.read_file(write_book(os.path.join(d, "P08.xlsx")))
    tips = L.tiploc_crs()
    hhe, gtw = ("HYWRDSH", 5 * 3600 + 40 * 60, 5 * 3600 + 38 * 60), ("GTWK", 5 * 3600 + 52 * 60, 5 * 3600 + 50 * 60)
    both = L.train_load(book, "1A02", 0, [hhe, gtw], tips)
    assert both is not None and (both.days, both.average, both.busiest) == (2, 165.0, 200)
    at_gatwick = L.train_load(book, "1A02", 0, [gtw], tips)
    assert at_gatwick is not None and (at_gatwick.average, at_gatwick.station) == (160.0, "Gatwick Airport")
    # one day each way: the planned one is shown of two counted equally often
    assert L.formation_counted("377/4", at_gatwick) == "As planned (1 of 2 days)"
    assert L.formation_counted("377/4 + 377/4", at_gatwick) == "As planned (1 of 2 days)"
    assert L.formation_counted("377/3", at_gatwick) == "377/4 (1 of 2 days)"
    one = L.Load(3, 1.0, 1, "x", (("377/3+377/4", 3),))
    assert L.formation_counted("377/4 + 377/3", one) == "As planned"
    assert L.formation_counted("377/4", one) == "377/3+377/4"
    assert L.train_load(book, "1A02", 0, [("NOWHERE", 0, None)], tips) is None
    assert L.train_load(book, "1A03", 0, [gtw], tips) is None


def test_bad_files_are_refused_in_plain_words(monkeypatch):
    from rstools import limits
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(L.LoadingsError, match="not an Excel workbook"):
            L.read_file(os.path.join(d, "loads.csv"))
        other = write_book(os.path.join(d, "other.xlsx"), head=["Train", "When"], rows=[])
        with pytest.raises(L.LoadingsError, match="no sheet has the columns"):
            L.read_file(other)
        monkeypatch.setattr(limits, "_cache", {**limits.current(), "LOADINGS_MAX_ROWS": 3})
        with pytest.raises(L.LoadingsError, match="more rows than any real loading file"):
            L.read_file(write_book(os.path.join(d, "big.xlsx")))


def test_a_large_file_read_a_sheet_to_a_helper_gives_the_same_counts(tmp_path, monkeypatch):
    """5.0.85: a period's file (a sheet a week) is read side by side: the counts, their order and what is refused
    are the same as read one sheet after another, and a Stop ends the read."""
    from rstools import cores, limits
    path = write_book(str(tmp_path / "P08.xlsx"), ROWS + ROWS[:2], sheets=("Wk1", "Wk2", "Wk3"))
    one = L.read_file(path)
    asked = []
    real = L._side_by_side
    monkeypatch.setattr(L, "SIDE_BY_SIDE", 0)
    monkeypatch.setattr(cores, "helpers", lambda *a, **k: 2)
    monkeypatch.setattr(L, "_side_by_side", lambda *a: asked.append(real(*a)) or asked[-1])
    two = L.read_file(path)
    assert len(asked[0]) == 3 and two == one and list(two.counts) == list(one.counts)

    class Stopped(SystemExit):
        pass

    def stop():
        raise Stopped()
    with pytest.raises(Stopped):
        L.read_file(path, cancel=stop)
    monkeypatch.setattr(limits, "_cache", {**limits.current(), "LOADINGS_MAX_ROWS": 3})
    with pytest.raises(L.LoadingsError, match="more rows than any real loading file"):
        L.read_file(path)


def test_crs_table_from_corpus_shares_a_stanox():
    corpus = {"TIPLOCDATA": [
        {"TIPLOC": "VICTRIC", "3ALPHA": "VIC", "STANOX": "87001"},
        {"TIPLOC": "VICTRIE", "3ALPHA": " ", "STANOX": "87001"},     # no CRS of its own: the same station
        {"TIPLOC": "GTWK", "3ALPHA": "GTW", "STANOX": "87219"},
        {"TIPLOC": "JUNCTN", "3ALPHA": " ", "STANOX": " "}]}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "CORPUS.json.gz")
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            json.dump(corpus, fh)
        table = L.from_corpus(path)
    assert table["VIC"] == ["VICTRIC", "VICTRIE"] and table["GTW"] == ["GTWK"] and "JUNCTN" not in str(table)


def test_crs_table_leaves_out_tiplocs_far_from_the_station():
    """A TIPLOC more than 2 km from its CRS's station (by NaPTAN and by BPLAN alike) is another place, a depot or a
    forecourt; one BPLAN puts far but NaPTAN near is kept, as is one with no place or a CRS NaPTAN does not list."""
    table = {"AAA": ["ADEPOT", "AJN", "ANONE", "ASTN"], "BBB": ["BDEPOT", "BYARD"]}
    stations = {"ASTN": (1000.0, 1000.0)}
    places = {"ASTN": (1900.0, 1000.0), "ADEPOT": (5000.0, 1000.0), "AJN": (-500.0, 1000.0),
              "BDEPOT": (90000.0, 0.0), "BYARD": (0.0, 0.0)}
    kept, gone = L.near_station(table, places, stations)
    assert kept == {"AAA": ["AJN", "ANONE", "ASTN"], "BBB": ["BDEPOT", "BYARD"]} and gone == ["AAA ADEPOT"]
    shipped = L.crs_table()
    assert "SOTONSF" not in shipped["SOU"] and "SOTON" in shipped["SOU"]


def test_capacity_report_adds_loads_and_a_busiest_trains_tab(monkeypatch):
    from rstools.statspack.engine import seats_report
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        plan = setup_plan(d)
        book = write_book(os.path.join(d, "P08.xlsx"))
        paths, _w, summary = seats_report(plan, opts(d, [0]), "Service group", "1A", True, loadings=[book])
        assert summary.endswith("Loads found for 1 train.")
        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames == ["Capacity Summary", "Capacity by Hour", "Capacity by Train", "Busiest Trains",
                                 "Notes"]
        said = [str(c.value) for r in wb["Capacity by Hour"].iter_rows() for c in r if c.value]
        assert any(t.startswith("Total capacity by hour") for t in said)        # (5.0.37: not 'Total total')
        rows = [[c.value for c in r] for r in wb["Busiest Trains"].iter_rows()]
        head = next(r for r in rows if r and r[0] == "Day")
        got = dict(zip(head, rows[rows.index(head) + 1]))
        assert (got["Train"], got["Days counted"], got["Average load"], got["Busiest load"]) == ("1A02BI", 2, 165, 200)
        assert got["Average load % of capacity"] == 42.5 and got["Formation counted"] == "As planned (1 of 2 days)"
        notes = " ".join(str(c.value) for r in wb["Notes"].iter_rows() for c in r if c.value)
        assert L.SOURCE in notes and "Trains in portions" in notes
        # arriving at Victoria: the load leaving the stop before (Gatwick), not Haywards Heath's
        paths, _w, _s = seats_report(plan, opts(d, [0]), "Service group", "1A", True,
                                     ("London Victoria", "06:00", "07:00"), "arriving", loadings=[book])
        rows = [[c.value for c in r] for r in openpyxl.load_workbook(paths[0])["Busiest Trains"].iter_rows()]
        got = dict(zip(head, rows[rows.index(head) + 1]))
        assert (got["Average load"], got["Busiest station"]) == (160, "Gatwick Airport")
        # no loadings: the report as before
        paths, _w, _s = seats_report(plan, opts(d, [0]), "Service group", "1A", True)
        assert "Busiest Trains" not in openpyxl.load_workbook(paths[0]).sheetnames


def test_cli_checks_the_loadings_flag_first():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    with tempfile.TemporaryDirectory() as d:
        base = [sys.executable, script, "statspack", "--xml", os.path.join(d, "none.xml"),
                "--trent", os.path.join(d, "none.docx")]
        out = subprocess.run(base + ["--loadings", os.path.join(d, "P08.xlsx")], capture_output=True, text=True,
                             check=False)
        assert out.returncode != 0 and "capacity report" in (out.stdout + out.stderr)
        out = subprocess.run(base + ["--capacity-group", "1A", "--loadings", os.path.join(d, "P08.xlsx")],
                             capture_output=True, text=True, check=False)
        assert out.returncode != 0 and "could not be found" in (out.stdout + out.stderr)


def test_window_rules_keep_the_files_in_saved_settings_only():
    from rstools.statspack import choices
    with tempfile.TemporaryDirectory() as d:
        book = write_book(os.path.join(d, "P08.xlsx"))
        state = choices.defaults()
        state.update(mode="seats", seats={**state["seats"], "groups": {"Service group": "1A", "Corridor": ""},
                                          "loadings": [f'"{book}"']})
        assert choices.seat_state(state)["loadings"] == [book]
        assert choices.normalise(choices.saved_state(state))["seats"]["loadings"] == [book]
        assert choices.settings_of(state, {})["seats"]["loadings"] == []
        assert choices.cleared(state)["seats"]["loadings"] == []
        assert ("loadings", book) in choices.recent_files(state)
        assert choices.run_args(state, None)[2]["seats"]["loadings"] == [book]
        assert "loading" not in choices.check(state, None, "after")
        state["seats"]["loadings"] = [os.path.join(d, "gone.xlsx")]
        assert "could not be found" in choices.check(state, None, "after")


def test_a_corpus_file_that_unpacks_past_the_limit_is_refused(tmp_path, monkeypatch):
    """CORPUS was read whole, however far a small gzip unpacked (audit 4)."""
    from rstools import limits
    path = tmp_path / "CORPUS.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"TIPLOCDATA": [{"TIPLOC": "BRGHTN", "3ALPHA": "BTN", "STANOX": "87980"}], "pad": " " * 5000}, fh)
    real = limits.get
    monkeypatch.setattr(limits, "get", lambda name: 1000 if name == "LIVE_REFERENCE_UNPACKED_MAX_BYTES" else
                        real(name))
    with pytest.raises(OSError, match="File limits"):
        L.from_corpus(str(path))
    monkeypatch.setattr(limits, "get", real)
    assert L.from_corpus(str(path)) == {"BTN": ["BRGHTN"]}


def test_audit5_dates_held_as_text_are_read_and_a_second_sheet_of_the_same_rows_is_not_added():
    """STK-21: a Date column of text read no rows and said nothing; the same rows on two sheets counted twice."""
    with tempfile.TemporaryDirectory() as d:
        text = [r[:2] + [f"{r[2]:%d/%m/%Y}"] + r[3:] for r in ROWS]
        plain = L.read_file(write_book(os.path.join(d, "a.xlsx")))
        assert L.read_file(write_book(os.path.join(d, "b.xlsx"), text)).counts == plain.counts
        twice = os.path.join(d, "c.xlsx")
        wb = openpyxl.load_workbook(write_book(twice))
        wb.copy_worksheet(wb.worksheets[0])
        wb.save(twice)
        got = L.read_file(twice)
        assert (got.counts, got.rows) == (plain.counts, plain.rows)
        with pytest.raises(L.LoadingsError, match="no dates the app can read"):
            L.read_file(write_book(os.path.join(d, "e.xlsx"), [r[:2] + ["week 3"] + r[3:] for r in ROWS]))
