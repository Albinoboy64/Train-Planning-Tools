"""Did the change work? (rstools.changecheck): reasons read into aims, the days left out, and the verdicts on made-up
daily figures with known effects, including the research chat's traps (opus-05): a season shared by both groups,
a bad spell that would have ended anyway, and too few days."""
import datetime as dt
import os
import random
import sys
from types import SimpleNamespace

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
