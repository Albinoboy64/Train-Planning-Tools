"""Why a date split is there (rstools.splitcause) and staggered changes (rstools.datesplit.without_staggers), on
made-up diagrams."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import datesplit as DS
from rstools import splitcause as SC

ALL = frozenset(range(7))
D = dt.date


def leg(train, dep, arr, origin="BRGHTN", dest="VICTRIC", units=1):
    return SC.Leg(train, origin, dest, dep * 60, arr * 60, units)


def ver(key, start, end, legs, days=ALL, notes=()):
    return SC.Version(key, frozenset(days), start, end, "377/4", tuple(legs), tuple(notes))


OCT4, FIRST, LAST = D(2027, 10, 4), D(2027, 5, 16), D(2027, 12, 11)


def two(before, after, split=OCT4, first=FIRST, last=LAST):
    """Diagrams that run `before` until the day before `split` and `after` from it; the parts."""
    out = []
    for i, (b, a) in enumerate(zip(before, after)):
        out += [ver(f"BI{i}", first, split - dt.timedelta(days=1), b), ver(f"BI{i}", split, last, a)]
    return out, DS.Span(first, split - dt.timedelta(days=1)), DS.Span(split, last)


def test_longer_running_times_in_autumn_look_like_leaf_fall():
    vs, a, b = two([[leg(f"1A{i:02}", 600 + i, 660 + i)] for i in range(10)],
                   [[leg(f"1A{i:02}", 600 + i, 663 + i)] for i in range(10)])
    c = SC.compare(vs, a, b, {"BRGHTN": "Brighton", "VICTRIC": "London Victoria"}.get)
    assert c.retimed == 10 and c.longer == 10 and c.minutes == 3
    assert c.cause == "Leaf fall"
    assert c.days_text() == "Every day" and c.area().startswith("Mainly Brighton – London Victoria (10)")
    assert "10 trains retimed (10 with longer running times, usually +3 min)" in c.what()
    spring, a2, b2 = two([[leg("1A01", 600, 660)]] * 4, [[leg("1A01", 600, 665)]] * 4, split=D(2027, 6, 1))
    assert SC.compare(spring, a2, b2).cause == ""          # (only a summer timetable and leaf fall are named)


def test_a_summer_with_fewer_trains_and_trains_turned_short():
    vs, a, b = two([[leg("1A01", 600, 660), leg("1A02", 700, 760)]] * 5, [[leg("1A01", 600, 660)]] * 5,
                   split=D(2027, 7, 17), last=D(2027, 9, 4))
    assert SC.compare(vs, a, b).cause == "Summer timetable"
    vs, a, b = two([[leg("1A01", 600, 660), leg("1A02", 700, 760)]] * 5, [[leg("1A01", 600, 660)]] * 5,
                   split=D(2027, 7, 17))
    assert SC.compare(vs, a, b).cause == ""                # (runs on to December: not within the summer)
    vs, a, b = two([[leg("1A01", 600, 660)]] * 4, [[leg("1A01", 600, 640, dest="CLPHMJC")]] * 4,
                   split=D(2027, 6, 1))
    c = SC.compare(vs, a, b)
    assert c.rerouted == 1 and c.cause == ""


def test_notes_only_renumbered_and_ending_diagrams():
    vs, a, b = two([[leg("1A01", 600, 660)]], [[leg("1A01", 600, 660)]])
    vs[0] = ver("BI0", a.start, a.end, [leg("1A01", 600, 660)], notes=("BI3 05+00",))
    vs[1] = ver("BI0", b.start, b.end, [leg("1A01", 600, 660)], notes=("BI4 05+00",))
    c = SC.compare(vs, a, b)
    assert c.notes == 7 and c.cause == "" and "only other notes" in c.what()
    vs, a, b = two([[leg("1A01", 600, 660)]] * 3, [[leg("1B01", 605, 665)]] * 3, split=D(2027, 6, 1))
    assert SC.compare(vs, a, b).renumbered == 1
    gone = [ver(f"BI{i}", D(2027, 5, 16), D(2027, 9, 15), [leg(f"1A{i:02}", 600, 660)]) for i in range(4)]
    c = SC.compare(gone, DS.Span(D(2027, 5, 16), D(2027, 9, 15)), DS.Span(D(2027, 9, 16), D(2027, 12, 11)))
    assert c.stopped == 28 and c.cause == ""


def test_the_end_of_a_change_is_named_and_patterns_show_it():
    """A summer (BI0 and BI1 changed 17/07 to 27/08) then back: the third part goes back to the first."""
    first, s, e, last = D(2027, 5, 16), D(2027, 7, 17), D(2027, 8, 27), D(2027, 12, 11)
    vs = []
    for i in range(4):
        usual = [leg(f"1A{i:02}", 600, 660), leg(f"1B{i:02}", 700, 760)]
        if i < 3:
            vs += [ver(f"BI{i}", first, s - dt.timedelta(days=1), usual), ver(f"BI{i}", s, e, usual[:1]),
                   ver(f"BI{i}", e + dt.timedelta(days=1), last, usual)]
        else:
            vs.append(ver(f"BI{i}", first, last, usual))
    spans = [DS.Span(first, s - dt.timedelta(days=1)), DS.Span(s, e), DS.Span(e + dt.timedelta(days=1), last)]
    steps = SC.steps(vs, spans)
    assert steps[0][1].cause == "Summer timetable"
    assert steps[1][1].cause == "Back to the diagrams of 16/05/27 to 16/07/27"  # (the last is the main part)
    pats = SC.patterns(vs, spans)
    assert pats[0] == ("A B A", 21, 3, "Every day") and pats[1] == ("A A A", 7, 1, "Every day")


def test_a_staggered_change_is_taken_into_its_period():
    """A leaf-fall change from Monday 4 October for weekdays and Saturday 9 October for Saturdays: the part from
    Monday 4 to Friday 8 October is a stagger, taken into the leaf fall, not left out as a short week."""
    first, last = D(2027, 5, 16), D(2027, 12, 11)
    items = []
    for k in range(40):
        days = frozenset({5}) if k < 10 else frozenset(range(5))
        start = D(2027, 10, 9) if k < 10 else D(2027, 10, 4)
        items += [DS.Dated(first, start - dt.timedelta(days=1), days, (k, "usual")),
                  DS.Dated(start, last, days, (k, "leaf"))]
    found = DS.spans(items, first, last)
    assert [s.dates() for s in found] == ["16/05/27 to 03/10/27", "04/10/27 to 08/10/27", "09/10/27 to 11/12/27"]
    shown, short, taken = DS.settle(found, items)
    assert [s.dates() for s in shown] == ["16/05/27 to 03/10/27", "04/10/27 to 11/12/27"] and short == []
    assert [(s.dates(), s.kind) for s in taken] == [("04/10/27 to 08/10/27", "stagger")]
    assert DS.settle(found, items, show=True)[0] == found
    assert DS.main(DS.settle(found, items, show=True)[0]).start == DS.main(shown).start     # (the same main part)


def test_a_tiny_change_in_a_week_is_no_stagger():
    """A week where a diagram runs a version neither neighbour has is not a stagger (it stays a short week)."""
    first, last = D(2027, 5, 16), D(2027, 12, 11)
    items = [DS.Dated(first, last, ALL, (k, "usual")) for k in range(1, 30)]
    items += [DS.Dated(first, D(2027, 10, 2), ALL, (0, "a")), DS.Dated(D(2027, 10, 3), D(2027, 10, 8), ALL, (0, "b")),
              DS.Dated(D(2027, 10, 9), last, ALL, (0, "c"))]
    found = DS.spans(items, first, last)
    shown, short, taken = DS.settle(found, items)
    assert [(s.dates(), s.kind) for s in short] == [("03/10/27 to 08/10/27", "short")] and taken == []


def test_weekdays_are_said_plainly():
    assert SC.weekdays_text(range(7)) == "Every day" and SC.weekdays_text(range(5)) == "Mon–Fri"
    assert SC.weekdays_text([5, 6]) == "Weekends" and SC.weekdays_text([0, 1, 2, 3, 4, 6]) == "Every day but Sat"
    assert SC.weekdays_text([4, 6]) == "Fri, Sun" and SC.weekdays_text([1, 2, 3]) == "Tue–Thu"


def test_a_trent_print_is_read_as_versions():
    from rstools.statspack.trent import TrentData, TrentDiagram, TrentRow

    def row(loc, dep, hc, positions=("1",)):
        return TrentRow(loc, None, dep, hc, "", list(positions), None)
    d = TrentDiagram("BI", "1", "SX", "LTP", "16/05/2027", "11/12/2027", "377/4",
                     [row("BRGHTN", 600, "1A01"), row("HYWRDSH", 620, "1A01"), row("VICTRIC", 660, ""),
                      row("VICTRIC", 700, "1A02", ("1", "2")), row("BRGHTN", 760, "")])
    vs = SC.from_trent(TrentData("x.docx", [d], []))
    assert vs[0].days == frozenset(range(5)) and vs[0].start == D(2027, 5, 16)
    assert [(g.train, g.origin, g.dest, g.dep, g.arr, g.units) for g in vs[0].legs] == [
        ("1A01", "BRGHTN", "VICTRIC", 36000, 39600, 1), ("1A02", "VICTRIC", "BRGHTN", 42000, 45600, 2)]


def test_a_part_without_a_weekday_leaves_its_pattern_cell_blank():
    """A part of Monday to Friday only (a stagger) has no Saturday: a Saturday diagram's cell is blank there, not
    '–' (not running)."""
    first, last = D(2027, 5, 16), D(2027, 12, 11)
    vs = [ver("BI1", first, last, [leg("1A01", 600, 660)], days={5}),
          ver("BI2", first, D(2027, 10, 3), [leg("1B01", 600, 660)], days=range(5)),
          ver("BI2", D(2027, 10, 4), last, [leg("1B01", 600, 663)], days=range(5))]
    spans = [DS.Span(first, D(2027, 10, 3)), DS.Span(D(2027, 10, 4), D(2027, 10, 8)), DS.Span(D(2027, 10, 9), last)]
    pats = {p: (n, days) for p, n, _k, days in SC.patterns(vs, spans)}
    assert pats == {"A  A": (1, "Sat"), "A B B": (5, "Mon–Fri")}
    assert "A  A".split(" ") == ["A", "", "A"]                               # (the report's cells)


def test_what_changes_says_the_biggest_change_first():
    c = SC.Change(retimed=14, longer=1, added=94, removed=142)
    assert c.what().startswith("142 trains taken out; 94 trains added; 14 trains retimed (1 with longer")
    assert SC.Change().what() == "Nothing that runs changes"


def test_a_kept_name_follows_its_part_when_the_dates_move():
    """'Autumn' was kept for 09/10/27 to 03/12/27; the part is now 03/10/27 to 11/12/27 (a stagger and a small split
    taken in): the name, and its colour, go with it. A part with its own name keeps it; a name kept for another
    timetable's dates goes nowhere; clearing a carried name clears the old one too."""
    parts = [DS.Span(D(2027, 5, 16), D(2027, 7, 16)), DS.Span(D(2027, 7, 17), D(2027, 8, 27)),
             DS.Span(D(2027, 10, 3), D(2027, 12, 11))]
    kept = {"09/10/27 to 03/12/27": "Autumn", "17/07/27 to 15/08/27": "Summer", "17/07/27 to 27/08/27": "Summer 2",
            "21/09/26 to 12/12/26": "Last year"}
    assert DS.carried(parts, kept) == {"17/07/27 to 27/08/27": "Summer 2", "03/10/27 to 11/12/27": "Autumn"}
    assert [s.label() for s in DS.name_all(parts, kept)] == ["16/05/27 to 16/07/27", "Summer 2", "Autumn"]
    assert DS.colours_for(parts, {"17/07/27 to 15/08/27": "FFC000"})["17/07/27 to 27/08/27"] == "FFC000"
    typed = {"16/05/27 to 16/07/27": "", "17/07/27 to 27/08/27": "Summer 2", "03/10/27 to 11/12/27": "Leaf fall"}
    merged = DS.merge_names(kept, typed, parts)
    assert merged["03/10/27 to 11/12/27"] == "Leaf fall" and "09/10/27 to 03/12/27" not in merged
    cleared = DS.merge_names(kept, {"03/10/27 to 11/12/27": ""}, parts)
    assert "09/10/27 to 03/12/27" not in cleared and DS.carried(parts, cleared).get("03/10/27 to 11/12/27") is None
    assert DS.span_of("16/09/27") == DS.Span(D(2027, 9, 16), D(2027, 9, 16)) and DS.span_of("Autumn") is None


