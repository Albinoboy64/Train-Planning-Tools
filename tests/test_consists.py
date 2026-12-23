"""The formations run (PTAC archive, rstools.statspack.consists) in the capacity report, from small synthetic archive
files laid out as OpenTrainTimes' are. The plan is test_statspack's: 1A02BI on Monday leaves Haywards Heath at 05:40
for London Victoria (06:40), as one 377/4 (4 cars)."""
import datetime as dt
import gzip
import os
import subprocess
import sys
import tempfile

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.statspack import consists as C
from tests.test_statspack import opts, setup_plan

MON1, MON2, MON3, MON4, TUE = (dt.date(2026, 10, 19), dt.date(2026, 10, 26), dt.date(2026, 11, 2),
                              dt.date(2026, 11, 9), dt.date(2026, 10, 20))


def place(tag, tiploc):
    return (f"<{tag}><CountryCodeISO>GB</CountryCodeISO><LocationPrimaryCode>1</LocationPrimaryCode>"
            f"<LocationSubsidiaryIdentification><LocationSubsidiaryCode LocationSubsidiaryTypeCode=\"0\">{tiploc}"
            f"</LocationSubsidiaryCode></LocationSubsidiaryIdentification></{tag}>")


def message(code, date, dep, units, sent="03:00", ru="9988", start="HYWRDSH", end="VICTRIC", arr="06:40"):
    """One PassengerTrainConsistMessage line: `units` are (number, fleet, cars)."""
    day = date.isoformat()
    allocs = ""
    for pos, (number, fleet, cars) in enumerate(units, 1):
        vehicles = "".join(f"<Vehicle><VehicleId>{number}{v}</VehicleId><ResourcePosition>{v}</ResourcePosition>"
                           "</Vehicle>" for v in range(1, cars + 1))
        allocs += (f"<Allocation><AllocationSequenceNumber>{pos}</AllocationSequenceNumber>"
                   f"<TrainOriginDateTime>{day}T{dep}:00</TrainOriginDateTime>{place('TrainOriginLocation', start)}"
                   f"<ResourceGroupPosition>{pos}</ResourceGroupPosition><DiagramDate>{day}</DiagramDate>"
                   f"<DiagramNo>BI{pos}</DiagramNo>{place('TrainDestLocation', end)}"
                   f"<TrainDestDateTime>{day}T{arr}:00</TrainDestDateTime>"
                   f"<AllocationOriginDateTime>{day}T{dep}:00</AllocationOriginDateTime>"
                   f"<AllocationDestinationDateTime>{day}T{arr}:00</AllocationDestinationDateTime>"
                   f"<ResourceGroup><ResourceGroupId>{number}</ResourceGroupId><FleetId>{fleet}</FleetId>{vehicles}"
                   "</ResourceGroup></Allocation>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?><PassengerTrainConsistMessage '
           'xmlns="http://www.era.europa.eu/schemes/TAFTSI/5.3"><MessageHeader><MessageReference>'
           f"<MessageDateTime>{day}T{sent}:00</MessageDateTime></MessageReference></MessageHeader>"
           "<TrainOperationalIdentification><TransportOperationalIdentifiers>"
           f"<Core>{code}G1234505</Core><StartDate>{day}</StartDate></TransportOperationalIdentifiers>"
           "</TrainOperationalIdentification><OperationalTrainNumberIdentifier>"
           f"<OperationalTrainNumber>{code}</OperationalTrainNumber></OperationalTrainNumberIdentifier>"
           f"<ResponsibleRU>{ru}</ResponsibleRU>{allocs}</PassengerTrainConsistMessage>")
    return f"1796256088857${xml}"


LINES = [
    message("1A02", MON1, "05:40", [("377401", "377/4", 4)]),                      # as planned
    message("1A02", MON2, "05:41", [("377402", "377/4", 4)], sent="03:00"),        # replaced by the next
    message("1A02", MON2, "05:41", [("377301", "377/3", 3)], sent="05:10"),        # short: 3 cars of 4
    message("1A02", MON3, "05:40", [("377403", "377/4", 4)], end="REDHILL"),       # another journey
    message("1A02", MON4, "05:52", [("377404", "377/4", 4)]),                      # 12 minutes off: another train
    message("1A02", TUE, "05:40", [("377405", "377/4", 4)]),                       # another day of the week
    message("1A02", MON1, "05:40", [("465001", "465/0", 4)], ru="9980"),           # another operator
    "1796256088857$<PassengerTrainConsistMessage><ResponsibleRU>9988</Respon",  # cut short: left out
    "not a message at all",
]


