"""Which units really run together on a coupled train (rstools.coupling, 17 Dec 2026), from synthetic diagrams."""
import os
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import coupling  # noqa: E402


def diag(key, start, end, train="5B65", days=(1,)):
    return NS(key=key, days=set(days), start=start, end=end, moves=[NS(train=train)])


# BI125 works 5B65 most of the year, BI214 in the summer; BI138 runs with whichever it is
POOL = [diag("BI125", "2027-05-18", "2027-07-13"), diag("BI125", "2027-08-31", "2027-12-07"),
        diag("BI214", "2027-07-20", "2027-08-24"), diag("BI138", "2027-05-18", "2027-12-07")]
LISTED = ["BI125", "BI214", "BI138", "BI138"]


def test_a_week_of_every_date_keeps_one_place_for_alternates():
    ranges = coupling.day_ranges(POOL)
    assert coupling.together(LISTED, 1, "BI138", "5B65", ranges) == ["BI125", "BI138"]
    assert coupling.together(LISTED, 1, "BI214", "5B65", ranges) == ["BI214", "BI138"]   # its own place kept


def test_on_a_date_only_the_units_working_that_date():
    ranges = coupling.day_ranges(POOL)
    assert coupling.together(LISTED, 1, "BI138", "5B65", ranges, "2027-08-03") == ["BI214", "BI138"]
    assert coupling.together(LISTED, 1, "BI138", "5B65", ranges, "2027-06-01") == ["BI125", "BI138"]


def test_units_that_do_run_together_and_unknown_units_are_kept():
    pool = POOL + [diag("BI3", "2027-06-01", "2027-06-30")]
    ranges = coupling.day_ranges(pool)
    assert coupling.together(["BI125", "BI3", "BI138", "SU9"], 1, "BI138", "5B65", ranges) == \
        ["BI125", "BI3", "BI138", "SU9"]                           # SU9: another XML's unit, not known here
    assert coupling.together([], 1, "BI138", "5B65", ranges) == []


def test_a_diagram_on_another_weekday_does_not_count():
    ranges = coupling.day_ranges([diag("BI1", "", ""), diag("BI2", "", "", days=(5,))])
    assert ranges.get((1, "BI2", "5B65")) is None and ranges[(5, "BI2", "5B65")] == (("", ""),)


def test_audit5_by_weekday_no_more_units_than_ever_run_at_once():
    """Alternates with partly overlapping dates: longest first once gave four places where at most three units ever
    run on one date (own A all period, U0 1-53, U1 64-69, U2 11-12, U3 23-64, U4 65-89; days from 1 Jan 2026)."""
    import datetime as dt
    from rstools.coupling import together

    def iso(n):
        return (dt.date(2026, 1, 1) + dt.timedelta(days=n)).isoformat()
    spans = {"A": (0, 99), "U0": (1, 53), "U1": (64, 69), "U2": (11, 12), "U3": (23, 64), "U4": (65, 89)}
    ranges = {(0, k, "T"): ((iso(a), iso(b)),) for k, (a, b) in spans.items()}
    got = together(list(spans), 0, "A", "T", ranges)
    most = max(sum(1 for a, b in spans.values() if a <= d <= b) for d in range(100))
    assert len(got) == most == 3 and got[0] == "A" and "U0" in got     # (each place kept by its longest runner)
