"""Did the change work? (rstools.changecheck): reasons read into aims, the days left out, and the verdicts on made-up
daily figures with known effects, including the research chat's traps (opus-05): a season shared by both groups,
a bad spell that would have ended anyway, and too few days."""
import datetime as dt
import os
import random
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from rstools import changecheck as CC  # noqa: E402

PLACES = {"haywards heath": "HYWRDSH", "three bridges": "THBDGS", "london victoria": "VICTRIC",
          "brighton": "BRGHTN", "heath": "HEATHX"}


def test_reasons_are_read_into_aims():
    a = CC.understand("To improve punctuality at Haywards Heath", PLACES)
    assert (a.kind, a.places) == (CC.PLACE, ("HYWRDSH",))            # (not 'Heath': the longest name wins)
    assert CC.understand("Better punctuality at destination", PLACES).kind == CC.DESTINATION
    assert CC.understand("to improve PPM", PLACES).kind == CC.DESTINATION
    j = CC.understand("To shorten journey times between Brighton and London Victoria", PLACES)
    assert (j.kind, j.places) == (CC.JOURNEY, ("BRGHTN", "VICTRIC"))
    assert CC.understand("To make the timetable more resilient", PLACES).kind == CC.RESILIENCE
    assert CC.understand("To cut crowding on the 07:32", PLACES).kind == CC.CROWDING
    assert CC.understand("Requested by the depot", PLACES) is None
    name = {"HYWRDSH": "Haywards Heath"}.get
    assert a.text(name, 24) == "aim: punctuality; place: Haywards Heath; trains: the 24 in this group"


def test_holidays_and_christmas_are_left_out():
    hols = CC.holidays(2027)
    assert hols[dt.date(2027, 3, 26)] == "Good Friday" and hols[dt.date(2027, 3, 29)] == "Easter Monday"
    assert hols[dt.date(2027, 5, 3)] == "early May bank holiday" and hols[dt.date(2027, 5, 31)] == "spring bank holiday"
    assert hols[dt.date(2027, 8, 30)] == "summer bank holiday"
    # 25 December 2027 is a Saturday: Christmas and Boxing Day are kept on the Monday and Tuesday
    assert hols[dt.date(2027, 12, 27)] == "Christmas Day" and hols[dt.date(2027, 12, 28)] == "Boxing Day"
    out = CC.left_out([dt.date(2026, 12, 30), dt.date(2027, 1, 5)])
    assert out == {dt.date(2026, 12, 30): "Christmas and New Year"}


def test_disruption_is_judged_on_the_comparison_trains_only():
    days = {dt.date(2027, 1, 4) + dt.timedelta(days=k): 95.0 for k in range(40)}
    days[dt.date(2027, 1, 10)] = 40.0
    days[dt.date(2027, 1, 20)] = 60.0
    assert CC.disrupted(days) == [dt.date(2027, 1, 10), dt.date(2027, 1, 20)]
    assert CC.disrupted(dict(list(days.items())[:10])) == []          # (too few days to judge)


def weekdays(start, weeks):
    return [start + dt.timedelta(days=k) for k in range(weeks * 7) if (start + dt.timedelta(days=k)).weekday() < 5]


BEFORE = weekdays(dt.date(2026, 9, 7), 12)
AFTER = weekdays(dt.date(2027, 1, 4), 12)


def figures(days, base, noise=0.6, seed=1, shift=None):
    rng = random.Random(seed)
    return {d: base + (shift(d) if shift else 0) + rng.gauss(0, noise) for d in days}


def test_a_real_improvement_is_found():
    """The changed trains gain 1 minute less lateness after the change; the comparison trains do not."""
    e = CC.estimate(figures(BEFORE, 2.0, seed=1), figures(BEFORE, 1.5, seed=2),
                    figures(AFTER, 1.0, seed=3), figures(AFTER, 1.5, seed=4), smallest=0.5)
    assert e.verdict == CC.IMPROVED and 0.6 < e.value < 1.6 and e.low > 0 and e.days_after == 60


