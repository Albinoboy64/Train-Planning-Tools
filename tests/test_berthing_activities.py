"""Missing activities (STABLD, CET, WASH, attach, detach) and the berthing chart's highlights for them and for what
each part of a date split changes (synthetic Attune XML only)."""
import os
import sys
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import activities as A, engine  # noqa: E402
from rstools.berthing.xmlread import Move, UnitDiagram  # noqa: E402
from test_nextday import chart_tabs, later_plan, plan  # noqa: E402,F401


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


def test_the_chart_fills_units_missing_an_activity(plan):  # noqa: F811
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


def filled(plan, text, **kw):  # noqa: F811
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


def test_what_a_date_split_changes_is_filled_in_its_colour(plan):  # noqa: F811
    tabs = filled(plan, later_plan(arrive="22:45:00"), split_colours={})
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    main = next(v for n, v in tabs.items() if not n.endswith("16.09-11.12"))     # (the base tab: its own name)
    assert {v for v, f in later if f == "66FFFF"} == {"4 377 22+45"}        # only the changed arrival
    assert not any(f == "66FFFF" for _v, f in main)


@pytest.mark.parametrize("split_all", [False, True])
def test_changes_the_chart_does_not_show_split_and_fill_only_when_asked(plan, split_all):  # noqa: F811
    tabs = filled(plan, later_plan(), split_colours={"16/09/27 to 11/12/27": "FF7C80"}, split_all=split_all)
    if not split_all:
        assert tabs == {}
        return
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    assert {v for v, f in later if f == "FF7C80"} >= {"4 377 22+30"}       # BI1's new headcode, same look
