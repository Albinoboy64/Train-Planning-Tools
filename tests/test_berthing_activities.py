"""Missing activities (STABLD, CET, WASH, attach, detach) and the berthing chart's highlights for them and for what
each part of a date split changes (synthetic Attune XML only)."""
import os
import sys
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import activities as A, engine
from rstools.berthing.xmlread import Move, UnitDiagram
from test_nextday import later_plan

from rstools import datesplit as DS
from rstools.berthing import layout as L, rules as R, writer


def diag(key, moves, stops, days=(0,), start="", end=""):
    """A diagram: moves (origin, dep, dest, arr, headcode, units) in seconds, stops (moves before it, loc, ids)."""
    return UnitDiagram(key, "377/4", set(days), "L", 0,
                       [Move(hc, hc, o, t, dep, arr, [f"{key}{i}" for i in range(units)] if units > 1 else [])
                        for o, dep, t, arr, hc, units in moves], [], stops=list(stops), start=start, end=end)


def no_road(d, m, loc, arriving):
    return "S3"


def kinds(found):
    return sorted((m.kind, m.key) for m in found)


def test_a_diagram_that_ends_needs_stabld():
    ends = diag("BI1", [("BRGHTN", 3600, "HOVEY36", 4000, "5A01", 1)], [])
    kept = diag("BI2", [("BRGHTN", 3600, "HOVEY36", 4000, "5A02", 1)], [(1, "HOVEY36", ("STABLD",))])
    found = A.check({(0, "BI1"): ends, (0, "BI2"): kept}, [], no_road)
    assert kinds(found) == [("stabled", "BI1")]
    assert found[0].days == "Monday" and found[0].at == ((0, "BI1"),) and found[0].ends


def test_a_formation_change_in_the_day_needs_attach_or_detach():
    moves = [("BRGHTN", 3600, "HOVE", 4000, "5A01", 1), ("HOVE", 4600, "VIC", 9000, "1A02", 2),
             ("VIC", 9600, "HOVE", 14000, "1A03", 1)]
    bare = diag("BI1", moves, [(3, "HOVE", ("STABLD",))])
    done = diag("BI2", moves, [(1, "HOVE", ("ATTTT",)), (2, "VIC", ("DETACH",)), (3, "HOVE", ("STABLD",))])
    found = A.check({(0, "BI1"): bare, (0, "BI2"): done}, [], no_road)
    assert kinds(found) == [("attach", "BI1"), ("detach", "BI1")]


def night(day, key, nxt, position, road="S3"):
    return SimpleNamespace(day=day, key=key, loc="HOVEY36", road=road, position=position, next_day=day + 1,
                           next_key=nxt, train_in="5A01", train_out="5A02")


def test_cet_is_due_only_as_far_along_the_road_as_it_reaches():
    """CET is done for the 2nd unit from the end units leave by on road S3; the 1st without it is listed, the 3rd
    (beyond the CET point's reach) is not."""
    best = {}
    for n, cet in ((1, False), (2, True), (3, False)):
        best[(0, f"BI{n}")] = diag(f"BI{n}", [("BRGHTN", 3600, "HOVEY36", 80000, "5A01", 1)],
                                   [(1, "HOVEY36", ("STABLD",) + (("CET",) if cet else ()))])
        best[(1, f"BI{n + 10}")] = diag(f"BI{n + 10}", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 1)], [],
                                        days=(1,))
    links = [night(0, f"BI{n}", f"BI{n + 10}", n) for n in (1, 2, 3)]
    found = [m for m in A.check(best, links, no_road) if m.kind == "cet"]
    assert kinds(found) == [("cet", "BI1")] and "up to the 2nd unit" in found[0].why