def test_a_season_that_hits_both_groups_is_not_an_improvement():
    """Winter after the change makes every train a minute later: the comparison trains carry it too."""
    winter = (lambda d: 1.0)
    e = CC.estimate(figures(BEFORE, 2.0, seed=5), figures(BEFORE, 1.5, seed=6),
                    figures(AFTER, 2.0, seed=7, shift=winter), figures(AFTER, 1.5, seed=8, shift=winter), smallest=0.5)
    assert e.verdict == CC.NO_CLEAR and e.low >= -0.5 and e.high <= 0.5


def test_a_bad_spell_that_would_have_ended_anyway_is_not_an_improvement():
    """The changed trains had a bad last three weeks before the change (why they were changed); over a long before
    period that is not enough to call the change an improvement."""
    late = set(BEFORE[-15:])
    e = CC.estimate(figures(BEFORE, 2.0, seed=9, shift=lambda d: 1.0 if d in late else 0.0),
                    figures(BEFORE, 1.5, seed=10), figures(AFTER, 2.0, seed=11), figures(AFTER, 1.5, seed=12),
                    smallest=0.5)
    assert e.verdict != CC.IMPROVED


def test_too_few_days_says_so_and_how_many_more():
    e = CC.estimate(figures(BEFORE, 2.0, seed=13), figures(BEFORE, 1.5, seed=14),
                    figures(AFTER[:10], 1.2, seed=15), figures(AFTER[:10], 1.5, seed=16), smallest=0.5)
    assert e.verdict == CC.NOT_ENOUGH and e.more_days == 10 and "needs at least 20" in e.why
    noisy = CC.estimate(figures(BEFORE, 2.0, noise=3, seed=17), figures(BEFORE, 1.5, noise=3, seed=18),
                        figures(AFTER, 1.7, noise=3, seed=19), figures(AFTER, 1.5, noise=3, seed=20), smallest=0.5)
    assert noisy.verdict == CC.NOT_ENOUGH and noisy.more_days and "more days" in noisy.why


def test_coverage_that_differs_gives_no_verdict_and_ranges_repeat():
    args = (figures(BEFORE, 2.0, seed=1), figures(BEFORE, 1.5, seed=2), figures(AFTER, 1.0, seed=3),
            figures(AFTER, 1.5, seed=4))
    assert CC.estimate(*args, smallest=0.5, coverage=(95.0, 85.0)).verdict == CC.NO_VERDICT
    assert CC.estimate(*args, smallest=0.5) == CC.estimate(*args, smallest=0.5)          # (a fixed seed)


def point(loc, late, actual):
    return SimpleNamespace(loc=loc, late=late, actual=actual, stop=True)


def test_a_runs_figures():
    pts = [point("BRGHTN", 240, 7 * 3600 + 240), point("HYWRDSH", 360, 7 * 3600 + 1560),
           point("VICTRIC", 60, 8 * 3600 + 60)]
    f = CC.run_figures(pts, 60, CC.Aim(CC.PLACE, ("HYWRDSH",)))
    assert f.gained == 2.0 and f.at_place == 6.0 and f.destination == 1.0
    # (into the place: Brighton to Haywards Heath, starting 4 minutes late and 6 late there)
    assert f.journey == 22.0 and f.recovered == -2.0 and f.arrival_clock == 446.0
    whole = CC.run_figures(pts, 60, CC.Aim(CC.DESTINATION))
    assert whole.journey == 57.0 and whole.recovered == 3.0 and whole.arrival_clock == 481.0
    j = CC.run_figures(pts, None, CC.Aim(CC.JOURNEY, ("HYWRDSH", "VICTRIC")))
    assert j.journey == (8 * 3600 + 60 - 7 * 3600 - 1560) / 60 and j.destination is None
    runs = [(dt.date(2027, 1, 4), f), (dt.date(2027, 1, 4), CC.RunFigures(gained=0.0)), (dt.date(2027, 1, 5), j)]
    assert CC.daily(runs, "gained") == {dt.date(2027, 1, 4): 1.0}
    assert CC.t3_share([(None, f), (None, CC.RunFigures(at_place=1.0))]) == 50.0