def write_archive(path, lines=LINES, gz=True):
    data = ("\n".join(lines) + "\n").encode("utf-8")
    with (gzip.open(path, "wb") if gz else open(path, "wb")) as fh:
        fh.write(data)
    return path


def test_read_keeps_gtr_and_the_last_message_sent():
    with tempfile.TemporaryDirectory() as d:
        book = C.read_file(write_archive(os.path.join(d, "passenger-consist-20261026.log.gz")))
    assert book.messages == 6 and book.replaced == 1 and book.span == "19/10/2026 to 09/11/2026"
    mon = {r.date: r for r in book.runs("1a02", 0)}
    assert [u.number for u in mon[MON2].units] == ["377301"] and mon[MON2].units[0].cars == 3
    assert mon[MON1].start_at == "HYWRDSH" and mon[MON3].end_at == "REDHILL" and mon[MON1].units[0].diagram == "BI1"
    assert [r.date for r in book.runs("1A02", 1)] == [TUE]


def test_a_377_1_is_read_as_the_377_4_it_is_diagrammed_as():
    with tempfile.TemporaryDirectory() as d:
        book = C.read_file(write_archive(os.path.join(d, "a.log.gz"),
                                         [message("1A02", MON1, "05:40", [("377101", "377/1", 4)])]))
    assert [(u.number, u.fleet) for r in book.runs("1A02", 0) for u in r.units] == [("377101", "377/4")]


def test_a_later_file_replaces_a_train_and_a_file_is_read_once():
    with tempfile.TemporaryDirectory() as d:
        one = write_archive(os.path.join(d, "a.log.gz"), LINES[:1])
        two = write_archive(os.path.join(d, "b.log"), [message("1A02", MON1, "05:40", [("377301", "377/3", 3)],
                                                               sent="09:00")], gz=False)
        book = C.read([one, two, one])
    assert [u.number for r in book.runs("1A02", 0) for u in r.units] == ["377301"] and len(book.files) == 2


def test_train_ran_matches_the_journey_and_counts_short_days():
    with tempfile.TemporaryDirectory() as d:
        book = C.read_file(write_archive(os.path.join(d, "p.log.gz")))
    dep = 5 * 3600 + 40 * 60
    ran = C.train_ran(book, "1A02", 0, dep, [dep], 4, start_at="HYWRDSH", end_at="VICTRIC")
    assert ran is not None and (ran.days, ran.short, ran.fewest) == (2, 1, 3)
    assert C.formation_ran("377/4", ran) == "As planned (1 of 2 days)"
    assert C.formation_ran("377/3", ran) == "As planned (1 of 2 days)"
    assert C.formation_ran("387/1", ran) == "377/3 (1 of 2 days)"
    assert C.train_ran(book, "1A02", 0, dep, [dep], 4, start_at="VICTRIE", end_at="VICTRIC") is None
    whole = C.train_ran(book, "1A02", 0, dep, [dep], 4)                        # no stations given: any journey
    assert whole is not None and whole.days == 3
    one = C.RanAs(2, 0, 8, (("377/4+377/4", 2),))
    assert C.formation_ran("377/4 + 377/4", one) == "As planned" and C.formation_ran("377/4", one) == "377/4+377/4"


def test_units_joining_on_the_way_count_where_the_report_looks():
    ran = C.Ran(MON1, 3600, "x", (C.Unit("1", "377/4", 4, 3600, 9000), C.Unit("2", "377/4", 4, 5400, 9000)))
    assert [u.number for u in C._at(ran, [3700], False)] == ["1"]
    assert [u.number for u in C._at(ran, [3700, 6000], False)] == ["1", "2"]     # the most cars of the places
    assert [u.number for u in C._at(ran, [3700, 6000], True)] == ["1"]           # a journey: the fewest
    assert len(C._at(ran, [20000], False)) == 2                                   # none there: the whole train


def test_bad_files_are_refused_in_plain_words(monkeypatch):
    from rstools import limits
    with tempfile.TemporaryDirectory() as d:
        other = os.path.join(d, "notes.log")
        with open(other, "w", encoding="utf-8") as fh:
            fh.write("hello\nworld\n")
        with pytest.raises(C.ConsistsError, match="not a PTAC archive file"):
            C.read_file(other)
        broken = os.path.join(d, "broken.log.gz")
        with open(broken, "wb") as fh:
            fh.write(b"\x1f\x8b not really gzip")
        with pytest.raises(C.ConsistsError, match="could not be read"):
            C.read_file(broken)
        monkeypatch.setattr(limits, "_cache", {**limits.current(), "CONSISTS_MAX_MESSAGES": 3})
        with pytest.raises(C.ConsistsError, match="more messages than any day"):
            C.read_file(write_archive(os.path.join(d, "big.log.gz")))