def test_units_berthed_apart_that_leave_coupled_need_an_attach_in_any_of_their_diagrams():
    best = {(0, "BI1"): diag("BI1", [("BRGHTN", 3600, "HOVEY36", 80000, "5A01", 1)], [(1, "HOVEY36", ("STABLD",))]),
            (1, "BI5"): diag("BI5", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 2)], [(1, "BRGHTN", ("STABLD",))],
                             days=(1,))}
    assert kinds(A.check(best, [night(0, "BI1", "BI5", 1)], no_road)) == [("attach", "BI1")]
    best[(1, "BI5")].moves[0].coupled[:] = ["BI5", "BI6"]
    best[(1, "BI6")] = diag("BI6", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 2)],
                            [(0, "HOVEY36", ("ATTACH",)), (1, "BRGHTN", ("STABLD",))], days=(1,))
    assert not [m for m in A.check(best, [night(0, "BI1", "BI5", 1)], no_road) if m.kind == "attach"]


def test_a_wash_one_version_has_is_due_in_another_that_stands_as_long():
    def version(days, stand, wash, start="", end=""):
        return diag("BI1", [("VIC", 3600, "BRGHTN", 7200, "1A01", 1), ("BRGHTN", 7200 + stand, "VIC", 12000,
                                                                       "1A02", 1)],
                    [(1, "BRGHTN", ("WASH",) if wash else ())], days=days, start=start, end=end)
    found = A.across_versions([version((0,), 3600, True), version((1,), 3600, False),
                               version((2,), 1200, False), version((3,), 3600, False, "2027-09-16", "2027-12-11")],
                              no_road)
    assert sorted((m.kind, m.days) for m in found) == [("wash", "Thursday"), ("wash", "Tuesday")]
    assert "(16/09/27 to 11/12/27) has none" in next(m.why for m in found if m.days == "Thursday")
    # (22 Dec 2026) a part of a date split lists only the versions it shows: the main part shows Thursday's
    # earlier version (washed), so the later one without a wash is not put on its cell; the later part shows it
    early = version((3,), 3600, True, "2027-05-16", "2027-09-15")
    late = version((3,), 3600, False, "2027-09-16", "2027-12-11")
    assert A.across_versions([early, late], no_road, None, {(3, "BI1"): early}) == []
    assert [m.at for m in A.across_versions([early, late], no_road, None, {(3, "BI1"): late})] == [((3, "BI1"),)]


def test_the_chart_fills_units_missing_an_activity(plan):
    """The plan's diagrams have no STABLD (their notes are only text), so with the option every unit is filled in
    the stabled colour and listed in the Notes."""
    (plan / "later.xml").write_text(later_plan())
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), activity_colours=dict(A.COLOURS))
    wb = openpyxl.load_workbook(r.chart)
    fills = {c.fill.fgColor.rgb[-6:] for ws in wb for row in ws.iter_rows() for c in row
             if c.value and c.fill.fill_type}
    notes = [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value]
    wb.close()
    assert A.COLOURS["stabled"] in fills and "Missing activities:" in notes
    assert any("Stabled – It ends here with no STABLD." in n for n in notes)
    plain = engine.generate([str(plan / "later.xml")], out_dir=str(plan), name="plain")
    wb = openpyxl.load_workbook(plain.chart)
    assert not any(c.fill.fill_type and c.fill.fgColor.rgb[-6:] == A.COLOURS["stabled"]
                   for ws in wb for row in ws.iter_rows() for c in row)
    wb.close()


def filled(plan, text, **kw):
    """Each split tab's (value, fill) for every filled cell."""
    (plan / "later.xml").write_text(text)
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True, **kw)
    wb = openpyxl.load_workbook(r.chart)
    out = {ws.title: {(str(c.value), c.fill.fgColor.rgb[-6:]) for row in ws.iter_rows() for c in row
                      if c.value and c.fill.fill_type == "solid"}
           for ws in wb if ws.title.startswith("Hove Yard")
           and any(str(c.value).startswith("Runs ") for row in ws.iter_rows(max_row=3) for c in row)}
    wb.close()
    return out


