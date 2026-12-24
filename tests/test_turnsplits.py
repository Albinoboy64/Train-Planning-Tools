"""Crew turn splits (rstools.crew.turnsplits, stage 13b): made-up turn versions only."""
import datetime

from rstools.crew import turnsplits as TS
from rstools.crew.prints import Break, Relief, Step, Time, Version


def version(days, start="13/12/26", end="16/05/27", trains=("2B01", "1A01"), unit="377", line_days="",
            on=5 * 3600, notes=(), turn="101", link="1", routes=("VIC01",), plan="LTP"):
    d = [datetime.datetime.strptime(x, "%d/%m/%y").date() for x in (start, end)]
    steps = [Step("BHD", "PP", unit, None, Time(on + 600), trains[0], days=line_days)]
    t = on + 1800
    for b in trains[1:] + ("",):
        steps.append(Step("Lewes", "", unit, Time(t), Time(t + 300) if b else None, b, days=line_days))
        t += 3600
    return Version(plan, "BHD", turn, link, "DVR", days, d[0], d[1], on, t, 480, 120.5, steps,
                   [Break("PNB", on + 7200, on + 9000)], [Relief("relieved", "BHD", "102", t)], list(routes),
                   list(notes))


def row(v, prt="SNGX DVR"):
    return {"Print": prt, "Depot": v.depot, "Turn": v.turn, "Plan": v.plan, "Days": v.days,
            "From": f"{v.start:%d/%m/%y}", "To": f"{v.end:%d/%m/%y}", "Work": TS.work_of(v)}


def test_a_version_is_kept_and_read_back_whole():
    v = version("FO", notes=("Taxi booked",), line_days="FO")
    assert TS.version_of(row(v)) == v
    assert TS.version_of({"Days": "FO"}) is None


def test_line_day_codes_and_unit_types_are_not_crew_work():
    mtwth = version("MTWThO", unit="377", notes=("Taxi booked",))
    fo = version("FO", unit="387", line_days="FO", notes=("Taxi booked",))
    got = TS.find([row(fo), row(mtwth)])
    (t,) = got.turns
    assert (t.turn, t.plan, t.by, t.real) == ("SNGX DVR BHD 101", "LTP", "days", "No change in the crew work")
    first, other = t.versions
    assert (first.v.days, other.v.days) == ("MTWThO", "FO")
    assert [x.letter for x in t.versions] == ["A", "A"]
    assert other.differs == ["The same crew work; line day codes and unit types differ"]
    assert first.merge == other.merge == "SX, 13/12/26 to 16/05/27"
    assert TS.counts(got) == {"turns": 1, "no change": 1, "could merge": 2, "lack a note": 0}


def test_notes_are_crew_work():
    """The owner, 17 Dec 2026: a note on one version but not another is a difference in the crew work."""
    (t,) = TS.find([row(version("MTWThO", notes=("Taxi booked",))), row(version("FO"))]).turns
    assert [x.letter for x in t.versions] == ["A", "B"]
    assert t.real == "Each version's crew work differs"
    assert t.versions[1].differs == ["Notes: not Taxi booked"]
    assert t.versions[1].lacks == ["Taxi booked"] and not any(x.merge for x in t.versions)


def test_what_differs_is_said_in_words():
    sx = version("SX")
    fo = version("FO", trains=("2B01", "1A03"), on=5 * 3600 + 600, routes=("VIC01", "BTN02"))
    so = version("SO", link="2")
    (t,) = TS.find([row(sx), row(fo), row(so)]).turns
    assert [x.letter for x in t.versions] == ["A", "B", "C"]
    assert t.real == "Each version's crew work differs"
    fo_said = t.versions[1].differs
    assert fo_said[0] == "Signs on 05:10, not 05:00"
    assert "Trains: also 1A03; not 1A01" in fo_said
    assert any(d.startswith("Times and places: 2B01 joined at BHD 05:20, not BHD 05:10") for d in fo_said)
    assert "Route codes: also BTN02" in fo_said
    assert t.versions[2].differs == ["Link 2, not 1"]
    assert not any(x.merge for x in t.versions)


def shuttle(days, first=6 * 3600, on=5 * 3600, second="2C10", back=12 * 3600, extra=()):
    """2C10 worked out in the morning and again at noon."""
    v = version(days, on=on)
    v.off, v.breaks, v.reliefs = 13 * 3600, [], []
    v.steps = list(extra) + [Step("Townville", dep=Time(first), train="2C10"),
                             Step("Otherton", arr=Time(6 * 3600 + 1800)),
                             Step("Otherton", dep=Time(back), train=second),
                             Step("Townville", arr=Time(back + 1800))]
    return v


