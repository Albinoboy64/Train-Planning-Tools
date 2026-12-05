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
        win.day_var.set(w.DAY_NAMES[0])     # a Monday: the window starts on today, and these trains run weekdays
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


def test_a_vpt_of_the_same_timetable_gives_the_xmls_trains_their_running_lines():
    """The Attune XML gives no running lines: with a VPT of the same timetable each XML train takes the VPT train's
    timing points (its passing points, platforms and line codes), matched by headcode, first point and start (within
    VPT_MATCH); a platform the XML gives is kept; trains the VPT has not got are as they were."""
    from rstools.trackmap.route import Point, Route, VPT_MATCH, with_running_lines
    xml = [Route("1A23XX", "k1", "x", {0}, [Point("BRGHTN", "Brighton", None, 3600, "7"),
                                             Point("VICTRIC", "London Victoria (C)", 7200, None, "")],
                 units=["U1"], fleets=["377"]),
           Route("2B45XX", "k2", "x", {0}, [Point("HOVE", "Hove", None, 3600, ""), Point("BRGHTN", "Brighton", 3900,
                                                                                         None, "")])]
    vpt = [Route("1A23", "", "v", {0}, [Point("BRGHTN", "Brighton", None, 3660, "6", line="UFL"),
                                         Point("PRST", "Preston Park", None, 3900, "", stops=False, line="UFL"),
                                         Point("VICTRIC", "London Victoria (C)", 7140, None, "15", line="")],
                 operator="AA"),
           Route("2B45", "", "v", {0}, [Point("HOVE", "Hove", None, 3600 + VPT_MATCH + 60, "1"),
                                         Point("BRGHTN", "Brighton", 3960 + VPT_MATCH, None, "2")], operator="AA")]
    got, n = with_running_lines(xml, vpt)
    assert n == 1 and got[1] is xml[1]                                   # (2B45 starts too far apart)
    first = got[0]
    assert [p.loc for p in first.points] == ["BRGHTN", "PRST", "VICTRIC"]
    assert [p.plat for p in first.points] == ["7", "", "15"] and [p.line for p in first.points][:2] == ["UFL", "UFL"]
    assert first.train == "1A23XX" and first.units == ["U1"] and first.operator == "" and not first.points[1].stops


def test_the_window_takes_running_lines_from_the_vpt_chosen(home, monkeypatch):
    """The optional VPT box: empty with a note on what it is for; a VPT chosen by hand is used and kept; one beside
    the XML is found by itself when none was chosen by hand; clearing the box stops using it."""
    tk = pytest.importorskip("tkinter")
    import rstools.trackmap.window as w
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app = NS(opts=NS(trackmap_xml="", trackmap_place="", trackmap_show={}, trackmap_others=[], trackmap_vpt="",
                         trackmap_vpt_by_hand=False, save=lambda: None))
        monkeypatch.setattr(w, "_opts", lambda _app: app.opts)
        win = w.TrackMapWindow(root)
        assert win.vpt_var.get() == "" and win.vpt_info.cget("text") == ""
        path = str(home / "plan.vpt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("not a vpt")
        win._set_vpt(path)
        assert app.opts.trackmap_vpt == path and app.opts.trackmap_vpt_by_hand and win.vpt_var.get() == path
        assert "chosen" in win.vpt_info.cget("text")
        win._set_vpt("")
        assert app.opts.trackmap_vpt == "" and not app.opts.trackmap_vpt_by_hand and win.vpt_var.get() == ""
        xml = home / "timetable.xml"
        xml.write_text("<x/>", encoding="utf-8")
        win.xml_var.set(str(xml))                   # a VPT beside the XML: found by itself
        assert win._vpt_path == path and not app.opts.trackmap_vpt_by_hand
        assert "found beside the XML" in win.vpt_info.cget("text")
        win._close()
    finally:
        root.destroy()


def test_the_vpt_beside_an_xml_is_found():
    """Its own name first, else the only VPT in the folder, else the newest; none when there is none."""
    import tempfile
    from rstools.trackmap.otherops import vpt_beside
    with tempfile.TemporaryDirectory() as d:
        xml = os.path.join(d, "May 27.xml")
        assert vpt_beside(xml) == ""
        open(os.path.join(d, "vpt 1.vpt"), "w").close()
        assert vpt_beside(xml) == os.path.join(d, "vpt 1.vpt")
        open(os.path.join(d, "older.vpt"), "w").close()
        os.utime(os.path.join(d, "older.vpt"), (1_000_000, 1_000_000))
        assert vpt_beside(xml) == os.path.join(d, "vpt 1.vpt")
        open(os.path.join(d, "May 27.vpt"), "w").close()
        assert vpt_beside(xml) == os.path.join(d, "May 27.vpt")


def test_a_vpt_that_cannot_be_read_is_said_so(home):
    from rstools.trackmap.otherops import with_vpt_lines
    assert with_vpt_lines([], "", 0) == (None, "")
    got, why = with_vpt_lines([], str(home / "missing.vpt"), 0)
    assert got is None and "could not be found" in why