# (22 Dec 2026) a part's colour is also its tabs': the built-in layout's tabs are 00B0F0 blue and 00B050 green,
# so the part skips 00B0F0 and 00CC99 (too like the green)
FIRST_FREE = DS.COLOURS[2]


def test_what_a_date_split_changes_is_filled_in_its_colour(plan):
    tabs = filled(plan, later_plan(arrive="22:45:00"), split_colours={})
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    main = next(v for n, v in tabs.items() if not n.endswith("16.09-11.12"))     # (the base tab: its own name)
    first = FIRST_FREE                     # (the first part's own colour: the first the layout's tabs leave free)
    assert {v for v, f in later if f == first} == {"4 377 22+45"}          # only the changed arrival
    assert not any(f == first for _v, f in main)


@pytest.mark.parametrize("split_all", [False, True])
def test_changes_the_chart_does_not_show_split_and_fill_only_when_asked(plan, split_all):
    tabs = filled(plan, later_plan(), split_colours={"16/09/27 to 11/12/27": "FF7C80"}, split_all=split_all)
    if not split_all:
        assert tabs == {}
        return
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    assert {v for v, f in later if f == "FF7C80"} >= {"4 377 22+30"}       # BI1's new headcode, same look


def test_date_split_colours_are_never_a_marks_colour(plan):
    """4.46.1: the parts' colours were the rules' and activities' own (turquoise = Blocked, lavender = Over capacity,
    pink = Stabled), so the colour key could not tell a change from a mark."""
    from rstools.berthing import chart
    marks = set(R.RULE_COLOURS.values()) | set(A.COLOURS.values()) | {chart.STP_FILL, chart.FLAG_FILL}
    assert not marks & set(DS.COLOURS) and len(set(DS.COLOURS)) == len(DS.COLOURS)


def test_a_split_colour_skips_one_the_marks_use(monkeypatch):
    class Part:
        def __init__(self, n):
            self.n = n

        def dates(self):
            return f"part {self.n}"
    found = [Part(0), Part(1), Part(2)]
    monkeypatch.setattr(DS, "main", lambda spans: spans[0])
    monkeypatch.setattr(DS, "carried", lambda spans, kept: kept)
    assert DS.colours_for(found, {}, [DS.COLOURS[0]]) == {"part 1": DS.COLOURS[1], "part 2": DS.COLOURS[2]}
    assert DS.colours_for(found, {"part 1": "ABCDEF"}, []) == {"part 1": "ABCDEF", "part 2": DS.COLOURS[0]}
    # an old default the window saved as if chosen, that a mark uses, is changed; one no mark uses is kept
    old = {"part 1": "CCC0DA", "part 2": "66FFFF"}
    assert DS.colours_for(found, old, ["CCC0DA"]) == {"part 1": DS.COLOURS[0], "part 2": "66FFFF"}


def test_a_broken_rule_is_not_a_change_in_the_colour_key():
    """A rule mark becomes words with Highlight only what changed, as a change does, but the key names it as the
    rule, never as a date split's or a round's change of the same colour."""
    lav = R.RULE_COLOURS[R.OVER]
    key = [("fill", lav, "Berthing rule broken: Over capacity"), ("change", lav, "Changed in Post Summer TT")]
    ruled = L.Cell("BI1", fill=lav, changed=True, rule=True)
    assert writer.key_lines([ruled], key) == [("fill", lav, "Berthing rule broken: Over capacity")]
    shade = L.text_shade(lav).upper()
    assert writer.key_lines([ruled], key, words=True) == [("text", shade, "Berthing rule broken: Over capacity")]
    split = L.Cell("BI2", fill=lav, changed=True)
    assert writer.key_lines([split], key) == [("fill", lav, "Berthing rule broken: Over capacity; Changed in Post "
                                                            "Summer TT")]


