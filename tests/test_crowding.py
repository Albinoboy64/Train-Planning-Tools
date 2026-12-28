"""Check crowding and performance (rstools.crowding), on a made-up plan and made-up counts.

The plan, Mondays to Fridays from 13/12/2026: 1A01 leaves Brighton 07:00, Haywards Heath 07:16 and reaches London
Victoria 08:00 as one 377/4 (diagram BI1, which comes back as 1B01 at 09:00, at Brighton 10:00). 1A03 leaves at 07:30
the same way as two 377/4s (BI2 and BI3, back as 1B03). BI9 (377/4) stands at Brighton from 06:00 to 12:00. The
counts have 1A01 nearly full at Haywards Heath and 1A03 a third full."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import crowding as CR
import test_berthing as B
import test_loadings as L

WEEKDAYS = "NNYYYYYNN"          # Attune daysRun: Monday to Friday
DATES = [dt.date(2026, 12, 14), dt.date(2026, 12, 15), dt.date(2026, 12, 16), dt.date(2026, 12, 17)]


def _t(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


def _up(dep):
    return [("BRGHTN", _t(dep), "HYWRDSH", _t(dep + 15), "4", "1"),
            ("HYWRDSH", _t(dep + 16), "VICTRIC", _t(dep + 60), "1", "15")]


def _down(dep):
    return [("VICTRIC", _t(dep), "BRGHTN", _t(dep + 60), "15", "4")]


def write_plan(folder):
    os.makedirs(folder, exist_ok=True)
    trains = [B.train("1A01BS", "1", _up(420), WEEKDAYS), B.train("1B01BS", "2", _down(540), WEEKDAYS),
              B.train("1A03BS", "3", _up(450), WEEKDAYS), B.train("1B03BS", "4", _down(570), WEEKDAYS),
              B.train("5Z09BS", "5", [("HOVE", "05:50:00", "BRGHTN", "06:00:00", "", "4")], WEEKDAYS),
              B.train("5Z10BS", "6", [("BRGHTN", "12:00:00", "HOVE", "12:10:00", "4", "")], WEEKDAYS)]
    diagrams = [B.diagram(1, "377/4", [("BRGHTN", _t(420), "VICTRIC", _t(480), "1A01BS", "1", []),
                                       ("VICTRIC", _t(540), "BRGHTN", _t(600), "1B01BS", "2", [])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(2, "377/4", [("BRGHTN", _t(450), "VICTRIC", _t(510), "1A03BS", "3", [2, 3]),
                                       ("VICTRIC", _t(570), "BRGHTN", _t(630), "1B03BS", "4", [2, 3])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(3, "377/4", [("BRGHTN", _t(450), "VICTRIC", _t(510), "1A03BS", "3", [2, 3]),
                                       ("VICTRIC", _t(570), "BRGHTN", _t(630), "1B03BS", "4", [2, 3])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(9, "377/4", [("HOVE", "05:50:00", "BRGHTN", "06:00:00", "5Z09BS", "5", []),
                                       ("BRGHTN", "12:00:00", "HOVE", "12:10:00", "5Z10BS", "6", [])], "Stabld",
                          days=WEEKDAYS)]
    path = os.path.join(folder, "plan.xml")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(B.xml(trains, diagrams))
    return path


def write_counts(folder, full=380, light=260, form_1a01="377/4", form_1a03="377/4+377/4"):
    os.makedirs(folder, exist_ok=True)
    rows = []
    for d in DATES:
        rows += [L.row("1A01", d, "BTN", "Brighton", "07:00", 200, form_1a01),
                 L.row("1A01", d, "HHE", "Haywards Heath", "07:16", full, form_1a01),
                 L.row("1A03", d, "BTN", "Brighton", "07:30", 150, form_1a03),
                 L.row("1A03", d, "HHE", "Haywards Heath", "07:46", light, form_1a03)]
    return L.write_book(os.path.join(folder, "loads.xlsx"), rows)


def make_smoke(folder):
    """The smoke list's crowding run: the made-up plan and counts in folder/crowd."""
    write_plan(os.path.join(folder, "crowd"))
    write_counts(os.path.join(folder, "crowd"))


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path


