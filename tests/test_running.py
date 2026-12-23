"""Trains drawn on their way between stations on the track map, and two versions of a train compared on the map from
Side by side's own trains (train prints, VPTs, timetables) with no Attune XML (synthetic data only)."""
import os
import sys


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _page():
    """A strip of line: BRIGHTON on the left, PRESTON PARK on the right; a lower line joined by a crossover."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    tracks = [Track("running", [(0.0, 100.0), (300.0, 100.0)]), Track("running", [(300.0, 100.0), (600.0, 100.0)]),
              Track("points", [(200.0, 100.0), (240.0, 130.0)]), Track("running", [(240.0, 130.0), (600.0, 130.0)]),
              Track("running", [(0.0, 300.0), (600.0, 300.0)])]
    labels = [Label("BRIGHTON", 50, 80, 8), Label("PRESTON PARK", 550, 80, 8), Label("HOVE", 550, 150, 8)]
    return MapPage(0, 700, 400, "Strip 1", tracks, labels)


def _print(dep, arr, plat="1"):
    from rstools.timetable.prints import Call, PrintTrain
    calls = [Call("Brighton", "brighton", {"wtt_dep": dep}, "", {"plat": plat}, "BRGHTN"),
             Call("Preston Park", "preston park", {"wtt_arr": arr}, "", {}, "PRSTPRK")]
    return PrintTrain("1A23", "", "SX", [], calls, "prints.docx", ident="1A23BS")


def test_the_way_along_the_tracks_and_where_a_train_is_between_stations():
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph, locate
    page = _page()
    g = TrackGraph(page)
    places = Places(page, g)
    a, b, c = places.where("BRGHTN", "Brighton"), places.where("PRSTPRK", "Preston Park"), places.where("HOVE", "Hove")
    assert a == (50.0, 100.0) and b == (550.0, 100.0) and c == (550.0, 130.0)     # on the nearest track
    assert g.path(a, c) == [(50.0, 100.0), (200.0, 100.0), (240.0, 130.0), (550.0, 130.0)]   # over the crossover
    r = Route("1A01XX", "k", "p", {0}, [Point("BRGHTN", "Brighton", None, 3600),
                                        Point("JUNK", "Nowhere Jn", None, 3900, stops=False),     # not on the page
                                        Point("HOVE", "Hove", 4200, None)])
    assert locate(r, 3500, places) is None                                      # not started
    half = locate(r, 3900, places)
    assert half is not None and half.moving and half.frm == "Nowhere Jn" and half.to == "Hove"
    assert half.front[1] == 130.0 and 240 < half.front[0] < 550                  # half way along, past the points
    assert half.body[-1] == half.front and len(half.body) >= 2
    assert locate(r, 4300, places) is None and locate(r, 4300, places, linger=600).frm == "Hove"
    assert locate(r, 3000, places, linger=600).front == a                       # waiting to leave its first stop


def test_a_print_train_is_read_as_its_route_and_two_are_compared():
    from rstools.trackmap.route import compare_trains, from_print
    r = from_print(_print("0600", "0610½"))
    assert r.train == "1A23BS" and r.days == {0, 1, 2, 3, 4}
    assert [(p.loc, p.arr, p.dep, p.plat) for p in r.points] == [("BRGHTN", None, 6 * 3600, "1"),
                                                                 ("PRSTPRK", 6 * 3600 + 630, None, "")]
    cmp = compare_trains(_print("0600", "0610"), _print("0603", "0614", "2"), notes=["Time changed"])
    assert not cmp.xml_a and not cmp.xml_b and cmp.headcode == "1A23"
    assert any(c.startswith("Leaves 06:03 (was 06:00") for c in cmp.changes)
    assert any("platform 1 -> 2" in c for c in cmp.changes)
    from rstools.timetable.parse import Event, TTrain
    tt = TTrain("OUT SX", "1A23", "1A23", "GTR", "SX", "", 0,
                [Event("brighton", "Brighton", "dep", "0600", "0600"),
                 Event("preston park", "Preston Park", "arr", "0610", "0610"),
                 Event("preston park", "Preston Park", "dep", "0611", "0611")])
    cmp = compare_trains(tt, None, ("Network Rail", "GTR"))
    assert cmp.a is not None and [p.name for p in cmp.a.points] == ["Brighton", "Preston Park"]
    assert cmp.b is None and cmp.changes[0].startswith("Taken off in the gtr plan")


def test_a_page_with_yellow_bars_a_signal_box_and_a_curve_in_pieces_is_read_as_its_lines():
    """The Bognor Regis page (Sussex 81): the yellow 'No TCODS' bars are not track, the signal box drawn as four
    sidings is not a siding, and a curve drawn in short pieces joins the lines it leaves (synthetic shapes)."""
    from rstools.trackmap.pdfmap import _drop_boxes, _join_pieces, _snap_ends, _thick_kind
    assert _thick_kind((249, 237, 148), 8.0, 300.0) == "pale"
    assert _thick_kind((66, 48, 146), 3.0, 300.0) == "running"
    box = [{"kind": "siding", "pts": [(0, 0), (40, 0)]}, {"kind": "siding", "pts": [(40, 0), (40, 25)]},
           {"kind": "siding", "pts": [(40, 25), (0, 25)]}, {"kind": "siding", "pts": [(0, 25), (0, 0)]},
           {"kind": "siding", "pts": [(8, 12), (35, 12)]}, {"kind": "siding", "pts": [(100, 100), (300, 100)]}]
    _drop_boxes(box)
    assert [t["pts"] for t in box] == [[(100, 100), (300, 100)]]
    tracks = [{"kind": "running", "pts": [(0.0, 100.0), (200.0, 100.0)]},
              {"kind": "running", "pts": [(240.0, 130.0), (400.0, 130.0)]}]
    pieces = [{"kind": "running", "pts": [(200.0, 100.0), (210.0, 105.0)]},        # the curve down to the lower line
              {"kind": "running", "pts": [(210.0, 105.0), (222.0, 118.0)]},
              {"kind": "running", "pts": [(222.0, 118.0), (240.0, 130.0)]},
              {"kind": "running", "pts": [(399.0, 126.0), (399.0, 131.0)]}]        # a buffer stop across the end
    _join_pieces(tracks, pieces)
    assert tracks[0]["pts"][-1] == (240.0, 130.0) and len(tracks) == 2
    assert tracks[1]["pts"] == [(240.0, 130.0), (400.0, 130.0)]
    leave = [{"kind": "running", "pts": [(0.0, 100.0), (300.0, 100.0)]},
             {"kind": "running", "pts": [(150.0, 104.0), (200.0, 130.0)]}]        # stops short of the line it leaves
    _snap_ends(leave)
    assert leave[1]["pts"][0] == (150.0, 100.0)


def test_the_follow_and_compare_decisions_need_no_window():
    """IMP-30: what the track map window shows while following or comparing a train is decided in
    rstools.trackmap.follow, without a window: the trains shown, their timing points, the trains drawn on their way and
    the words beside the map."""
    import subprocess
    probe = ("import sys; import rstools.trackmap.follow; "
             "sys.exit(1 if [m for m in sys.modules if m.split('.')[0] in ('tkinter', '_tkinter')] else 0)")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert subprocess.run([sys.executable, "-c", probe], cwd=root, check=False).returncode == 0
    from rstools.trackmap import follow as F
    from rstools.trackmap.route import compare_trains, from_print
    from rstools.trackmap.running import Places, TrackGraph, locate
    cmp = compare_trains(_print("0600", "0610"), _print("0603", "0614", "2"), notes=["Time changed"])
    assert F.route_only(cmp) and not F.route_only(None)
    assert F.shown_routes(None, cmp) == [cmp.a, cmp.b]
    names, keys = F.extra(F.shown_routes(None, cmp))
    assert names == {"BRGHTN": "Brighton", "PRSTPRK": "Preston Park"} and keys == [("BRGHTN", "1"), ("BRGHTN", "2")]
    page = _page()
    places = Places(page, TrackGraph(page))
    t = 6 * 3600 + 5 * 60
    drawn = F.runs(cmp, None, True, False, True, False, lambda r, linger: locate(r, t, places, linger=linger),
                   lambda _train: False, "#unit", "#picked")
    assert [(style, lines) for _run, style, lines, _c, _route in drawn] == [
        ("ghost", ["Original", "1A23 to Preston Park"]), ("run", ["Updated", "1A23 to Preston Park"])]
    rows = F.compare_rows(cmp, t, True, False)
    assert rows[0] == ("Comparing 1A23\n", "head") and ("What changed\n", "head") in rows
    assert ("In Side by side\n", "head") in rows and any("Time changed" in text for text, _tag in rows)
    assert F.follow_text(cmp.b, cmp, t).startswith("Comparing 1A23: Updated drawn as usual")
    follow = from_print(_print("0600", "0610"))
    assert F.follow_text(follow, None, t).startswith(f"Following {follow.label()}: ")
    assert F.lead(None, follow, "x.xml", t) == (follow, "x.xml")
    alone = F.runs(None, follow, False, False, True, False, lambda r, linger: locate(r, t, places, linger=linger),
                   lambda _train: False, "#unit", "#picked")
    assert [(style, lines, colour) for _run, style, lines, colour, _route in alone] == [
        ("run", ["1A23", "to Preston Park"], "#picked")]
    assert F.runs(None, follow, False, False, True, False, lambda r, linger: locate(r, t, places, linger=linger),
                  lambda _train: True, "#unit", "#picked") == []          # drawn by its units at the place