def test_with_marks_and_splits_on_the_base_tab_names_no_change(plan):
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True, split_colours={},
                        activity_colours=dict(A.COLOURS), rule_colours=dict(R.RULE_COLOURS), colour_key=True)
    wb = openpyxl.load_workbook(r.chart)
    tabs = [ws for ws in wb if ws.title.startswith("Hove Yard")]
    base = next(ws for ws in tabs if not ws.title.endswith("16.09-11.12"))
    later = next(ws for ws in tabs if ws.title.endswith("16.09-11.12"))
    key_of = {ws.title: [c.value for c in ws["T"][1:] if c.value] for ws in tabs}
    assert not any(str(v).startswith("Changed in") for v in key_of[base.title])
    changed = [v for v in key_of[later.title] if str(v).startswith("Changed in")]
    assert changed and not any("Berthing rule" in v or "Missing activity" in v for v in changed)
    fills = {c.fill.fgColor.rgb[-6:] for row in later.iter_rows(max_col=18) for c in row
             if c.value and c.fill.fill_type == "solid"}
    assert FIRST_FREE in fills and later.sheet_properties.tabColor.rgb[-6:] == FIRST_FREE


def test_a_chosen_split_colour_a_mark_uses_is_warned_of(plan):
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True,
                        split_colours={"16/09/27 to 11/12/27": "ABCDEF"},           # (chosen, not an old default)
                        activity_colours={**A.COLOURS, "stabled": "ABCDEF"})
    said = [w for w in r.warnings if w.startswith("These date splits share a colour")]
    assert said and "Missing activity: Stabled" in said[0] and "Name the date splits..." in said[0]


def test_every_mark_has_its_own_colour():
    """(17 Dec 2026, the owner: never one colour for two issues) the activities', rules' and other marks' fills are
    all different, and none is a date split's."""
    from rstools.berthing import chart
    marks = list(A.COLOURS.values()) + list(R.RULE_COLOURS.values()) + [chart.STP_FILL, chart.FLAG_FILL]
    assert len(set(marks)) == len(marks) and not set(marks) & set(DS.COLOURS)


def test_a_made_chart_names_no_earlier_round():
    """A chart made from an XML has no earlier round: a split's colour on a cell not marked changed (a departure of
    the same stay) is that split's, never one marked before as well."""
    key = [("change", DS.COLOURS[0], "Changed in Summer TT")]
    cells = [L.Cell("BI1", fill=DS.COLOURS[0], changed=True), L.Cell("BI1", fill=DS.COLOURS[0])]
    assert writer.UNKNOWN in str(writer.key_lines(cells, key))
    assert writer.key_lines(cells, key, earlier=False) == [("fill", DS.COLOURS[0], "Changed in Summer TT")]


def facilities(cet_roads=(), wash=(), wash_times=None, cet_times=None, places=("SEA", "SEASDG", "SEAWSH")):
    got = R.Facilities(cet_roads=set(cet_roads), cet_named={t for t, _r in cet_roads}, wash=set(wash),
                       wash_read=bool(wash), wash_times=dict(wash_times or {}), cet_times=dict(cet_times or {}))
    got.places = {t: frozenset(places) for t in places}
    return got