def _confirm(where, formations=("377/4", "377/4+377/4"), platforms=(("BTN", "4"), ("HHE", "1"), ("VIC", "15"))):
    from rstools import csvfile
    folder = CR.rules_folder(where)
    csvfile.write(os.path.join(folder, CR.FORMATIONS + ".csv"), CR.RULE_LISTS[CR.FORMATIONS],
                  [{"Formation": f, "Allowed": "Yes", "Source": "Owner", "Confirmed": "Yes"} for f in formations])
    csvfile.write(os.path.join(folder, CR.PLATFORMS + ".csv"), CR.RULE_LISTS[CR.PLATFORMS],
                  [{"Station": s, "Platform": p, "Usable metres": "250", "Source": "Owner", "Confirmed": "Yes"}
                   for s, p in platforms])


def _query(tmp, **kw):
    xml = write_plan(str(tmp / "in"))
    return CR.Query((xml,), (write_counts(str(tmp / "in"), **kw),), source="none")


def test_the_full_train_is_ranked_worst_with_its_figures(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    worst = rep.found[0]
    assert worst.train.headcode == "1A01" and worst.fig.days_counted == 4
    assert worst.classes == ("377/4",) and worst.cap.total == 388
    assert worst.fig.used == pytest.approx(97.9) and worst.fig.days_full == 0
    # 380 people with 243 seats from Haywards Heath (07:16) to Victoria (08:00): 44 minutes standing
    assert worst.fig.standing_minutes == 44.0
    assert rep.found[1].train.headcode == "1A03" and rep.found[1].fig.used == pytest.approx(33.5)


def test_the_dft_measure_counts_standard_class_at_the_critical_point(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    f = rep.found[0].fig
    # arriving at Victoria 08:00 (morning peak): the load leaving Haywards Heath, less 20 first class seats; 44
    # minutes from there, so no standing allowance: 360 against 223 standard seats
    assert (f.pixc_city, f.pixc_peak, f.critical_load, f.pixc) == ("VIC", "Morning", 360.0, 137.0)


def test_the_rules_lists_are_drafted_for_the_owner_and_kept(data):
    where = str(data / "data")
    CR.run_check(_query(data), where=where)
    rules = CR.load_rules(where)
    assert set(rules.formations) == {"377/4", "377/4+377/4"}
    assert not any(confirmed for _ok, confirmed, _src in rules.formations.values())
    _confirm(where, formations=("377/4",))
    assert CR.draft_rules([("377/4",), ("377/4", "377/4")], {}, where) == (1, 0)
    rules = CR.load_rules(where)
    assert rules.formations["377/4"] == (True, True, "Owner") and rules.formation_ok(("377/4", "377/4")) is None


def test_fixes_wait_for_confirmed_rules(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    assert rep.fixes and not any(f.proposed for f in rep.fixes)
    assert any("not confirmed" in p for f in rep.fixes for p in f.problems)


def test_lengthening_and_swapping_are_proposed_once_the_rules_are_confirmed(data):
    where = str(data / "data")
    _confirm(where)
    rep = CR.run_check(_query(data), where=where)
    kinds = {f.kind: f for f in rep.fixes if f.proposed}
    ln = kinds[CR.LENGTHEN]
    assert ln.what == "Attach unit BI9 (377/4) to 1A01 at Brighton, detach on its return there"
    assert ln.relieved == 137.0 and ln.trains == ("1A01",)
    sw = kinds[CR.SWAP]
    assert sw.trains == ("1A01", "1A03") and sw.relieved > 0
    assert rep.fixes[0].proposed and rep.fixes == sorted(rep.fixes, key=lambda f: (not f.proposed, -f.relieved,
                                                                                    f.train.train.dep, f.kind))


def test_a_platform_too_short_stops_a_lengthening(data):
    where = str(data / "data")
    _confirm(where)
    from rstools import csvfile
    csvfile.write(os.path.join(CR.rules_folder(where), CR.PLATFORMS + ".csv"), CR.RULE_LISTS[CR.PLATFORMS],
                  [{"Station": s, "Platform": p, "Usable metres": m, "Source": "Owner", "Confirmed": "Yes"}
                   for s, p, m in (("BTN", "4", "250"), ("HHE", "1", "120"), ("VIC", "15", "250"))])
    rep = CR.run_check(_query(data), where=where)
    ln = next(f for f in rep.fixes if f.kind == CR.LENGTHEN)
    assert not ln.proposed and ln.problems == ["too long for Haywards Heath platform 1 (120 m)"]


def test_short_forming_is_given_as_evidence(data):
    rep = CR.run_check(_query(data, form_1a03="377/4"), where=str(data / "data"))
    light = next(c for c in rep.found if c.train.headcode == "1A03")
    assert light.fig.short_days == 4
    assert light.evidence[0] == "Ran with fewer units than planned on 4 of 4 days counted (GTR's counts)."


def test_bad_queries_are_refused_in_plain_words():
    assert CR.check_query(CR.Query((), ("a",))) == "Choose the Attune XML."
    assert CR.check_query(CR.Query(("x",), ())) == "Choose GTR's passenger loading file for one or more periods."
    assert "wrong way round" in CR.check_query(CR.Query(("x",), ("a",), dates=(DATES[1], DATES[0])))


def test_the_word_report_and_workbook_are_written(data):
    import re
    import zipfile
    import openpyxl
    from rstools import crowdreport as RP
    where = str(data / "data")
    _confirm(where)
    os.makedirs(str(data / "out"))
    done = RP.run(_query(data), str(data / "out"), where=where)
    assert os.path.basename(done.path) == "Crowding and performance – plan.docx"
    assert os.path.basename(done.workbook) == "Crowding and performance – plan.xlsx"
    assert done.summary == ("4 trains checked; 1 is 90% full or more at the busiest point (median 66%); 2 fixes "
                            "proposed.")
    with zipfile.ZipFile(done.path) as z:
        doc = re.sub(r"<[^>]+>", " ", z.read("word/document.xml").decode())
    for words in ("The worst trains", "Suspected reasons", "Proposed fixes", "Attach unit BI9 (377/4) to 1A01",
                  "The Department for Transport", "Rules confirmed: 2 of 2 unit formations and 3 of 3 platform"):
        assert words in doc, words
    wb = openpyxl.load_workbook(done.workbook)
    assert wb.sheetnames == ["Summary", "All Trains", "Suspected Reasons", "Fixes", "DfT Crowding", "Unit Formations",
                             "Platform Lengths", "Notes"]
    again = RP.run(_query(data), str(data / "out"), where=where)
    assert os.path.basename(again.path) == "Crowding and performance – plan (2).docx"


def test_the_worst_trains_row_holds_its_figures(data):
    from rstools import crowdreport as RP
    rep = CR.run_check(_query(data), "", lambda m: None)
    row = dict(zip(RP.WORST_HEAD, RP.worst_row(rep.found[0], rep.names)))
    assert (row["Capacity used (%)"], row["Days full"], row["Standing (min)"]) == (97.9, 0, 44.0)


def test_the_network_view_colours_trains_by_the_last_check(data):
    where = str(data / "data")
    CR.run_check(_query(data), where=where)
    table = CR.expected_loads(where)
    assert table == {"1A01|420": 97.9, "1A03|450": 33.5}
    assert CR.load_colour("1A01BS", 420 * 60, table) == CR.LOAD_BANDS[0][1]
    assert CR.load_colour("1A03", 451 * 60, table) == CR.LOAD_BANDS[-1][1]          # a minute off: the same train
    assert CR.load_colour("1B01", 540 * 60, table) is None


# ------------------------------------------------------------------------------- headways and turn-rounds (TPRs)
TPR_LINES = [                                       # (page, font size, bold, text) as the TPR reader gives them
    (0, 12.0, True, "Brighton"),
    (0, 10.0, True, "Minimum Turnround – Passenger Services"),
    (0, 10.0, True, "Value"),
    (0, 10.0, False, "Trains of up to 8 cars off the Quillby line 11"),
    (0, 10.0, False, "Trains of 9 to 12 Cars 14**"),
    (0, 10.0, False, "** 13 minutes on a day in June"),
    (0, 12.0, True, "London Victoria (Central)"),
    (0, 10.0, True, "Passenger Stock Turnround Allowances"),
    (0, 10.0, True, "Margin"),
    (0, 10.0, False, "From Thornwick (LNER)"),
    (0, 10.0, False, "47*"),
    (0, 10.0, False, "Class 999 8 (8-car)"),
    (0, 10.0, False, "10 (12-car)"),
    (0, 10.0, True, "Dwell Times"),
    (0, 10.0, False, "All services 1"),
]


def test_tpr_turn_round_rows_are_read_with_their_words():
    from rstools.trackmap import lengths as TL
    got = {s.name: s.turns for s in TL.parse_lines(TPR_LINES)}
    assert got["Brighton"] == [
        ("Trains of up to 8 cars off the Quillby line 11", 11.0),
        ("Trains of 9 to 12 Cars 14**", 14.0)]
    assert got["London Victoria (Central)"] == [("From Thornwick (LNER) 47*", 47.0), ("Class 999 8 (8-car)", 8.0),
                                                ("Class 999 8 (8-car) 10 (12-car)", 10.0)]
    assert TL.turn_minutes("Class 998 17 for all trains. 9 minutes for 8") == 17.0
    assert TL.turn_minutes("Platform 7 Down 9*") == 9.0
    assert TL.turn_minutes("From Quillby, Thornwick and") is None


def test_a_train_takes_the_turn_round_row_for_its_class_and_length():
    rows = [("Trains of up to 8 cars 11", 11.0),
            ("Trains of 9 to 12 Cars 14", 14.0),
            ("From Thornwick (LNER) 47*", 47.0), ("LNER trains going on empty 19", 19.0)]
    assert CR.turn_row_for(rows, ("377/4",), 4) == (11.0, "")
    assert CR.turn_row_for(rows, ("377/4", "377/4"), 12) == (14.0, "")
    assert CR.turn_row_for(rows, ("377/4",), 0) == (14.0, "")              # length not known: the longer
    assert CR.turn_row_for([("Class 999 8 (8-car)", 8.0), ("All trains 9", 9.0)], ("999",), 8) == (8.0, "")
    others = [("Off the Quillby line (Hull Trains) 33", 33.0)]
    assert CR.turn_row_for(others, ("377/4",), 4) == (None, "other trains only")
    assert CR.turn_row_for([], ("377/4",), 4) == (None, "none given")


def test_the_fixes_keep_the_tprs_figures_and_say_where_they_could_not(data, monkeypatch):
    from types import SimpleNamespace as NS
    from rstools import isolate
    from rstools.timetable import tpr, tprcheck
    from rstools.trackmap import lengths as TL
    where = str(data / "data")
    _confirm(where)
    pdf = data / "SX TPR.pdf"
    pdf.write_bytes(b"%PDF made up")
    lines = TPR_LINES[:6] + [(0, 12.0, True, "Haywards Heath")]
    monkeypatch.setattr(isolate, "run", lambda fn, path, name="": [
        {"name": s.name, "platforms": s.platforms, "berths": s.berths, "turns": s.turns}
        for s in TL.parse_lines(lines)])
    monkeypatch.setattr(tpr, "read_tpr", lambda paths, log=None: NS())
    monkeypatch.setattr(tprcheck, "headways", lambda doc: ([tprcheck.Headway(
        "SO100", "Brighton", "Haywards Heath", (2.0, 3.5), (2.0, 3.0))], []))
    q = _query(data)
    q.tprs = (str(pdf),)
    rep = CR.run_check(q, where=where)
    sw = next(f for f in rep.fixes if f.kind == CR.SWAP)
    assert "(at least 4 to 11 minutes each way)" in sw.checked[0]           # Brighton 11 (TPR), Victoria 4 (assumed)
    notes = [n for n in rep.notes if n.startswith(("Headways", "Minimum turnarounds"))]
    assert notes == ["Minimum turnarounds: the TPRs' at Brighton (11 minutes).",          # (no retime: no headways)
                     "Minimum turnarounds: 4 minutes (assumed) at London Victoria (C), as the TPRs give no "
                     "turnaround for the station."]
    names = {"BTN": "Brighton", "HHE": "Haywards Heath", "VIC": "London Victoria (C)"}
    placed = CR.tpr_margins((str(pdf),), names, names.get)
    assert placed.headways == {"BTN": 3.5, "HHE": 3.5} and placed.headway_from_tpr
    m = CR.Margins({"BTN": 3.5}, name=str, tprs=("x.pdf",), headway_from_tpr=True)
    assert (m.headway("BTN"), m.headway("XYZ")) == (210, CR.HEADWAY)
    assert m.notes()[1] == ("Headways: 3 minutes (assumed) at 1 place, as the TPRs given have no headway for a "
                            "section it ends: XYZ.")
    assert CR.Margins(name=str).notes() == []
    none = CR.Margins(name=str)
    none.turnround("BTN", ("377/4",), 4)
    assert none.notes()[0].startswith("No Timetable Planning Rules were given, so the fixes kept a headway of 3")
    assert CR.check_query(CR.Query(("a.xml",), ("b.xlsx",), tprs=("c.docx",))).startswith(
        "The Timetable Planning Rules should be PDF files")



def test_a_station_with_two_tpr_entries_takes_the_one_with_the_figure_wanted():
    """5.0.53: the TPRs head a station's lengths 'London Bridge (Central)' and its turnarounds 'London Bridge';
    the first entry found was used for both, so its turnaround was the 4 minutes assumed where none is given."""
    from rstools.trackmap.lengths import StationLengths, norm_place
    table = {norm_place(n): st for n, st in (
        ("London Bridge (Central)", StationLengths("London Bridge (Central)", {"10": 261.0})),
        ("London Bridge", StationLengths("London Bridge", turns=[("All trains 16", 16.0)])),
        ("Brighton", StationLengths("Brighton", {"3": 97.0}, turns=[("All trains 8", 8.0)])))}
    m = CR.Margins(stations=table, name=str)
    assert m.turnround("London Bridge (C)", ("377/4",), 4) == 960
    assert m.turnround("Brighton", ("377/4",), 4) == 480
    assert not m.assumed_turn
    assert m.turnround("Hove", ("377/4",), 4) == CR.TURN_ROUND and "Hove" in m.assumed_turn


LONDON_BRIDGE = [("Main line trains 17", 17.0), ("Suburban trains 13", 13.0)]       # (invented words and minutes)


@pytest.mark.parametrize("trains, minutes", [
    (("2F14BS", "2K15BS"), 13), (("1P20", "1K21"), 13), (("2T02", "2W03"), 13),
    (("1J10", "1J11"), 17), (("2F14", "1J11"), 17), (("9R04", "9R05"), 17), (("2F14", "5F15"), 17),
    (("2I14", "2I15"), 17), (("2Z01", "2Z02"), 17), (("", ""), 17), ((), 17)])
def test_london_bridges_suburban_turnaround_is_for_southern_metro_trains_only(trains, minutes):
    """(26 Dec 2026, the owner) The suburban figure between two Southern Metro trains, the main line one for every
    other, a train not known among them; it was the longer for all from 5.0.53. Victoria's suburban figure is not
    split by service."""
    from rstools.trackmap.lengths import StationLengths, norm_place
    table = {norm_place(n): StationLengths(n, turns=list(LONDON_BRIDGE)) for n in ("London Bridge",
                                                                                   "London Victoria (Central)")}
    m = CR.Margins(stations=table, name=str)
    assert m.turnround("London Bridge", ("377/4",), 4, trains) == minutes * 60
    assert m.turnround("London Bridge (C)", ("377/4",), 4, trains) == minutes * 60
    assert m.turnround("London Victoria (C)", ("377/4",), 4, trains) == 1020 and not m.assumed_turn
    assert m.turn_from_tpr("London Bridge")


def test_the_notes_say_both_london_bridge_figures_and_how_metro_trains_were_told():
    from rstools.trackmap.lengths import StationLengths, norm_place
    m = CR.Margins(stations={norm_place("London Bridge"): StationLengths("London Bridge", turns=LONDON_BRIDGE)},
                   name=str)
    m.turnround("London Bridge", ("377/4",), 4, ("2F14", "2F15"))
    assert m.notes()[0] == ("Minimum turnarounds: the TPRs' at London Bridge (13 minutes between two Southern Metro "
                            "trains).")
    m.turnround("London Bridge", ("377/4",), 4, ("1J14", "2F15"))
    assert m.notes() == ["Minimum turnarounds: the TPRs' at London Bridge (17 minutes, 13 minutes between two "
                         "Southern Metro trains).", CR.METRO_NOTE]
    assert "1K, 1P, 2B," in CR.METRO_NOTE and CR.METRO_NOTE.endswith("2T and 2W.")


def test_a_siding_or_signal_beside_a_station_has_none_of_its_figures():
    """(26 Dec 2026, the owner) Brighton Wall Siding and signal T1280 were given Brighton station's turnarounds, and
    Cambridge South Cambridge's: only the station itself, by any of its names, has them."""
    from rstools.trackmap.lengths import StationLengths, norm_place, station_with
    names = ("Brighton", "Cambridge", "London Victoria (Central)", "Ashford International", "St Albans City",
             "Luton Airport Parkway", "Carshalton", "Quillby Downs", "Thornwick (Low Level)", "Marlow Road Junction")
    table = {norm_place(n): StationLengths(n, {"1": 999.0}, turns=[("All trains 8", 8.0)], reoccupy=[("All 3", 3.0)])
             for n in names}

    def found(place):
        got = {getattr(station_with(what, place, table), "name", None) for what in ("turns", "reoccupy", "platforms")}
        assert len(got) == 1
        return got.pop()
    for place in ("Brighton Wall Siding", "Brighton Wall Sidings", "BRIGHTON SIGNAL T1280", "Brighton T1280",
                  "Brighton Reception Road", "Brighton Lovers Walk T&R.S.M.D", "Cambridge South", "Cambridge ZZ999",
                  "Cambridge Jn", "Carshalton Beeches", "London Victoria Grosvenor C.S.D.",
                  "Quillby", "Luton", "Luton Airport", "Marlow Road"):     # (28 Dec 2026, the owner)
        assert found(place) is None, place
    assert found("Thornwick") == "Thornwick (Low Level)" and found("Quillby Downs") == "Quillby Downs"
    for place, name in (("Brighton", "Brighton"), ("London Victoria (C)", "London Victoria (Central)"),
                        ("London Victoria", "London Victoria (Central)"), ("St. Albans", "St Albans City"),
                        ("Ashford International ASHF", "Ashford International")):
        assert found(place) == name
    m = CR.Margins(stations=table, name=str)
    assert m.turnround("Brighton Wall Siding", ("377/4",), 4) == CR.TURN_ROUND and m.turnround(
        "Brighton", ("377/4",), 4) == 480


def test_audit5_the_last_checks_loads_are_read_under_a_size_limit(tmp_path, monkeypatch):
    """RW-11: the kept loads file is read only up to a limit from rstools/limits.py."""
    import gzip
    import json
    from rstools import limits
    os.makedirs(CR.rules_folder(str(tmp_path)))
    with gzip.open(os.path.join(CR.rules_folder(str(tmp_path)), CR.EXPECTED_FILE), "wt", encoding="utf-8") as fh:
        json.dump({"version": 1, "used": {"1A01|420": 97.9}}, fh)
    assert CR.expected_loads(str(tmp_path)) == {"1A01|420": 97.9}
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "SETTINGS_CSV_MAX_BYTES": 10})
    assert CR.expected_loads(str(tmp_path)) == {}


def test_audit5_fuzz_a_damaged_loads_file_reads_as_none(tmp_path):
    """Audit 5 fuzz, crowding: a corrupt deflate block (zlib.error) and JSON nested too deeply read as no loads."""
    import gzip
    os.makedirs(CR.rules_folder(str(tmp_path)))
    path = os.path.join(CR.rules_folder(str(tmp_path)), CR.EXPECTED_FILE)
    for body in (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff\x07" + b"\x00" * 8,
                 gzip.compress(b"[" * 200_000 + b"]" * 200_000, mtime=0)):
        with open(path, "wb") as fh:
            fh.write(body)
        assert CR.expected_loads(str(tmp_path)) == {}


def test_audit5_fuzz_a_share_below_nought_or_not_a_number_has_no_colour():
    """Audit 5 fuzz, crowding: load_colour gives no colour (not StopIteration) for a share used below 0 or NaN."""
    assert CR.load_colour("1A01", 360 * 60, {"1A01|360": -1.0}) is None
    assert CR.load_colour("1A01", 360 * 60, {"1A01|360": float("nan")}) is None
    assert CR.load_colour("1A01", 360 * 60, {"1A01|360": 0.0}) == CR.LOAD_BANDS[-1][1]


def test_audit5_a_count_timed_at_the_arrival_of_a_long_dwell_is_the_trains():
    """TIM-2: counts were matched to the departure only, so a stop with a dwell over two minutes had none."""
    import datetime as dt
    from types import SimpleNamespace as NS
    day = dt.date(2026, 12, 14)
    t = CR.Train("p", "0:1", "1A01", (0,), day, day, [CR.Stop("HYWRDSH", "HHE", 26100, 26400, "1", True),
                                                      CR.Stop("VICTRIC", "VIC", 28800, None, "15", True)], {}, {})
    book = NS(at=lambda head, wd, crs: [(26100, NS(date=day, load=390, formation="377/4", capacity=0))])
    assert [c.loads for c in CR.counts_of(t, [book])] == [{0: 390}]


def test_audit5_a_unit_attached_is_checked_on_every_train_it_works_till_it_is_back(data):
    """TIM-5: only the crowded train's platforms were checked, not those of its unit's trains home."""
    from rstools import csvfile
    where = str(data / "data")
    _confirm(where)
    csvfile.write(os.path.join(CR.rules_folder(where), CR.PLATFORMS + ".csv"), CR.RULE_LISTS[CR.PLATFORMS],
                  [{"Station": s, "Platform": p, "Usable metres": "250", "Source": "Owner", "Confirmed": "Yes"}
                   for s, p in (("BTN", "4"), ("HHE", "1"), ("VIC", "15"))])
    rep = CR.run_check(_query(data), where=where)
    ln = next(f for f in rep.fixes if f.kind == CR.LENGTHEN and f.train.train.headcode == "1A01")
    assert ln.proposed and any(text.startswith("1B01: every platform it stops at takes ") for text in ln.checked)


def test_drafting_keeps_a_planners_own_column_and_counts_only_what_was_saved(tmp_path, monkeypatch):
    """(5.0.75, invented) A column the planner added to a rules list was dropped when a formation was drafted, a
    list that could not be read was written over, and rows were counted as added when the save failed."""
    where = str(tmp_path / "data")
    path = os.path.join(CR.rules_folder(where), CR.FORMATIONS + ".csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    CR.csvfile.write(path, list(CR.RULE_LISTS[CR.FORMATIONS]) + ["Checked with"],
                     [{"Formation": "377/4", "Allowed": "Yes", "Source": "Owner", "Confirmed": "Yes",
                       "Checked with": "Control"}])
    assert CR.draft_rules([("377/4",), ("700/0",)], {}, where)[0] == 1
    heads, rows = CR.csvfile.read(path)
    assert heads[-1] == "Checked with" and [r["Checked with"] for r in rows] == ["Control", ""]
    monkeypatch.setattr(CR.csvfile, "write", lambda *a, **k: False)            # (held open in another program)
    assert CR.draft_rules([("387/1",)], {}, where)[0] == 0
    monkeypatch.undo()
    def unreadable(*a, **k):
        raise OSError("held open")
    monkeypatch.setattr(CR.csvfile, "read", unreadable)
    with open(path, "rb") as fh:
        before = fh.read()
    assert CR.draft_rules([("387/1",)], {}, where)[0] == 0
    with open(path, "rb") as fh:
        assert fh.read() == before


def test_a_trains_diagrams_are_its_own_xmls():
    """(5.0.75, invented) With two XMLs, a train took a unit diagram of the other one that has the same train key."""
    from types import SimpleNamespace as NS
    part = NS(units={0: {"D1": NS(source=0, moves=[NS(key="7")]), "E9": NS(source=1, moves=[NS(key="7")])}})
    assert [u.source for u in CR._diagram_of(part, NS(key="1:7"), 0)] == [1]


def test_several_tprs_are_read_side_by_side_and_one_that_cannot_be_is_named(monkeypatch):
    from contextlib import contextmanager
    from rstools import isolate
    from rstools.trackmap import lengths as TL
    asked = []

    def read(path):
        asked.append(path)
        if "bad" in path:
            raise OSError("it is made up")
        return [{"name": path[0].upper() + "ville", "platforms": {"1": 100.0}, "berths": {}, "turns": [("All", 5.0)]}]

    @contextmanager
    def helper(name, workers=1):
        yield isolate.Helper(name)
    monkeypatch.setattr(TL, "read_tpr_lengths", read)
    monkeypatch.setattr(isolate, "helper", helper)
    said = []
    assert sorted(CR.tpr_stations(["a.pdf", "b.pdf"], said.append)) == ["aville", "bville"]
    assert asked == ["a.pdf", "b.pdf"] and said == []
    assert sorted(CR.tpr_stations(["a.pdf", "bad.pdf", "c.pdf"], said.append)) == ["aville", "cville"]
    assert said == ["Warning: the turnarounds and platform lengths in bad.pdf could not be read (it is made up)."]