def test_capacity_report_adds_the_formations_run_and_a_short_formed_tab(monkeypatch):
    from rstools.statspack.engine import seats_report
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        plan = setup_plan(d)
        archive = write_archive(os.path.join(d, "passenger-consist-20261026.log.gz"))
        paths, _w, summary = seats_report(plan, opts(d, [0]), "Service group", "1A", True, consists=[archive])
        assert summary.endswith("Formations run found for 1 train, 1 short-formed on some days.")
        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames == ["Capacity Summary", "Capacity by Hour", "Capacity by Train", "Short-formed Trains",
                                 "Notes"]
        rows = [[c.value for c in r] for r in wb["Short-formed Trains"].iter_rows()]
        head = next(r for r in rows if r and r[0] == "Day")
        got = dict(zip(head, rows[rows.index(head) + 1]))
        assert (got["Train"], got["Cars planned"], got["Days formation known"], got["Days short-formed"],
                got["Fewest cars run"], got["Formation run"]) == ("1A02BI", 4, 2, 1, 3, "As planned (1 of 2 days)")
        rows = [[c.value for c in r] for r in wb["Capacity by Train"].iter_rows()]
        head = next(r for r in rows if r and r[0] == "Day")
        assert head[-4:] == ["Days formation known", "Days short-formed", "Fewest cars run", "Formation run"]
        notes = " ".join(str(c.value) for r in wb["Notes"].iter_rows() for c in r if c.value)
        assert C.SOURCE in notes and "short-formed" in notes


def test_cli_checks_the_consists_flag_first():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    with tempfile.TemporaryDirectory() as d:
        base = [sys.executable, script, "statspack", "--xml", os.path.join(d, "none.xml"),
                "--trent", os.path.join(d, "none.docx")]
        out = subprocess.run(base + ["--consists", os.path.join(d, "day.log.gz")], capture_output=True, text=True,
                             check=False)
        assert out.returncode != 0 and "capacity report" in (out.stdout + out.stderr)
        out = subprocess.run(base + ["--capacity-group", "1A", "--consists", os.path.join(d, "day.log.gz")],
                             capture_output=True, text=True, check=False)
        assert out.returncode != 0 and "could not be found" in (out.stdout + out.stderr)


def test_window_rules_keep_the_archive_files_in_saved_settings_only():
    from rstools.statspack import choices
    with tempfile.TemporaryDirectory() as d:
        day = write_archive(os.path.join(d, "passenger-consist-20261026.log.gz"))
        state = choices.defaults()
        state.update(mode="seats", seats={**state["seats"], "groups": {"Service group": "1A", "Corridor": ""},
                                          "consists": [f'"{day}"']})
        assert choices.seat_state(state)["consists"] == [day]
        assert choices.normalise(choices.saved_state(state))["seats"]["consists"] == [day]
        assert choices.settings_of(state, {})["seats"]["consists"] == []
        assert choices.cleared(state)["seats"]["consists"] == []
        assert ("consists", day) in choices.recent_files(state)
        assert choices.run_args(state, None)[2]["seats"]["consists"] == [day]
        assert choices.check(state, None, "after") == ""
        state["seats"]["consists"] = [os.path.join(d, "gone.log.gz")]
        assert "gone.log.gz could not be found. " in choices.check(state, None, "after")


def test_a_train_leaving_after_midnight_is_matched_on_the_day_it_starts():
    """Wednesday's 24:46 is the train the archive and GTR's loadings date Thursday 00:46 (audit 4); a Sunday night
    train after midnight is Monday's."""
    from types import SimpleNamespace

    from rstools.statspack.seats import run_day
    assert run_day(SimpleNamespace(day=2, train=SimpleNamespace(dep=23 * 3600))) == 2           # type: ignore[arg-type]
    assert run_day(SimpleNamespace(day=2, train=SimpleNamespace(dep=24 * 3600 + 46 * 60))) == 3  # type: ignore[arg-type]
    assert run_day(SimpleNamespace(day=6, train=SimpleNamespace(dep=25 * 3600))) == 0            # type: ignore[arg-type]