def run(head, *calls):
    from rstools import trainchange as TC
    return TC.Run(head, tuple(TC.Stop(loc, t, t) for loc, t in calls))


def hm(h, m=0):
    return h * 3600 + m * 60


def test_comparison_trains_are_unchanged_the_same_way_and_not_knocked_on():
    old_1a01 = run("1A01AB", ("BRGHTN", hm(6, 40)), ("HYWRDSH", hm(7)), ("VICTRIC", hm(7, 50)))
    new_1a01 = run("1A01AB", ("BRGHTN", hm(6, 42)), ("HYWRDSH", hm(7, 2)), ("VICTRIC", hm(7, 52)))
    same = [run("1A11AB", ("BRGHTN", hm(7, 40)), ("HYWRDSH", hm(8)), ("VICTRIC", hm(8, 50))),      # comparison
            run("1A13AB", ("BRGHTN", hm(6, 44)), ("HYWRDSH", hm(7, 4)), ("VICTRIC", hm(7, 54))),     # knocked on
            run("2H40AB", ("VICTRIC", hm(6, 50)), ("HYWRDSH", hm(7, 30)), ("BRGHTN", hm(8))),        # other way
            run("1A21AB", ("BRGHTN", hm(10, 40)), ("HYWRDSH", hm(11)), ("VICTRIC", hm(11, 50))),     # too far off
            run("1A15AB", ("BRGHTN", hm(7, 10)), ("HYWRDSH", hm(7, 30)), ("VICTRIC", hm(8, 20)))]    # in a group
    got = CC.choose_trains([(old_1a01, new_1a01)], [old_1a01] + same, [new_1a01] + same, "HYWRDSH", ["1A15AB"])
    # one train the same way is too few: the search widens to either way, and says so
    assert [k.headcode for k in got.comparison] == ["2H40", "1A11"] and [k.headcode for k in got.spill] == ["1A13"]
    assert got.changed_new == [CC.TrainKey("1A01", "BRGHTN", hm(6, 42))]
    assert got.notes[0].startswith("Too few comparison trains the same way")
    assert "Only 2 comparison trains" in got.notes[1]
    one_way = CC.choose_trains([(old_1a01, new_1a01)], [old_1a01] + same, [new_1a01] + same, "HYWRDSH",
                               ["1A15AB", "2H40AB"])
    assert [k.headcode for k in one_way.comparison] == ["1A11"]


def version(head, dep):
    from rstools.livefeed import delays as DL
    return DL.Version(DL.Service(head, "BRGHTN", "VICTRIC", dep, dep + 3000), ("",),
                      SimpleNamespace(days=(0, 1, 2, 3, 4), valid_from="", valid_until="", plan="LTP"))


def made_up_runs(gain_of, seed=3):
    """A reader of made-up runs: each train starts 1 minute late at Brighton, gains gain_of(train, date) minutes into
    Haywards Heath (its journey into it 20 minutes plus what it gains) and arrives at Victoria a minute later."""
    from rstools.livefeed import delays as DL
    rng = random.Random(seed)

    def read(versions, dates):
        out = []
        for d in dates:
            for v in versions:
                g = gain_of(v.service.headcode, d) + rng.gauss(0, 0.5)
                dep = v.service.dep
                start, at = 60, 60 + g * 60
                pts = [DL.Point("BRGHTN", True, dep, dep, dep + start, start),
                       DL.Point("HYWRDSH", True, dep + 1200, dep + 1200, dep + 1200 + at, round(at)),
                       DL.Point("VICTRIC", True, dep + 3000, dep + 3000, dep + 3000 + at + 60, round(at + 60))]
                out.append(DL.Day(v.service, d, DL.HSP, pts, round(at + 60)))
        return out
    return read