def test_audit5_the_guide_gives_the_cause_windows_the_code_uses():
    """CAL-6: Help names the summer and leaf fall windows by the dates SUMMER and LEAF_FALL hold."""
    import calendar

    from rstools import guide

    def day(md):
        return f"{md[1]} {calendar.month_name[md[0]]}"
    text = " ".join(p for _c, secs in guide.GUIDE for _s, paras in secs for p in paras)
    assert f"Summer timetable, for a part within {day(SC.SUMMER[0])} to {day(SC.SUMMER[1])}" in text
    assert f"Leaf fall, for a part within {day(SC.LEAF_FALL[0])} to {day(SC.LEAF_FALL[1])}" in text
    assert "mid-July" not in text and "mid-December" not in text


def test_the_periods_are_named_by_their_causes():
    """The merge check's period names (5.0.88): a part beside a named one is named from it, two alike keep their
    dates, and nothing is named where no cause is known."""
    parts = [DS.Span(D(2027, 5, 16), D(2027, 7, 17)), DS.Span(D(2027, 7, 18), D(2027, 9, 4)),
             DS.Span(D(2027, 9, 5), D(2027, 10, 3)), DS.Span(D(2027, 10, 4), D(2027, 12, 11))]
    at = [s.dates() for s in parts]
    causes = {at[1]: "Summer timetable", at[3]: "Leaf fall"}
    assert SC.period_names(parts, causes) == dict(zip(at, ["Pre-summer", "Summer", "Post-summer", "Leaf fall"]))
    assert SC.period_names(parts, {at[3]: "Leaf fall"}) == {
        **{d: f"Pre-leaf fall ({d})" for d in at[:3]}, at[3]: "Leaf fall"}
    assert SC.period_names(parts, {}) == {}


def test_the_main_part_is_named_from_the_part_before_it():
    """The part every other is compared with has no change of its own: a leaf fall longer than a short part before it
    was left without a name, and took *Post-summer* from the part before (5.0.91)."""
    vs, a, b = two([[leg(f"1A{i:02}", 600 + i, 660 + i)] for i in range(10)],
                   [[leg(f"1A{i:02}", 600 + i, 663 + i)] for i in range(10)], first=D(2027, 9, 1))
    assert DS.main([a, b]) == b and SC.details(vs, [a, b])[a.dates()].cause == ""
    causes = SC.main_cause(vs, [a, b])
    assert causes == {b.dates(): "Leaf fall"} and SC.main_cause(vs, [a]) == {}
    assert SC.period_names([a, b], causes) == {a.dates(): "Pre-leaf fall", b.dates(): "Leaf fall"}