def test_crw6_a_headcode_worked_twice_is_compared_with_its_own_train():
    """CRW-6: each train was compared with the last of its headcode, so one that had not changed was said to move."""
    assert TS.differences(shuttle("SO", on=5 * 3600 + 600), shuttle("SX")) == ["Signs on 05:10, not 05:00"]
    assert TS.differences(shuttle("SO", back=12 * 3600 + 300), shuttle("SX")) == [
        "Times and places: 2C10 joined at Otherton 12:05, not Otherton 12:00 and left at Townville 12:35, not "
        "Townville 12:30"]
    assert TS.differences(shuttle("SO", first=6 * 3600 + 120), shuttle("SX")) == [
        "Times and places: 2C10 joined at Townville 06:02, not Townville 06:00"]
    # worked once in the other version: the one like it is it, the other is the train gained or lost
    assert TS.differences(shuttle("SO"), shuttle("SX", second="2C12")) == ["Trains: also 2C10; not 2C12"]
    assert TS.differences(shuttle("SX", second="2C12"), shuttle("SO")) == ["Trains: also 2C12; not 2C10"]
    (t,) = TS.find([row(shuttle("MTWThO")), row(shuttle("FO"))]).turns
    assert t.versions[1].differs == ["The same crew work"]


def test_crw8_lines_that_differ_are_said_beside_the_other_differences():
    """CRW-8: a passenger trip, a taxi or an activity that differs was only said when nothing else did."""
    def by(act, dep, train=""):
        return [Step("Bigcity", act, dep=Time(dep), train=train), Step("Townville", arr=Time(5 * 3600 + 2400))]
    ref = shuttle("SX", extra=by("PASS", 5 * 3600 + 1200, "2K12"))
    assert TS.differences(shuttle("SO", on=5 * 3600 + 300, extra=by("TAXI", 5 * 3600 + 1500)), ref) == [
        "Signs on 05:05, not 05:00", "Other lines of work: 1 line differs"]
    # what is said of the trains is not said again: one retimed, one gained, one lost
    assert TS.differences(shuttle("SO", back=12 * 3600 + 300, extra=by("PASS", 5 * 3600 + 1200, "2K12")), ref) == [
        "Times and places: 2C10 joined at Otherton 12:05, not Otherton 12:00 and left at Townville 12:35, not "
        "Townville 12:30"]
    assert TS.differences(shuttle("SO", second="2C12", extra=by("PASS", 5 * 3600 + 1200, "2K12")), ref) == [
        "Trains: also 2C12; not 2C10"]
    # but an activity that differs on a retimed train is
    other = shuttle("SO", back=12 * 3600 + 300, extra=by("PASS", 5 * 3600 + 1200, "2K12"))
    other.steps[4].act = "PC"
    assert TS.differences(other, ref)[-1] == "Other lines of work: 1 line differs"


def test_weekend_versions_are_never_merged_into_weekdays():
    (t,) = TS.find([row(version("SX")), row(version("SO"))]).turns
    assert [x.letter for x in t.versions] == ["A", "A"]
    assert t.real == "No change in the crew work"
    assert not any(x.merge for x in t.versions)


def test_versions_whose_dates_meet_could_be_one():
    a = version("SO", "13/12/26", "13/02/27")
    b = version("SO", "14/02/27", "16/05/27")
    c = version("SO", "01/06/27", "30/06/27")          # (a gap: not joined)
    (t,) = TS.find([row(b), row(c), row(a)]).turns
    assert t.by == "dates"
    assert [x.merge for x in t.versions] == ["SO, 13/12/26 to 16/05/27", "SO, 13/12/26 to 16/05/27", ""]
    assert t.versions[0].merged_with == ["SO 14/02/27 to 16/05/27"]


def test_turns_with_one_version_ltp_and_stp_and_old_rows():
    rows = [row(version("SX")), row(version("FO", plan="STP")), row(version("SX", turn="102")),
            {"Print": "SNGX DVR", "Depot": "BHD", "Turn": "103", "Days": "SX", "Work": ""}]
    got = TS.find(rows)
    assert got.turns == [] and got.without_work == 1