PERIODS = CC.Periods((dt.date(2026, 9, 7), dt.date(2026, 11, 27)), (dt.date(2027, 1, 4), dt.date(2027, 3, 26)))
AIM = CC.Aim(CC.PLACE, ("HYWRDSH",))


def judged(gain_of):
    changed = [version("1A01", hm(6, 40)), version("1A03", hm(7, 10))]
    comp = [version("1A11", hm(7, 40)), version("1A21", hm(8, 10)), version("1A31", hm(8, 40))]
    spill = [version("1A05", hm(6, 44))]
    return CC.judge(AIM, "weekdays", (0, 1, 2, 3, 4), PERIODS, changed, changed, comp, comp, spill, spill,
                    made_up_runs(gain_of))


def after_change(d):
    return d >= PERIODS.after[0]


def test_a_change_that_helps_its_trains_and_knocks_on_its_neighbour():
    def gain(head, d):
        if head in ("1A01", "1A03"):
            return 1.0 if after_change(d) else 3.0                 # 2 minutes less lost after the change
        if head == "1A05":
            return 3.0 if after_change(d) else 1.0                 # its neighbour now loses them
        return 1.5
    r = judged(gain)
    assert r.headline.verdict == CC.IMPROVED and 1.7 < r.headline.value < 2.3
    assert r.spill["after"] > r.spill["before"] + 1.5              # (shown as knock-on, not hidden)
    assert r.coverage == (100.0, 100.0) and r.t3["changed after"] >= r.t3["changed before"]
    assert dt.date(2026, 12, 31) not in r.left_out                 # (not in either range)
    assert r.disrupted == [] and r.every_day is None              # (a calm period: no day left out for disruption)
    assert r.headline.days_before == 60 and r.headline.days_after == 59
    assert r.left_out == {dt.date(2027, 3, 26): "Good Friday"}


def test_winter_that_hits_every_train_is_no_clear_change():
    def gain(head, d):
        return (2.0 if after_change(d) else 1.0) + (0.5 if head in ("1A01", "1A03") else 0.0)
    r = judged(gain)
    assert r.headline.verdict == CC.NO_CLEAR


def test_padding_shows_beside_the_verdict():
    """Two minutes added to the plan into Haywards Heath: the trains run exactly as before, so they lose 2 minutes
    less against the new plan (improved, as the measure is against the plan in force), and the padding check shows
    their journey takes as long as before and they arrive no earlier."""
    from rstools.livefeed import delays as DL
    rng = random.Random(4)

    def read(versions, dates):
        out = []
        for d in dates:
            for v in versions:
                dep, padded = v.service.dep, v.service.headcode in ("1A01", "1A03") and after_change(d)
                booked = dep + 1200 + (120 if padded else 0)
                actual = dep + 60 + 1200 + 180 + rng.gauss(0, 30)          # (3 minutes lost, as always)
                pts = [DL.Point("BRGHTN", True, dep, dep, dep + 60, 60),
                       DL.Point("HYWRDSH", True, booked, booked, actual, round(actual - booked))]
                out.append(DL.Day(v.service, d, DL.HSP, pts, round(actual - booked)))
        return out
    changed = [version("1A01", hm(6, 40)), version("1A03", hm(7, 10))]
    comp = [version("1A11", hm(7, 40)), version("1A21", hm(8, 10)), version("1A31", hm(8, 40))]
    r = CC.judge(AIM, "weekdays", (0, 1, 2, 3, 4), PERIODS, changed, changed, comp, comp, [], [], read)
    assert r.headline.verdict == CC.IMPROVED and 1.8 < r.headline.value < 2.2
    assert abs(r.padding["journey after"] - r.padding["journey before"]) < 0.3
    assert abs(r.padding["arrival after"] - r.padding["arrival before"]) < 0.3


