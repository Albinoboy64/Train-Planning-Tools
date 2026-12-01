"""Trains drawn on their way between stations on the track map, and two versions of a train compared on the map from
the Live View's own trains (train prints, VPTs, timetables) with no Attune XML (synthetic data only)."""
import os
import sys

import pytest
from waiting import wait_until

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


def make_strip(path):
    """A page as the strip diagram books draw a line: up and down lines joined by crossovers, BRIGHTON at its left
    and PRESTON PARK at its right."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setFillColor(Color(66 / 255, 48 / 255, 146 / 255))
    c.rect(60, 595 - 300, 720, 0.7, fill=1, stroke=0)             # the up and down lines
    c.rect(60, 595 - 320, 720, 0.7, fill=1, stroke=0)
    c.setStrokeColor(Color(199 / 255, 46 / 255, 31 / 255))
    c.setLineWidth(0.72)
    for x in (300, 500):                                          # crossovers between them
        c.line(x, 595 - 300, x + 25, 595 - 320)
    c.setFillColor(Color(0, 0, 0))
    c.setFont("Helvetica", 14)
    c.drawString(720, 560, "Strip 3")
    c.setFont("Helvetica", 12)
    c.drawString(80, 595 - 285, "BRIGHTON")
    c.drawString(640, 595 - 285, "PRESTON PARK")
    c.showPage()
    c.save()


def _wait(root, done, timeout=10.0):
    return wait_until(root, done, timeout)


def test_two_print_trains_are_compared_on_the_map_moving_along_the_line(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    make_strip(str(tmp_path / "strip.pdf"))
    import_map(str(tmp_path / "strip.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: None)
        win = TrackMapWindow(root)
        win.compare_versions(_print("0600", "0610"), _print("0603", "0614"), 0, notes=["Time changed"])
        assert win._play_when_shown                          # it plays once shown - not here, where a busy PC
        win._play_when_shown = False                         # (the tests in parallel) let it reach Preston Park
        assert _wait(root, lambda: win.view is not None), win.status.cget("text")       # no XML asked for
        assert win.place_var.get() == "Brighton" and win._compare is not None
        assert "no Attune XML" in win.status.cget("text")
        if win.playing:
            win._toggle_play()
        win._set(6 * 3600 + 5 * 60)
        runs = win._runs(False)
        assert {r[1] for r in runs} == {"run", "ghost"} and all(r[0].moving for r in runs)
        orig = next(r[0] for r in runs if r[1] == "ghost")
        upd = next(r[0] for r in runs if r[1] == "run")
        assert orig.front[0] > upd.front[0]                  # the original left 3 minutes earlier: further on
        assert win.canvas.find_withtag("running") and win.canvas.find_withtag("ghost")
        win._set(6 * 3600 + 12 * 60)                          # on its way to Preston Park: the map stays on the page
        assert win.place_var.get() == "Brighton" and win._follow_place == "Brighton"
        assert any(r[1] == "ghost" and not r[0].moving and r[0].frm == "Preston Park" for r in win._runs(False))
        win.show_vars["moving"].set(False)                    # trains between stations switched off
        win._shown_changed()
        assert all(not r[0].moving for r in win._runs(False))
        rows = "".join(t for t, _tag in win._compare_rows())
        assert "Leaves 06:03 (was 06:00" in rows and "no Attune XML" in rows
        win._close()
    finally:
        root.destroy()


def test_a_followed_train_moves_along_the_page_between_stations(tmp_path, monkeypatch):
    """Following a train of the XML: between stations it is drawn on its way along the line on the page shown,
    and the map moves on to the next place only once the train has left the page."""
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    import test_route as tr
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    make_strip(str(tmp_path / "strip.pdf"))
    import_map(str(tmp_path / "strip.pdf"))
    xml = tr._plan(tmp_path)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: None)
        win = TrackMapWindow(root)
        win.show_train(xml, "1A23", 0, 6 * 3600 - 60, follow=True)
        assert _wait(root, lambda: win.view is not None and win._follow is not None), win.status.cget("text")
        assert win.place_var.get() == "Brighton"
        win._set(6 * 3600 + 120)                              # half way to Preston Park, on the same page
        runs = win._runs(False)
        assert runs and runs[0][0].moving and runs[0][0].to == "Preston Park"
        assert win.place_var.get() == "Brighton"              # not jumped ahead to Preston Park
        assert win.canvas.find_withtag("running")
        win.show_vars["moving"].set(False)                    # switched off: as before, the next place it stops at
        win._shown_changed()
        win._set(6 * 3600 + 150)
        assert win._runs(False) == [] and win._follow_place == "Preston Park"
        win._close()
    finally:
        root.destroy()


def test_the_live_view_compares_two_print_trains_without_asking_for_xmls(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        import cwn_compare.gui as g
        app = g.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        from rstools.live.model import CHANGED, LiveItem
        live = app.live_tab
        live.mode_box.show("prints")
        live._task_picked()
        a, b = _print("0600", "0610"), _print("0603", "0614")
        it = LiveItem("pair|1A23BS|SX|0600", "prints.docx", "1A23BS SX", CHANGED, "Time changed", [], [], 0,
                      (a, b), ("Original", "Updated"))
        asked, shown = [], []
        import tkinter.filedialog as fd
        monkeypatch.setattr(fd, "askopenfilename", lambda **k: asked.append(k) or "")
        import rstools.trackmap.window as w
        monkeypatch.setattr(w, "open_view", lambda app_: type("V", (), {
            "compare_versions": lambda self, *args: shown.append(args)})())
        live._compare_on_map(it)
        assert not asked and shown and shown[0][0] is a and shown[0][1] is b and shown[0][3] == ("Original", "Updated")
    finally:
        app._on_close(ask=False)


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
    rstools.trackmap.follow, without Tk: the trains shown, their timing points, the trains drawn on their way and
    the words beside the map."""
    import subprocess
    probe = ("import sys; import rstools.trackmap.follow; "
             "sys.exit(1 if [m for m in sys.modules if m.split('.')[0] in ('tkinter', '_tkinter')] else 0)")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert subprocess.run([sys.executable, "-c", probe], cwd=root).returncode == 0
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
    assert [(style, lines) for _run, style, lines, _c in drawn] == [
        ("ghost", ["Original", "1A23 to Preston Park"]), ("run", ["Updated", "1A23 to Preston Park"])]
    rows = F.compare_rows(cmp, t, True, False)
    assert rows[0] == ("Comparing 1A23\n", "head") and ("What changed\n", "head") in rows
    assert ("In the Live View\n", "head") in rows and any("Time changed" in text for text, _tag in rows)
    assert F.follow_text(cmp.b, cmp, t).startswith("Comparing 1A23: Updated drawn as usual")
    follow = from_print(_print("0600", "0610"))
    assert F.follow_text(follow, None, t).startswith(f"Following {follow.label()}: ")
    assert F.lead(None, follow, "x.xml", t) == (follow, "x.xml")
    alone = F.runs(None, follow, False, False, True, False, lambda r, linger: locate(r, t, places, linger=linger),
                   lambda _train: False, "#unit", "#picked")
    assert [(style, lines, colour) for _run, style, lines, colour in alone] == [
        ("run", ["1A23", "to Preston Park"], "#picked")]
    assert F.runs(None, follow, False, False, True, False, lambda r, linger: locate(r, t, places, linger=linger),
                  lambda _train: True, "#unit", "#picked") == []          # drawn by its units at the place
