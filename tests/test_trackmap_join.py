"""Track map view: one best view of a place - the sides of a station ('London Victoria' and 'London Victoria (C)')
are one place, and two pages that together show a place no one page shows whole are lined up and joined (only
where their tracks lie on each other). Synthetic pages only."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.trackmap.pdfmap import Label, MapPage, Track  # noqa: E402

LOCS = {"VICTRIE": "London Victoria", "VICTRIC": "London Victoria (C)", "VICTCS": "Victoria C.H.S.",
        "BTN": "Brighton", "BTNWALL": "Brighton Wall Siding", "LEWES": "Lewes (E)"}


def test_the_sides_of_a_station_are_one_place():
    from rstools.trackmap.engine import _places
    from rstools.trackmap.occupancy import place_locations, sides_of, station_of, whole_place
    assert station_of("London Victoria (C)") == "London Victoria" and station_of("Brighton") == "Brighton"
    assert sides_of(LOCS, "London Victoria (C)") == ["London Victoria", "London Victoria (C)"]
    assert whole_place(LOCS, "London Victoria (C)") == "London Victoria"
    assert whole_place(LOCS, "Lewes (E)") == "Lewes (E)"                    # only one side named: as it is
    assert whole_place(LOCS, "Brighton") == "Brighton"
    for name in ("London Victoria", "London Victoria (C)"):                   # whichever side is picked (with
        assert place_locations(LOCS, name) == ["VICTCS", "VICTRIC", "VICTRIE"]  # its carriage holding sidings,
    assert place_locations(LOCS, "Brighton") == ["BTN", "BTNWALL"]             # which the built-in Map names
    got = _places(LOCS, ["VICTRIC", "VICTRIE", "BTN", "VICTCS"])               # list puts at London Victoria)
    assert got["London Victoria"] == ["VICTRIC", "VICTRIE", "VICTCS"] and "London Victoria (C)" not in got
    assert "Victoria C.H.S." not in got


def test_a_followed_train_at_either_side_shows_the_whole_station():
    from rstools.trackmap.route import place_of
    assert place_of(LOCS, "VICTRIC") == place_of(LOCS, "VICTRIE") == "London Victoria"


def _railway(dx=0.0, dy=0.0, plats=("1", "2"), extra=()):
    """A station drawn as the books draw one: platform roads (running lines) ending at buffers on the right, a
    crossover, 'Plat n' labels above their ends, the station name and two siding names; moved by (dx, dy) as
    another page (of the same railway) would draw it."""
    ys = {"1": 300.0, "2": 250.0, "3": 200.0, "4": 150.0}
    tracks, labels = [], [Label("BRIGHTON", 650 + dx, 75 + dy, 12), Label("UP SIDINGS", 300 + dx, 120 + dy, 6),
                          Label("DOWN SIDINGS", 320 + dx, 340 + dy, 6), Label("LOVERS WALK", 120 + dx, 230 + dy, 6)]
    for p in plats:
        y = ys[p] + dy
        tracks.append(Track("running", [(480 + dx, y), (770 + dx, y)]))
        tracks.append(Track("points", [(440 + dx, y + 20), (480 + dx, y)]))
        tracks.append(Track("running", [(100 + dx, y + 20), (440 + dx, y + 20)]))
        labels.append(Label(f"Plat {p}", 745 + dx, y - 6, 5))
    for kind, pts in extra:
        tracks.append(Track(kind, [(x + dx, y + dy) for x, y in pts]))
    return tracks, labels


def _page(index, title, tracks, labels, width=842.0, codes=None):
    return MapPage(index, width, 595.0, title, tracks, labels, codes or {})


def test_two_pages_of_one_railway_are_lined_up_and_joined_without_drawing_anything_twice():
    from rstools.trackmap.join import join, offset
    a = _page(0, "Test 1", *_railway(plats=("1", "2")))
    b = _page(1, "Test 2", *_railway(dx=-200, dy=10, plats=("2", "3", "4")))
    shift = offset(a, b)
    assert shift is not None and abs(shift[0] - 200) < 0.5 and abs(shift[1] + 10) < 0.5
    both = join(a, b, shift)
    plats = sorted(lb.text for lb in both.labels if lb.text.startswith("Plat"))
    assert plats == ["Plat 1", "Plat 2", "Plat 3", "Plat 4"]                  # Plat 2 written once
    assert len(both.tracks) == 4 * 3 and both.title == "Test 1 + Test 2"
    assert sum(1 for lb in both.labels if lb.text == "BRIGHTON") == 1
    assert min(p[0] for t in both.tracks for p in t.pts) >= 0 and both.width >= 842


def test_pages_that_do_not_line_up_are_never_joined():
    from rstools.trackmap.join import offset
    a = _page(0, "Test 1", *_railway(plats=("1", "2")))
    tracks, labels = _railway(dx=-200, plats=("3", "4"))
    other = [Track(t.kind, [(x, y * 0.5 + 40) for x, y in t.pts]) for t in tracks]   # names in place, track not
    assert offset(a, _page(1, "Test 2", other, labels)) is None
    key = [Label(t, 60, 40 + 8 * i, 5) for i, t in enumerate(("CONTROLLED SIGNAL", "AUTOMATIC SIGNAL", "TRAP POINTS"))]
    t2, _l = _railway(plats=("3", "4"))
    assert offset(_page(0, "A", a.tracks, key), _page(1, "B", t2, key)) is None   # a key in one spot only
    assert offset(a, _page(1, "Test 2", [], [Label("BRIGHTON", 1, 1, 12)])) is None


def test_the_best_view_joins_pages_that_together_show_every_road_used(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap import engine
    from rstools.trackmap.join import books_of, parts_of
    a = _page(0, "Sussex 25", *_railway(plats=("1", "2")))
    b = _page(3, "Sussex 27", *_railway(dx=-200, dy=10, plats=("2", "3", "4")))
    maps = {"Sussex": [a, b]}
    monkeypatch.setattr(engine, "load_map", lambda n: maps[n])
    keys = [("BTN", "1"), ("BTN", "2"), ("BTN", "4")]
    names = {"BTN": "Brighton"}
    picks = engine.choose_pages(maps, "Brighton", keys, names, ["BTN"], {})
    singles = [c for c in picks if not parts_of(c.map_name)]
    assert max(len(c.found) for c in singles) == 2
    best = picks[0]
    assert parts_of(best.map_name) and best.found == frozenset(keys)
    assert parts_of(best.map_name) == [("Sussex", 0), ("Sussex", 3)] and best.book == "Sussex"
    assert best.name.startswith("Sussex 25 + Sussex 27") and books_of("Kent") == "Kent"
    page = engine.page_of(best.map_name, best.page.index)        # the view joined while choosing is used again
    assert page is best.page                                      # (audit 4: it was kept by ids, never matched)
    engine._JOINS.clear()
    page = engine.page_of(best.map_name, best.page.index)        # ... or made again from its name
    assert len(page.tracks) == len(best.page.tracks)
    assert engine.page_of(best.map_name, 0) is page               # once while its pages are unchanged
    full = engine.choose_pages(maps, "Brighton", keys[:2], names, ["BTN"], {})
    assert not parts_of(full[0].map_name)                         # one page shows them all: nothing joined


def test_a_view_whose_pages_no_longer_line_up_says_so(monkeypatch):
    from rstools.trackmap import engine
    from rstools.trackmap.join import joined_name
    from rstools.trackmap.pdfmap import TrackMapError
    a = _page(0, "Sussex 25", *_railway(plats=("1", "2")))
    maps = {"Sussex": [a, _page(3, "Sussex 27", [], [])]}
    monkeypatch.setattr(engine, "load_map", lambda n: maps[n])
    with pytest.raises(TrackMapError, match="no longer be lined up"):
        engine.page_of(joined_name([("Sussex", 0), ("Sussex", 3)]), 0)


def test_a_joined_view_is_reused_only_for_the_very_same_pages(monkeypatch):
    """The joined view is kept with the pages it was made from, not their ids: a page freed by then may leave its id
    to a new one (a test made one, ran in parallel, and got another test's joined page back)."""
    import copy

    from rstools.trackmap import engine
    from rstools.trackmap.join import joined_name
    a = _page(0, "Sussex 25", *_railway(plats=("1", "2")))
    b = _page(3, "Sussex 27", [], [])
    maps = {"Sussex": [a, b]}
    monkeypatch.setattr(engine, "load_map", lambda n: maps[n])
    name = joined_name([("Sussex", 0), ("Sussex", 3)])
    stale = object()
    monkeypatch.setitem(engine._JOINS, name, ((copy.copy(a), copy.copy(b)), stale))
    from rstools.trackmap.pdfmap import TrackMapError
    with pytest.raises(TrackMapError, match="no longer be lined up"):   # made afresh (these two do not line up)
        engine.page_of(name, 0)
    monkeypatch.setitem(engine._JOINS, name, ((a, b), stale))
    assert engine.page_of(name, 0) is stale                 # the same pages: the view made before


def test_copy_groups_and_page_quality_are_reused_only_for_the_very_same_pages(monkeypatch):
    """TM-3: the caches keep the objects they were worked out for, so a new edition's pages that happen to get the
    freed pages' id() are worked out afresh."""
    from types import SimpleNamespace as NS
    from rstools.trackmap import copies
    calls = []
    monkeypatch.setattr(copies, "group_of", lambda items: calls.append(1) or {})
    pages = [NS(index=0, width=1, height=1, labels=[], tracks=[1, 2, 3, 4])]
    copies.groups({"Sussex": pages})
    copies.groups({"Sussex": pages})
    assert len(calls) == 1                                           # the very same pages: reused
    copies.groups({"Sussex": list(pages)})                           # another list, same length and name
    assert len(calls) == 2
    page = NS(index=3, labels=[], tracks=[])
    copies._QUALITY[("Sussex", 3)] = (NS(index=3), (9.0, 9.0, 9.0))  # an old page's result under the same key
    assert copies.quality("Sussex", page) != (9.0, 9.0, 9.0)
    assert copies.quality("Sussex", page) == copies._QUALITY[("Sussex", 3)][1]