def filled_summary(folder, reasons=("To improve punctuality at Haywards Heath",)):
    """A change summary made from two real XMLs (test_changesummary.write_pair, with 4 unchanged trains), its
    Reason lines filled in as a planner would in Word: (summary, old XML, new XML)."""
    import re
    import zipfile
    import test_changesummary as tc
    from rstools import changesummary as CS
    old, new = tc.write_pair(os.path.join(folder, "in"), others=4)
    made = CS.run([old], [new], folder, real=False, reasons_file=os.path.join(folder, "none.json"))
    filled = os.path.join(folder, "filled.docx")
    with zipfile.ZipFile(made.path) as z, zipfile.ZipFile(filled, "w", zipfile.ZIP_DEFLATED) as out:
        for item in z.infolist():
            data = z.read(item.filename)
            if item.filename == "word/document.xml":
                text = data.decode()
                for reason in reasons:
                    text = re.sub(r"Reason: </w:t>", f"Reason: {reason}</w:t>", text, count=1)
                data = text.encode()
            out.writestr(item, data)
    os.remove(made.path)
    return filled, old, new


def make_smoke(folder):
    """The smoke list's change-check run: a filled-in summary and its XMLs in folder/cc, and an empty Live records
    folder (so the run reads nothing and is the same on every PC)."""
    filled_summary(os.path.join(folder, "cc"), ("To improve punctuality at Haywards Heath", "Driver request"))
    os.makedirs(os.path.join(folder, "cc", "records"), exist_ok=True)
    with open(os.path.join(folder, "cc", "records", "none kept.txt"), "w", encoding="utf-8") as fh:
        fh.write("No Live records: the check reads nothing here.\n")      # (so the sample files keep the folder)


def test_a_finished_summary_is_checked_end_to_end(tmp_path):
    """A change summary made from two real XMLs, its Reason line filled in as a planner would in Word, then checked
    on made-up runs where the retimed 1A trains lose 2 minutes less into Haywards Heath after the change."""
    filled, old, new = filled_summary(str(tmp_path))

    def gain(head, d):
        return (1.0 if after_change(d) else 3.0) if head in ("1A01", "1A03") else 1.5
    rep = CC.run_check(filled, [old], [new], PERIODS, source="hsp", read=made_up_runs(gain))
    assert not rep.unread and not rep.missing and len(rep.judged) == 1
    j = rep.judged[0]
    assert j.heading == "1A retimed 2 min later from Haywards Heath"
    assert j.understood == "aim: punctuality; place: Haywards Heath; trains: the 2 in this group"
    chosen = j.chosen["weekdays"]
    assert [k.headcode for k in chosen.changed_new] == ["1A01", "1A03"]
    # 1A11 is within 90 minutes at Haywards Heath; too few, so the search widens to 3 hours (1A13), never 1A15 (4)
    assert [k.headcode for k in chosen.comparison] == ["1A11", "1A13"] and "taken from either way" in chosen.notes[0]
    r = j.results[0]
    assert r.headline.verdict == CC.IMPROVED and 1.6 < r.headline.value < 2.4


def test_the_word_report_says_the_verdict_and_what_it_rests_on(tmp_path):
    import re
    import zipfile
    filled, old, new = filled_summary(str(tmp_path), ("To improve punctuality at Haywards Heath", "Driver request"))

    def gain(head, d):
        return (1.0 if after_change(d) else 3.0) if head in ("1A01", "1A03") else 1.5
    done = CC.run(filled, [old], [new], PERIODS, str(tmp_path / "out"), source="hsp", read=made_up_runs(gain))
    assert os.path.basename(done.path) == "Did the changes work – filled.docx"
    assert done.summary == "1 reason checked (improved 1); 1 reason not understood."
    with zipfile.ZipFile(done.path) as z:
        doc = re.sub(r"<[^>]+>", "", z.read("word/document.xml").decode())
    for words in ("Weekdays: Improved.", "Understood as: aim: punctuality; place: Haywards Heath",
                  "trains lost 2.1 min less on the way into Haywards Heath after the change (likely between 2",
                  "Days: 60 days before and 59 after; 1 left out (bank holidays and Christmas)",
                  "Reasons not understood", "Driver request", "1A11 09:00 Brighton", "Runs recorded: 100% before"):
        assert words in doc, words