def test_cet_and_wash_are_looked_for_only_where_they_can_be_done():
    """CET on a road that is not a CET road, and a wash where there is no washer, are not missing."""
    best = {}
    for n, cet in ((1, False), (2, True)):
        best[(0, f"BI{n}")] = diag(f"BI{n}", [("BRGHTN", 3600, "HOVEY36", 80000, "5A01", 1)],
                                   [(1, "HOVEY36", ("STABLD",) + (("CET",) if cet else ()))])
        best[(1, f"BI{n + 10}")] = diag(f"BI{n + 10}", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 1)], [],
                                        days=(1,))
    links = [night(0, "BI1", "BI11", 1), night(0, "BI2", "BI12", 1)]

    def cets(found=None):
        return [m.key for m in A.check(best, links, no_road, found) if m.kind == A.CET]
    assert cets() == ["BI1"]
    assert cets(facilities(cet_roads={("HOVEY36", "S1")}, places=("HOVEY36",))) == []
    assert cets(facilities(cet_roads={("HOVEY36", "S3")}, places=("HOVEY36",))) == ["BI1"]
    washed = diag("BI5", [("BRGHTN", 3600, "HOVEY36", 4000, "5A05", 1)], [(1, "HOVEY36", ("STABLD", "WASH"))],
                  days=(0,))
    bare = diag("BI5", [("BRGHTN", 3600, "HOVEY36", 4000, "5A05", 1)], [(1, "HOVEY36", ("STABLD",))], days=(1,))
    assert [m.kind for m in A.across_versions([washed, bare], no_road)] == ["wash"]
    elsewhere = facilities(wash={"OTHER"}, places=("OTHER",))
    assert A.across_versions([washed, bare], no_road, elsewhere) == []


SEA_NAMES = {"SEA": "Seaville", "SEASDG": "Seaville Sidings", "SEAWSH": "Seaville Washer"}
WASH_TIMES = {t: ((1, 9, 1200, ""),) for t in ("SEA", "SEASDG", "SEAWSH")}


def shunt(key, dep, arr, acts=(), before=None, after=None, via=False):
    """A unit that comes into Seaville's platform at `before`, shunts to the sidings (through the washer as its own
    stop when `via`) and leaves at `after`."""
    moves = [("BRGHTN", 3600, "SEA", before or dep - 600, "2A01", 1)]
    stops = []
    if via:
        mid = (dep + arr) // 2
        moves += [("SEA", dep, "SEAWSH", mid, "5A01", 1), ("SEAWSH", mid, "SEASDG", arr, "5A01", 1)]
        stops.append((2, "SEAWSH", ("WASH",)))
    else:
        moves.append(("SEA", dep, "SEASDG", arr, "5A01", 1))
        if acts:
            stops.append((2, "SEASDG", tuple(acts)))
    if after:
        moves.append(("SEASDG", after, "BRGHTN", after + 3600, "5A02", 1))
    return diag(key, moves, stops)


def timing(*ds):
    found = facilities(wash={"SEA", "SEASDG", "SEAWSH"}, wash_times=WASH_TIMES)
    return kinds(A.wash_timing({(0, d.key): d for d in ds}, no_road, found, lambda f: 4, SEA_NAMES))


def test_a_shunt_with_the_time_for_a_wash_needs_one():
    assert timing(shunt("BI1", 36000, 37200)) == [("wash", "BI1")]                  # 20 minutes, no WASH
    assert timing(shunt("BI1", 36000, 37200, ["WASH"])) == []


def test_a_wash_without_the_time_is_marked():
    assert timing(shunt("BI1", 36000, 36600, ["WASH"])) == [("wash_short", "BI1")]  # 10 minutes with WASH


def test_moves_through_a_washer_count_as_one_shunt():
    assert timing(shunt("BI1", 36000, 37200, via=True)) == []                       # 20 minutes through it
    assert timing(shunt("BI1", 36000, 36600, via=True)) == [("wash_short", "BI1")]


def test_a_wash_that_could_fit_is_marked_apart():
    """10 minutes and no WASH: with time before it (in at the platform at 09:00) and after it (out at 12:00), a
    wash would fit; another train through the sidings either side leaves no room."""
    roomy = shunt("BI1", 36000, 36600, before=32400, after=43200)
    assert timing(roomy) == [("wash_fit", "BI1")]
    in_before = shunt("BI2", 35400, 35940, before=35000, after=40000)           # in by 09:59
    out_after = shunt("BI3", 36700, 37000, before=36650, after=40000)           # out from 10:11
    assert ("wash_fit", "BI1") not in timing(roomy, in_before, out_after)