def test_the_date_splits_reports_tab_takes_the_turns_in_its_dates():
    from rstools.berthing.splitcrew import Crew, split_sheet
    rows = [row(version("MTWThO", "14/12/26", "14/05/27")), row(version("FO", "18/12/26", "14/05/27")),
            row(version("SX", "17/05/27", "10/12/27", turn="300")),
            row(version("FO", "21/05/27", "10/12/27", turn="300"))]
    old = dict(rows[0], Turn="200", Work="")
    (title, heads, got, _w, heading, note), said = split_sheet(Crew(turns=rows + [old]), "2026-12-13", "2027-05-15")
    assert (title, heads[:4]) == ("Crew turn splits", ["Turn", "Plan", "Split by", "The split"])
    assert [r[:8] for r in got] == [
        ["SNGX DVR BHD 101", "LTP", "days", "No change in the crew work", "MTWThO", "14/12/26 to 14/05/27", "A",
         "First version"],
        ["SNGX DVR BHD 101", "LTP", "days", "No change in the crew work", "FO", "18/12/26 to 14/05/27", "A",
         "The same crew work"]]
    assert [r[8] for r in got] == ["SX, 14/12/26 to 14/05/27"] * 2
    assert said == ("1 turn with more than one version; 1 split with no change in the crew work; 2 versions that "
                    "could be merged")
    assert "Left out: 1 version read before version 4.57.0" in note
    _sheet, said = split_sheet(Crew(turns=rows), "2027-12-12", "2028-05-15")
    assert said == "None: the crew prints read are for other dates"
    _sheet, said = split_sheet(Crew(turns=rows[:1]), "2026-12-13", "2027-05-15")
    assert said == "None: no crew turn has more than one version"
    _sheet, said = split_sheet(Crew(), "2026-12-13", "2027-05-15")
    assert said.startswith("No crew prints read")
    _sheet, said = split_sheet(Crew(turns=[old]), "2026-12-13", "2027-05-15")
    assert said.startswith("Read the crew prints again")


def test_audit5_fuzz_work_of_the_wrong_types_is_counted_not_compared():
    """Audit 5 fuzz, turnsplits: Work JSON with values of the wrong type is a row without work, never a failure."""
    import json
    good = [row(version("SX")), row(version("SO", link="2"))]
    wanted = TS.rows(TS.find(good))

    def damaged(**change):
        r = row(version("FO"))
        w = json.loads(r["Work"])
        for k, val in change.items():
            if k == "time":
                w["steps"][0][4] = val
            else:
                w[k] = val
        r["Work"] = json.dumps(w)
        return r
    bad = [damaged(hours="8:00"), damaged(link=["1"]), damaged(notes=[5]), damaged(miles="120"),
           damaged(on=5.5), damaged(routes="VIC01"), damaged(time=[float("inf"), 0]), damaged(time=["18000", 0]),
           damaged(breaks=[["PNB", "07:00", None]]), damaged(reliefs=[["relieved", "BHD", 102, None]]),
           {"Work": "[" * 30000 + "]" * 30000}]
    for r in bad:
        assert TS.version_of(r) is None, r["Work"][:80]
    got = TS.find(good + bad)
    assert got.without_work == len(bad)
    assert TS.rows(got) == wanted                       # good rows give what they gave


def test_crew_times_past_midnight_are_written_as_the_crew_lists_write_them():
    """The crew turn splits tab wrote a turn signing off at 25:10 as 01:10; the crew lists write 25:10. One writer in
    rstools/clock.py, the partner of work_secs, now writes both."""
    from rstools import clock
    from rstools.crew import reliefs, turnsplits
    assert clock.work_text(25 * 3600 + 600) == "25:10" and clock.work_text(None) == ""
    assert clock.work_secs(clock.work_text(31 * 3600 + 59 * 60)) == 31 * 3600 + 59 * 60
    assert turnsplits.hhmm(25 * 3600 + 600) == reliefs._hhmm(25 * 3600 + 600) == "25:10"
    assert turnsplits.hhmm(5 * 3600 + 720) == "05:12"


def test_crw14_versions_after_the_26th_have_letters_of_their_own():
    got = TS.find([row(version("SX", start=f"{n % 28 + 1:02}/{n // 28 + 1:02}/27", trains=(f"1A{n:02}",)))
                   for n in range(28)]).turns[0]
    assert [x.letter for x in got.versions][-4:] == ["Y", "Z", "AA", "AB"]
    assert got.real == "Each version's crew work differs"
    assert [TS.lettered(n) for n in (0, 51, 52, 701, 702)] == ["A", "AZ", "BA", "ZZ", "AAA"]