def test_side_by_side_lists_each_reasons_verdict(tmp_path):
    from rstools.live import adapters
    from rstools.live.model import ADDED, CHANGED
    filled, old, new = filled_summary(str(tmp_path), ("To improve punctuality at Haywards Heath", "Driver request"))

    def gain(head, d):
        return (1.0 if after_change(d) else 3.0) if head in ("1A01", "1A03") else 1.5
    query = {"summary": filled, "old": [old], "new": [new], "periods": PERIODS, "source": "hsp", "key": ""}
    res = adapters.change_check(query, lambda m: None, read=made_up_runs(gain))
    first, unread = res.items
    assert (first.group, first.label, first.state, first.status) == (
        "Weekdays", "1A retimed 2 min later from Haywards Heath", ADDED, "Improved")
    assert first.notes[2] == "Weekdays: Improved." and [r.cells[0] for r in first.rows] == [
        "Changed", "Changed", "Comparison", "Comparison"]
    assert (unread.group, unread.state, unread.notes[0]) == ("Not understood", CHANGED, "Reason: Driver request")


def test_timing_tools_places_and_checks_the_change_checks_files(tmp_path):
    from rstools.timetable import choices as tt
    filled, old, new = filled_summary(str(tmp_path))
    placed = tt.place_checks([filled, old, str(tmp_path / "l.xlsx")], {})
    assert placed.files == {"summary": filled, "old": old, "old_load": str(tmp_path / "l.xlsx")}
    assert tt.place_checks([new], {"old": old}).files == {"new": new}
    assert tt.place_checks([old], {}, "summary").warning == tt.CC_DROP
    state = {**tt.defaults(), "cc_summary": filled, "cc_old": old, "cc_new": new, "cc_b1": "07/09/2026",
             "cc_b2": "27/11/2026", "cc_a1": "04/01/2027", "cc_a2": "26/03/2027", "cc_source": "live"}
    assert tt.check_check(state, False) == ""
    assert "Rail Data Marketplace key" in tt.check_check({**state, "cc_source": "both"}, False)
    assert tt.check_check({**state, "cc_new": old}, False).startswith("The same XML is in both timetables")
    assert tt.check_check({**state, "cc_b1": "31/02/2026"}, False)
    assert tt.from_settings(tt.settings_of(state))["cc_b1"] == "07/09/2026"


def test_audit5_a_place_is_found_on_hsps_runs_named_by_station_code():
    """Audit 5 (EN-1): HSP names its points by CRS and Live by TIPLOC, while the aim's places are the XML's TIPLOCs;
    every HSP run had no figure at a place, so a verdict rested on the days HSP missed."""
    from rstools.livefeed import delays as DL
    h = 8 * 3600
    hsp = [DL.Point("BTN", True, h, None, h + 60, 60), DL.Point("HHE", True, h + 1200, None, h + 1500, 300),
           DL.Point("VIC", True, h + 3600, None, h + 4200, 600)]
    live = [DL.Point("BRGHTN", True, h, h, h + 60, 60), DL.Point("HYWRDSH", True, h + 1200, h + 1200, h + 1500, 300),
            DL.Point("VICTRIC", True, h + 3600, h + 3600, h + 4200, 600)]
    for points in (hsp, live):
        at = CC.run_figures(points, 600, CC.Aim(CC.PLACE, ("HYWRDSH",)))
        assert (at.at_place, at.gained) == (5.0, 4.0)
        between = CC.run_figures(points, 600, CC.Aim(CC.JOURNEY, ("BRGHTN", "HYWRDSH")))
        assert between.journey == 24.0