def ud(key, moves, stops, fleet="377/4"):
    """A diagram of Monday: moves (origin, dep, dest, arr, headcode, coupled front first) in seconds."""
    return UnitDiagram(key, fleet, {0}, "L", 0, [Move(hc, hc, o, t, dep, arr, list(cp)) for o, dep, t, arr, hc, cp
                                                 in moves], [], stops=list(stops))


def joins(found):
    """The attach and detach findings (the made-up diagrams of the next day have no STABLD of their own)."""
    return [k for k in kinds(found) if k[0] in ("attach", "detach")]


def link(key, nxt, day=0, loc="BRGHTN"):
    return SimpleNamespace(day=day, key=key, loc=loc, road="1", position=0, next_day=day + 1, next_key=nxt,
                           train_in="2E35", train_out="2K02")


def test_a_maint_diagram_is_not_checked():
    """(18 Dec 2026, the owner: no false errors) a MAINT diagram is a maintenance move, not a unit: it ending with
    no STABLD, or changing its formation with no ATTACH, is no fault."""
    maint = ud("BI9001", [("BRGHTN", 3600, "HOVE", 4000, "5Y01", ()), ("HOVE", 4600, "VIC", 9000, "5Y02", ("A", "B"))],
               [], fleet="MAINT")
    assert A.check({(0, "BI9001"): maint}, [], no_road) == []
    assert A.across_versions([maint, maint], no_road) == []


def test_a_detach_the_other_unit_has_where_the_train_comes_in_counts():
    """Brighton: BI1 and BI2 come in on 2E35; BI1 berths and BI2 goes on, with DETACH in its diagram where 2E35
    came in (not at its end). BI1 leaves alone the next day: the detach is planned, so it is not listed."""
    bi1 = ud("BI1", [("HOVE", 80000, "BRGHTN", 80600, "2E35", ("BI1", "BI2"))], [(1, "BRGHTN", ("STABLD",))])
    bi2 = ud("BI2", [("HOVE", 80000, "BRGHTN", 80600, "2E35", ("BI1", "BI2")),
                     ("BRGHTN", 81000, "BRGHWS", 81300, "5T95", ())],
             [(1, "BRGHTN", ("DETACH",)), (2, "BRGHWS", ("STABLD",))])
    bi3 = UnitDiagram("BI3", "377/4", {1}, "L", 0, [Move("2K02", "2K02", "BRGHTN", "VIC", 25000, 30000, [])], [])
    best = {(0, "BI1"): bi1, (0, "BI2"): bi2, (1, "BI3"): bi3}
    assert joins(A.check(best, [link("BI1", "BI3")], no_road)) == []
    no_detach = dict(best)
    no_detach[(0, "BI2")] = ud("BI2", [("HOVE", 80000, "BRGHTN", 80600, "2E35", ("BI1", "BI2")),
                                      ("BRGHTN", 81000, "BRGHWS", 81300, "5T95", ())], [(2, "BRGHWS", ("STABLD",))])
    assert joins(A.check(no_detach, [link("BI1", "BI3")], no_road)) == [("detach", "BI1"), ("detach", "BI2")]


