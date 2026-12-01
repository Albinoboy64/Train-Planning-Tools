"""Other operators' trains on the track map view: read from their own CIF, VPT or XML, made into the map's routes,
and drawn while they run over the page and while they stand at a stop, in a colour each (synthetic files only)."""
import os
import sys
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import others_fixture as F  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    return tmp_path


def _cif(path):
    """SW's 1X50 Hove 22:50 - Brighton 23:00 (platform 7) and 1X51 back at 06:00, on weekdays."""
    return F.make_cif(path, [
        F.schedule("Z10001", "1X50", "1111100", "SW", [("HOVE", "", "2250", ""), ("BRGHTN", "2300", "", "7")]),
        F.schedule("Z10002", "1X51", "1111100", "SW", [("BRGHTN", "", "0600", "7"), ("HOVE", "0610", "", "")])])


def test_other_operators_files_become_track_map_routes_marked_with_their_operator(home):
    from rstools.trackmap.otherops import operators_in, routes_on
    routes = routes_on([_cif(str(home / "sw.cif"))], 0)
    assert [r.headcode for r in routes] == ["1X51", "1X50"]                   # in time order
    late = routes[1]
    assert late.operator == "SW" and not late.units and late.days == {0, 1, 2, 3, 4}
    assert [(p.loc, p.arr, p.dep, p.plat) for p in late.points] == [
        ("HOVE", None, 22 * 3600 + 50 * 60, ""), ("BRGHTN", 23 * 3600, None, "7")]
    assert late.where(22 * 3600 + 55 * 60).state == "moving"
    assert operators_in(routes) == ["SW"]
    assert routes_on([_cif(str(home / "sw2.cif"))], 6) == []                   # none run on Sundays


def test_a_vpt_gives_each_point_the_line_it_leaves_on(home):
    from test_timetable import vpt_1h05, write_vpt
    from rstools.stationbook import read_plan
    from rstools.trackmap.route import from_plan_train
    path = str(home / "o.vpt")
    write_vpt(path, [vpt_1h05()])
    plan = read_plan(path)
    t = plan.trains["1H05BS"][0]
    r = from_plan_train(t, plan.locations, "AA")
    assert [p.loc for p in r.points] == [c.loc for c in t.calls]
    for i, code in t.lines.items():                  # the leg into call i: the line call i - 1 leaves on
        assert r.points[i - 1].line == code
    assert any(p.line for p in r.points) and r.operator == "AA"
    assert r.points[0].arr is None and r.points[-1].dep is None


def test_times_out_of_order_never_run_a_train_backwards():
    from rstools.stationbook import Call, Train
    from rstools.trackmap.route import from_plan_train
    t = Train("2B01", {0}, "L", [Call("A", None, None, 1000, None, "", True, True),
                                 Call("B", 900, None, 950, None, "", True, True),
                                 Call("C", None, None, None, None, "", False, False),       # no time: left out
                                 Call("D", 2000, None, None, None, "", True, True)])
    r = from_plan_train(t, {"A": "Aston"})
    assert [p.loc for p in r.points] == ["A", "B", "D"] and r.points[0].name == "Aston"
    assert r.points[1].arr == 1000 and r.points[1].dep == 1000


def test_other_operators_trains_are_drawn_moving_and_at_their_stops_in_their_colour():
    from rstools.trackmap.follow import runs
    from rstools.trackmap.operators import OTHER_GREY
    state = {"1X50": True, "1X51": False}

    def locate(r, _linger):
        return NS(moving=state[r.headcode], to="Brighton", frm="Hove", body=[(0, 0), (1, 1)], front=(1, 1))
    theirs = [NS(train=hc + "ZZ", headcode=hc, operator="SW", fleets=[], units=[]) for hc in ("1X50", "1X51")]
    on_page = lambda _t: True                          # noqa: E731  (a GTR train of the same ID stands there)
    got = runs(None, None, False, False, False, True, locate, on_page, "#000", "#F00", others=theirs,
               op_colours={"SW": "#123456"})
    assert [(s, lines, c) for _r, s, lines, c in got] == [
        ("other", ["SW 1X50", "to Brighton"], "#123456"), ("other", ["SW 1X51", "at Hove"], "#123456")]
    plain = runs(None, None, False, False, True, False, locate, on_page, "#000", "#F00", others=theirs,
                 op_colours={"SW": "#123456"})
    assert {c for _r, _s, _l, c in plain} == {OTHER_GREY}                       # operator colours not shown


def test_each_other_operator_has_its_own_colour_every_time():
    from rstools.trackmap.operators import COLOURS, OTHER_COLOURS, other_colour, other_colours
    assert other_colour("SE") == other_colour("se") and other_colour("SE") in OTHER_COLOURS
    assert not set(OTHER_COLOURS) & set(COLOURS.values())
    codes = [f"O{i}" for i in range(len(OTHER_COLOURS))]
    got = other_colours(codes)
    assert len(set(got.values())) == len(codes)                                # no two share one while there are
    assert other_colours(["SE"]) == {"SE": other_colour("SE")}


def test_the_window_lists_other_operators_and_shows_them_on_the_legend(home, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import rstools.trackmap.window as w
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app = NS(opts=NS(trackmap_xml="", trackmap_place="", trackmap_show={}, trackmap_others=[], save=lambda: None))
        monkeypatch.setattr(w, "_opts", lambda _app: app.opts)
        win = w.TrackMapWindow(root)
        assert win.others_btn.cget("text") == "Other operators' files..."
        path = _cif(str(home / "sw.cif"))
        win._set_others([path])
        assert app.opts.trackmap_others == [path] and win.others_btn.cget("text").endswith("(1)...")
        from waiting import wait_until
        assert wait_until(root, lambda: bool(win._other_routes), 30)
        from rstools.trackmap.operators import other_colour
        assert win._other_colours == {"SW": other_colour("SW")}
        assert any(isinstance(c, tk.Frame) for c in win.other_legend.winfo_children())
        assert win._all_routes == win._routes + win._other_routes
        win._set_others([])
        assert win._other_routes == [] and not win.other_legend.winfo_children()
        win._close()
    finally:
        root.destroy()