def test_audit5_a_second_run_into_one_folder_adds_a_number(tmp_path):
    """RW-5: the report's name is taken, so the second run saves '... (2).docx' instead of failing."""
    filled, old, new = filled_summary(str(tmp_path), ("To improve punctuality at Haywards Heath", "Driver request"))
    out = tmp_path / "out"
    out.mkdir()
    paths = [CC.run(filled, [old], [new], PERIODS, str(out), source="hsp", read=made_up_runs(lambda h, d: 1.5)).path
             for _ in range(2)]
    assert [os.path.basename(p) for p in paths] == ["Did the changes work – filled.docx",
                                                     "Did the changes work – filled (2).docx"]


def test_changed_trains_are_read_on_a_weekday_they_run():
    """5.0.1: a Monday-only or Friday-only change was read on Wednesday, where its trains do not run."""
    from types import SimpleNamespace as NS

    from rstools.changecheck import reading_day
    weekdays = (0, 1, 2, 3, 4)
    assert reading_day("weekdays", weekdays, [NS(days=(0, 1, 2, 3, 4))]) == 2       # Wednesday when they run then
    assert reading_day("weekdays", weekdays, [NS(days=(0,))]) == 0                   # Mondays only
    assert reading_day("weekdays", weekdays, [NS(days=(4,)), NS(days=(3,))]) == 3   # the first they run on
    assert reading_day("weekdays", (4,), [NS(days=(0, 4))]) == 4                    # within the chosen periods
    assert reading_day("saturdays", (5,), [NS(days=(5,))]) == 5
    assert reading_day("weekdays", (1,), [NS(days=(0,))]) == 2                      # none in the periods: as before


def test_audit5_a_friday_trains_change_needs_four_fridays():
    """TIM-3: a train that runs on Fridays only needed 20 of them for a verdict."""
    def gain(head, d):
        return (1.0 if after_change(d) else 4.0) if head in ("1A01", "1A03") else 1.5
    fridays = [version(h, dep) for h, dep in (("1A01", 25200), ("1A03", 27000), ("1A11", 28800), ("1A13", 30600))]
    for v in fridays:
        v.train.days = {4}
    runs = made_up_runs(gain)
    r = CC.judge(CC.Aim(CC.DESTINATION), "weekdays", (0, 1, 2, 3, 4), PERIODS, fridays[:2], fridays[:2], fridays[2:],
                 fridays[2:], [], [], lambda versions, dates: runs(versions, [d for d in dates if d.weekday() == 4]))
    assert "a verdict needs at least" not in r.headline.why


def test_audit5_the_median_arrival_of_runs_either_side_of_midnight_is_midnight():
    """TIM-7: 23:59, 23:59:30, 00:00:30 and 00:01 gave a median of 12:00."""
    runs = [(dt.date(2026, 11, 2), CC.RunFigures(arrival_clock=c)) for c in (1439.0, 1439.5, 0.5, 1.0)]
    assert CC._median_clock(runs) == 0.0 and CC._median_clock([]) is None
    assert CC._median_clock([(runs[0][0], CC.RunFigures(arrival_clock=c)) for c in (480.0, 482.0)]) == 481.0


def test_audit5_stop_during_the_check_saves_no_report(tmp_path):
    """TIM-4: a check stopped part way saved a report of the reasons it had reached, as if they were all."""
    filled, old, new = filled_summary(str(tmp_path))
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(CC.CheckError, match="Stopped"):
        CC.run(filled, [old], [new], PERIODS, str(out), source="hsp", read=made_up_runs(lambda h, d: 1.0),
               stop=lambda: True)
    assert not os.listdir(out)