def test_an_attach_or_detach_in_the_diagrams_of_the_units_that_join_or_leave_counts():
    """Overnight: BI1 berths alone and BI2 comes in later and couples on (ATTACH at the end of its diagram); the next
    day's BI3 and BI4 leave together. And the other way: BI5 and BI6 come in together, and the unit that is left
    behind has DETACH at the start of its next diagram (BI8). Neither is listed."""
    bi1 = ud("BI1", [("HOVE", 79000, "BRGHTN", 79600, "5A01", ())], [(1, "BRGHTN", ("STABLD",))])
    bi2 = ud("BI2", [("HOVE", 82000, "BRGHTN", 82600, "5A02", ())], [(1, "BRGHTN", ("ATTACH", "STABLD"))])
    out = [Move("2K02", "2K02", "BRGHTN", "VIC", 25000, 30000, ["BI3", "BI4"])]
    bi3, bi4 = (UnitDiagram(k, "377/4", {1}, "L", 0, out, []) for k in ("BI3", "BI4"))
    met = {(0, "BI1"): bi1, (0, "BI2"): bi2, (1, "BI3"): bi3, (1, "BI4"): bi4}
    assert joins(A.check(met, [link("BI1", "BI3"), link("BI2", "BI4")], no_road)) == []
    bare = dict(met)
    bare[(0, "BI2")] = ud("BI2", [("HOVE", 82000, "BRGHTN", 82600, "5A02", ())], [(1, "BRGHTN", ("STABLD",))])
    assert joins(A.check(bare, [link("BI1", "BI3"), link("BI2", "BI4")], no_road)) == [("attach", "BI1"),
                                                                                      ("attach", "BI2")]
    came = [("HOVE", 79000, "BRGHTN", 79600, "1C94", ("BI5", "BI6"))]
    bi5, bi6 = ud("BI5", came, [(1, "BRGHTN", ("STABLD",))]), ud("BI6", came, [(1, "BRGHTN", ("STABLD",))])
    bi7 = UnitDiagram("BI7", "377/4", {1}, "L", 0, [Move("1C91", "1C91", "BRGHTN", "VIC", 25000, 30000, [])], [])
    bi8 = UnitDiagram("BI8", "377/4", {1}, "L", 0, [Move("1C89", "1C89", "BRGHTN", "VIC", 26000, 31000, [])], [],
                      stops=[(0, "BRGHTN", ("DETACH",))])
    leaves = {(0, "BI5"): bi5, (0, "BI6"): bi6, (1, "BI7"): bi7, (1, "BI8"): bi8}
    assert joins(A.check(leaves, [link("BI5", "BI7"), link("BI6", "BI8")], no_road)) == []


def test_an_attach_in_the_day_the_joining_unit_has_counts():
    """BI1 runs alone, then on as the rear of 1A02 with BI2, whose diagram has the ATTACH: not listed for BI1."""
    bi1 = ud("BI1", [("BRGHTN", 3600, "HOVE", 4000, "5A01", ()), ("HOVE", 4600, "VIC", 9000, "1A02", ("BI2", "BI1"))],
             [(2, "VIC", ("STABLD",))])
    bi2 = ud("BI2", [("LOVRSWS", 3000, "HOVE", 4200, "5A03", ()), ("HOVE", 4600, "VIC", 9000, "1A02", ("BI2", "BI1"))],
             [(1, "HOVE", ("ATTACH",)), (2, "VIC", ("STABLD",))])
    assert joins(A.check({(0, "BI1"): bi1, (0, "BI2"): bi2}, [], no_road)) == []


def test_a_departure_no_unit_is_linked_into_is_marked_too():
    """(5.0.39) Two units' missing wash was in the Activities list and on the STP macro's chart but not marked on the
    app's: they leave with no unit linked in, and only linked stays were marked."""
    from rstools.berthing import engine
    from rstools.berthing.stays import build
    from rstools.berthing.xmlread import BerthXML
    ds = [diag("BI1", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 1), ("BRGHTN", 25000, "VIC", 30000, "1A02", 1)],
               [(0, "HOVEY36", ("WASH",))], days=(0,)),
          diag("BI1", [("HOVEY36", 20000, "BRGHTN", 21000, "5A02", 1), ("BRGHTN", 25000, "VIC", 30000, "1A02", 1)],
               [], days=(1,))]
    x = BerthXML("x.xml", "", "", {"HOVEY36": "Hove Yard"}, {}, ds)
    b = build([x])
    lone = [s for s in b.alone if s.loc == "HOVEY36" and s.depart.day == 1]
    lines = engine._mark_activities([x], None, b, dict(A.COLOURS))
    assert len(lone) == 1 and lone[0].marks == ("", A.COLOURS["wash"])
    assert any("Hove Yard" in t and "BI1" in t and "Wash" in t for t in lines)
