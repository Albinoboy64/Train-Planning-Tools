"""A train's planned route from an Attune XML: its timing points, junctions, lines and units, where it is at any
time by the plan, following it on the track map view, and the Live View's route pane and right-click menu
(synthetic XML only - real plans are never committed)."""
import os
import sys

import pytest
from waiting import wait_until

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_berthing as tb  # noqa: E402
from rstools.trackmap import route as R  # noqa: E402

LOCS = ('<location tiploc="PRSTPRK" longDesc="Preston Park"/><location tiploc="WNDMLBJ" longDesc="Windmill '
        'Bridge Jn"/><location tiploc="VIC" longDesc="London Victoria"/>')


def _train(tid, key, days, legs):
    """legs: (origin, dep, dest, arr, depPlat, arrPlat, passes at dest)"""
    body = ""
    for o, d, t, a, dp, ap, passes in legs:
        stop = ' arrStopType="P"' if passes else ""
        body += (f'<leg origin="{o}" dep="{d}" dest="{t}" arr="{a}" depPlat="{dp}" arrPlat="{ap}" depLine="FL" '
                 f'arrPath="SL"{stop}/>')
    return f'<train id="{tid}" trainKey="{key}" daysRun="{days}" planType="L">{body}</train>'


def _plan(tmp_path):
    trains = [_train("1A23XX", "9", tb.WEEKDAYS, [("BRGHTN", "06:00:00", "PRSTPRK", "06:04:00", "1", "", False),
                                                  ("PRSTPRK", "06:05:00", "WNDMLBJ", "06:40:00", "", "", True),
                                                  ("WNDMLBJ", "06:40:00", "VIC", "06:55:00", "", "7", False)]),
              _train("1A23XX", "10", "NNNNNNNYN", [("BRGHTN", "09:00:00", "VIC", "10:00:00", "2", "8", False)]),
              _train("2N99XX", "11", tb.WEEKDAYS, [("VIC", "23:30:00", "BRGHTN", "00:40:00", "3", "4", False)])]
    diagrams = [tb.diagram("19", "377/4", [("BRGHTN", "06:00:00", "VIC", "06:55:00", "1A23XX", "9", ["19", "20"])],
                           "x", days=tb.WEEKDAYS)]
    path = tmp_path / "route.xml"
    path.write_text(tb.xml(trains, diagrams).replace("</locationList>", LOCS + "</locationList>"))
    return str(path)


def test_a_train_is_read_with_every_timing_point_its_junctions_lines_and_units(tmp_path):
    xml = _plan(tmp_path)
    r = R.routes_for(xml, "1A23", 0)
    assert len(r) == 1                                   # the Saturday version left out on a Monday
    r = r[0]
    assert r.label() == "1A23 06:00 Brighton - London Victoria (Mon-Fri)"
    assert r.units == ["BI19", "BI20"] and r.fleets == ["377/4"]
    assert [p.name for p in r.points] == ["Brighton", "Preston Park", "Windmill Bridge Jn", "London Victoria"]
    jn = r.points[2]
    assert jn.junction and not jn.stops and [p.name for p in r.junctions()] == ["Windmill Bridge Jn"]
    assert r.points[0].plat == "1" and r.points[-1].plat == "7"
    assert r.points[0].line == "FL" and r.points[1].path == "SL"


def test_where_the_train_is_by_the_plan_at_any_time(tmp_path):
    r = R.routes_for(_plan(tmp_path), "1A23", 0)[0]
    six = 6 * 3600
    assert r.where(six - 60).state == "before" and "leaves Brighton at 06:00" in r.describe(six - 60)
    w = r.where(six + 120)
    assert (w.state, w.index, w.next, round(w.frac, 2)) == ("moving", 0, 1, 0.5)
    assert r.where(six + 270).state == "at" and r.describe(six + 270).startswith("At Preston Park")
    text = r.describe(six + 20 * 60)                     # past the junction's timing point it heads for
    assert "Windmill Bridge Jn (pass 06:40)" in text and "next stop London Victoria at 06:55" in text
    assert r.stop_at(six + 20 * 60) == (3, "next")       # the map shows where it is heading
    assert r.where(7 * 3600).state == "after" and r.describe(7 * 3600).startswith("Finished")
    assert R.follow_target(_plan(tmp_path), r, six - 60)[0] == "Brighton"


def test_the_version_meant_and_the_one_running_now(tmp_path):
    xml = _plan(tmp_path)
    both = R.routes_for(xml, "1A23", None, near=9 * 3600)
    assert [x.key for x in both] == ["10", "9"]          # the one starting nearest the time first
    night = R.routes_for(xml, "2N99", 1)
    got, day, t = R.running_now(night, 1, 600)           # Tuesday 00:10: Monday's train, past 24:00
    assert got is not None and got.key == "11" and t == 600 + R.DAY and day == 0
    assert "Between London Victoria" in got.describe(t)
    assert [r.headcode for r in R.trains_on(xml, 0)] == ["1A23", "2N99"]


def test_live_view_items_name_their_train():
    assert R.item_hint("1A23 SX", "pair|1A23|SX|06:12") == ("1A23", {0, 1, 2, 3, 4}, 6 * 3600 + 720)
    assert R.item_hint("Brighton P1", "Sheet|berth") == ("", None, None)
    assert R.headcode_in("5H73BV") == "5H73" and R.headcode_in("BI19") == ""
    assert R.is_junction("Windmill Bridge Jn") and R.is_junction("Clapham Junction") and not R.is_junction("Jnr")


def test_a_file_that_is_not_a_plan_is_refused_plainly(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]><x>&e;</x>')
    with pytest.raises(R.RouteError):
        R.read_plan(str(bad))
    with pytest.raises(R.RouteError):
        R.plan_of(str(tmp_path / "missing.xml"))


def _wait(root, done, timeout=10.0):
    return wait_until(root, done, timeout)


def test_a_train_is_followed_on_the_track_map_from_place_to_place(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    import test_trackmap as tt
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    tt.make_map(str(tmp_path / "map.pdf"))
    import_map(str(tmp_path / "map.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        warned = []
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: warned.append(a))
        monkeypatch.setattr(w.messagebox, "showinfo", lambda *a, **k: warned.append(a))
        win = TrackMapWindow(root)
        xml = str(tmp_path / "plan.xml")
        win.show_train(xml, "1U04", 0, None, follow=True)          # from the Live View: follow 1U04 (05:22 out)
        assert _wait(root, lambda: win.view is not None and win._follow is not None), (win.status.cget("text"),
                                                                                       warned)
        assert win.place_var.get() == "Brighton" and win.t == 5 * 3600 + 21 * 60
        assert win._picked is not None
        assert any(s.leaves_as == "1U04BS" for s in win._scene.trains[win._picked].stands)
        assert "Following 1U04" in win.follow_lbl.cget("text")
        assert any(lab.startswith("1U04 05:22") for lab in win.follow_box.cget("values")) or _wait(
            root, lambda: any(lab.startswith("1U04 05:22") for lab in win.follow_box.cget("values")))
        win._set(5 * 3600 + 40 * 60)                                # on its way: the map moves on to Victoria
        assert win._follow_place == "VIC" and win.place_var.get() == "VIC"
        assert "Between Brighton" in win.follow_lbl.cget("text")
        win._manual_show()                                          # a place picked by hand: following stops
        assert win._follow is None
        import time as _time
        clock = [1000.0]
        monkeypatch.setattr(_time, "monotonic", lambda: clock[0])
        win._set(8 * 3600)
        day = win.day_var.get()
        assert w.SPEED_CHOICES[0] == w.REAL_TIME and not hasattr(win, "live_var")     # a speed, not a tick-box
        win.speed_var.set(w.REAL_TIME)                              # real time: played a second each second
        win._toggle_play()
        assert win.playing and win._live_job is not None and win._tick_job is None
        assert win.play_btn.cget("text") == "Pause"
        assert win.day_var.get() == day and win.t == 8 * 3600       # from the time shown, not the computer's clock
        clock[0] += 3.4
        win._live_tick()
        assert win.t == 8 * 3600 + 3 and win.playing
        assert abs(win._t_part - 0.4) < 1e-9                        # trains on their way drawn at the part second
        import rstools.trackmap.running as running_mod
        asked = []
        real_locate = running_mod.locate
        monkeypatch.setattr(running_mod, "locate", lambda r, t, *a, **k: asked.append(t) or real_locate(r, t, *a, **k))
        win._locate(win._all_routes[0] if win._all_routes else None)
        assert not win._all_routes or abs(asked[-1] - (8 * 3600 + 3.4)) < 1e-9
        win.slider.set(9 * 3600)                                    # the slider still chooses the time of day
        assert win.t == 9 * 3600 and win._live_job is not None and win._t_part == 0.0
        clock[0] += 0.7                                             # (the part second carried over)
        win._live_tick()
        assert win.t == 9 * 3600 + 1 and abs(win._t_part - 0.1) < 1e-9
        win._step(1)                                                # stepping too: real time carries on
        assert win.playing and win._live_job is not None
        here = win.t
        win.speed_var.set("15 min / s")                             # another speed while playing: played fast
        win._speed_changed()
        assert win.playing and win._live_job is None and win.t == here + 90
        win._toggle_play()                                          # Pause stops it
        assert not win.playing and win._live_job is None and win._tick_job is None
        win.speed_var.set(w.REAL_TIME)
        win._toggle_play()
        win._toggle_play()                                          # Pause in real time stops that too
        assert not win.playing and win._live_job is None
        win.play_real_time()                                        # the route pane's Real time carried over
        assert win.playing and win.speed_var.get() == w.REAL_TIME and win._live_job is not None
        shown, win.view = win.view, None                            # no place shown yet (still being read):
        here = win.t
        clock[0] += 2.5
        win._live_tick()
        assert win.t == here + 2 and win.slider.get() == here + 2   # the time still moves on
        win.view = shown
        win._toggle_play()
        win._close()
    finally:
        root.destroy()


def test_live_view_right_click_and_route_pane(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        import cwn_compare.gui as g
        app = g.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        from rstools.live.model import CHANGED, LiveItem, LiveResult, LiveRow
        live = app.live_tab
        live.mode_box.show("cwn")                       # a task without an XML: the one chosen for routes is read
        live._task_picked()
        app.opts.live_route_xml = _plan(tmp_path)
        res = LiveResult("t", ["Field", "a", "b"],
                         [LiveItem("pair|1A23|SX|06:00", "g", "1A23 SX", CHANGED, "Time changed",
                                   [LiveRow(["Time", "0600", "0602"], CHANGED)], ["Dep 0600 -> 0602"]),
                          LiveItem("pair|berth", "g", "Brighton P1", CHANGED, "Berth changed")])
        live._loaded("cwn", res, False, {}, None)
        shown = []
        monkeypatch.setattr(tk.Menu, "tk_popup",
                            lambda self, *_a: shown.append([(self.entrycget(i, "label"), self.entrycget(i, "state"))
                                                            for i in range(self.index("end") + 1)
                                                            if self.type(i) == "command"]))
        live.listv.selection_set("pair|1A23|SX|06:00")
        live._list_menu(None)
        items = dict(shown[-1])
        assert items["Show 1A23's planned route"] == "normal" and items["Follow 1A23 on the track map"] == "normal"
        assert items["Compare 1A23's two versions on the track map"] == "normal"
        assert "Choose the two XMLs to compare..." in items          # a CWN task has no XMLs of its own
        asked = []
        import rstools.trackmap.window as w
        monkeypatch.setattr(w, "open_view", lambda _app: SimpleNamespace(compare_train=lambda *a: asked.append(a)))
        app.opts.live_compare_xa = app.opts.live_compare_xb = app.opts.live_route_xml
        live._compare_on_map(live.items["pair|1A23|SX|06:00"])
        assert asked and asked[0][2] == "1A23" and asked[0][3] == 0 and asked[0][6][0] == "Time changed"
        live._show_route()                                    # the route pane opens with the train's journey
        pane = live.route_pane
        assert live.route_var.get() and pane.winfo_manager() == "pack"
        assert _wait(app, lambda: pane.route is not None), pane.status.cget("text")
        assert len(pane.table.get_children()) == 4 and "Windmill Bridge Jn" in pane.status.cget("text")
        pane._at(6 * 3600 + 120)                              # between Brighton and Preston Park
        assert "now" in pane.table.item("0", "tags") and pane.strip.find_all()
        import time as _time
        clock = [500.0]
        monkeypatch.setattr(_time, "monotonic", lambda: clock[0])
        pane.live_var.set(True)                               # real time: runs on a second each second
        pane._live_toggled()
        clock[0] += 2.2
        pane._live_tick()
        assert pane.t == 6 * 3600 + 122
        pane.slider.set(6 * 3600 + 300)                       # the slider still picks the time, and it runs on
        assert pane.live_var.get() and pane.t == 6 * 3600 + 300
        pane.live_var.set(False)
        pane._live_toggled()
        live._copy("=cmd|x")
        assert app.clipboard_get() == "=cmd|x"
        live.listv.selection_set("pair|berth")
        live._list_menu(None)
        assert dict(shown[-1])["Show this row's planned route"] == "disabled"
        assert _wait(app, lambda: "not a train" in pane.status.cget("text"))
        live.route_var.set(False)
        live._route_toggled()
        assert not pane.winfo_manager()
    finally:
        app._on_close(ask=False)


def test_every_timing_point_is_kept_when_the_xml_leaves_things_out():
    legs = [{"origin": "BRGHTN", "dep": "23:50:00", "dest": "PRSTPRK", "arr": "23:54:00", "depPlat": "1"},
            {"origin": "PRSTPRK", "dep": "23:55:00", "dest": "WNDMLBJ", "arr": "", "arrStopType": "P"},
            {"origin": "WNDMLBJ", "dep": "", "dest": "CLPHMJC", "arr": "00:30:00"},
            {"origin": "BATRSPK", "dep": "00:40:00", "dest": "VIC", "arr": "00:45:00", "arrPlat": "=7"}]
    names = {"BRGHTN": "Brighton", "CLPHMJC": "Clapham Junction"}
    pts, notes = R.points_of(legs, lambda loc: names.get(loc, loc))
    assert [p.loc for p in pts] == ["BRGHTN", "PRSTPRK", "WNDMLBJ", "CLPHMJC", "BATRSPK", "VIC"]
    jn = pts[2]                                          # no time either side of it: between 23:55 and 00:30
    assert jn.estimated and not jn.stops and pts[1].dep < jn.time < pts[3].arr
    assert pts[3].arr == 86400 + 1800 and pts[-1].arr == 86400 + 2700        # past midnight, never backwards
    assert pts[4].gap and not pts[3].gap and pts[3].junction                 # Clapham to Battersea: no leg
    assert pts[-1].plat == "=7"                          # kept as read (made text where a file is written)
    assert any("estimated" in n for n in notes) and any("Clapham Junction - BATRSPK" in n for n in notes)
    times = [p.time for p in pts]
    assert times == sorted(times)


def test_two_versions_of_a_train_are_compared_in_words(tmp_path):
    xml = _plan(tmp_path)
    a = R.routes_for(xml, "1A23", 0)[0]
    pts = [R.Point(p.loc, p.name, p.arr, p.dep, p.plat, p.stops, p.passenger, p.line, p.path, p.junction)
           for p in a.points]
    pts[0].dep = 6 * 3600 + 180                          # leaves 3 minutes later from another platform
    pts[0].plat = "2"
    pts[1].stops = False                                 # runs through Preston Park now
    pts.insert(3, R.Point("CLPHMJC", "Clapham Junction", 6 * 3600 + 2880, 6 * 3600 + 2940))
    b = R.Route(a.train, "99", a.plan, {0, 1, 2, 3, 4, 5}, pts, ["BI21"], ["377/4"])
    words = R.compare_routes(a, b)
    assert "Days: Mon-Fri -> Mon-Sat" in words
    assert any(w.startswith("Leaves 06:03 (was 06:00, 3 min later)") for w in words)
    assert any(w.startswith("Brighton:") and "platform 1 -> 2" in w for w in words)
    assert any(w.startswith("Preston Park:") and "now passes" in w for w in words)
    assert any(w.startswith("Now calls at Clapham Junction") for w in words)
    assert any(w.startswith("Units: BI21") for w in words)
    assert R.compare_routes(a, a) == ["The planned route and times are the same in both plans."]
    assert R.compare_routes(None, a)[0].startswith("New in the updated plan")
    cmp = R.Comparison(a, b, xml, xml, changes=words)
    assert cmp.lead(6 * 3600)[0] is b and cmp.start == a.start and cmp.end == b.end
    assert [n for n, _w in cmp.describe(6 * 3600 + 120)] == ["Original", "Updated"]


def test_a_unit_types_brand_comes_from_the_fleet_data(monkeypatch):
    """IMP-31: the fleet data's GTR Brand column decides a unit type's brand on the track map (a new type needs no
    release), before the built-in table; a user's older fleet list gains the column, filled with the built-in
    brands, and keeps its own values and columns."""
    import csv
    from rstools.statspack import fleet
    from rstools.trackmap import operators as O
    path = fleet.user_fleet_path()
    old_cols = [c for c in fleet.COLUMNS if c != "GTR Brand"] + ["My notes"]
    with open(fleet.DEFAULT_CSV, encoding="utf-8-sig", newline="") as fh:
        built_in = list(csv.DictReader(fh))
    rows = [{c: r.get(c, "") for c in old_cols} for r in built_in]
    rows.append({"Class Name": "999/1", "Operator": "TLGN", "My notes": "new trains"})
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, old_cols)
        w.writeheader()
        w.writerows(rows)
    fleet._CHECKED.clear()
    fleet.ensure_user_copy()                                    # the upgrade on first use
    with open(path, encoding="utf-8-sig", newline="") as fh:
        got = {r["Class Name"]: r for r in csv.DictReader(fh)}
    assert got["387/2"]["GTR Brand"] == "Gatwick Express" and got["999/1"]["My notes"] == "new trains"
    O._LISTED.update(at=None)
    assert O.operator_of("999/1") == O.GREAT_NORTHERN           # no brand yet: its TLGN code (not a class 9 train)
    got["999/1"]["GTR Brand"] = "thameslink"                    # typed in Settings > Fleet data (any case)
    got["377/4"]["GTR Brand"] = "Great Northern"                # and one changed
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, list(next(iter(got.values()))))
        w.writeheader()
        w.writerows(got.values())
    O._LISTED.update(at=None)
    assert O.operator_of("999/1") == O.THAMESLINK and O.operator_of("377/4") == O.GREAT_NORTHERN
    assert O.operator_of("377/3") == O.SOUTHERN and O.operator_of("455/8") == O.SOUTHERN   # built-in still used
    O._LISTED.update(at=None, table=None, brands={})


def test_gtr_operators_and_their_colours():
    from rstools.trackmap import operators as O
    assert O.operator_of("377/4", "BI19", "1A23") == O.SOUTHERN
    assert O.operator_of("387/2", "SL1", "9X10") == O.GATWICK
    assert O.operator_of("700/1", "", "9J01") == O.THAMESLINK
    assert O.operator_of("717", "HE3", "2W01") == O.GREAT_NORTHERN
    assert O.operator_of("", "TB4", "") == O.THAMESLINK and O.operator_of("3 377Q") == O.SOUTHERN
    assert O.operator_of("", "XX1", "1A23") is None
    assert O.route_operator(["387/1"], ["HE5"], "1P01") == O.GREAT_NORTHERN
    assert O.shades(None, ("#000000", "#111111")) == ("#000000", "#111111")
    base, light = O.shades(O.SOUTHERN, ("", ""))
    assert base == O.COLOURS[O.SOUTHERN] and light != base and len({*O.COLOURS.values()}) == 4


def test_a_train_is_compared_on_the_track_map_with_the_original_as_a_ghost(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    import test_trackmap as tt
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    old = tb.xml(trains, diagrams)
    (tmp_path / "old.xml").write_text(old)              # updated: 1U04 from platform 4, 18 minutes later
    (tmp_path / "new.xml").write_text(old.replace('arrPlat="7"', 'arrPlat="4"').replace('depPlat="7"', 'depPlat="4"')
                                      .replace("05:22:00", "05:40:00"))
    tt.make_map(str(tmp_path / "map.pdf"))
    import_map(str(tmp_path / "map.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        warned = []
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: warned.append(a))
        monkeypatch.setattr(w.messagebox, "showinfo", lambda *a, **k: warned.append(a))
        win = TrackMapWindow(root)
        monkeypatch.setattr(w, "time", SimpleNamespace(monotonic=lambda: 0.0))  # (played by the time passed: none
        win.compare_train(str(tmp_path / "old.xml"), str(tmp_path / "new.xml"), "1U04", 0, None,   # passes here,
                          notes=["Time changed"])                                  # so still at Brighton when looked
        #                                                                            at, however busy the PC)
        assert _wait(root, lambda: win.view is not None and win._compare is not None and win._ghost is not None
                     and win.playing), (win.status.cget("text"), warned)
        win._toggle_play()                                   # (played from just before it starts: paused here)
        cmp = win._compare
        assert any(c.startswith("Leaves 05:40 (was 05:22, 18 min later)") for c in cmp.changes)
        assert win.place_var.get() == "Brighton" and win.stop_btn.cget("text") == "Stop comparing"
        win._set(5 * 3600 + 15 * 60)                         # both waiting: updated on P4, the original on P7
        ghosts = win._ghost_trains()
        assert ghosts and [g[3][0] for g in ghosts if g[3]] == ["Original"] and win.canvas.find_withtag("ghost")
        labels = [win.canvas.itemcget(i, "text") for i in win.canvas.find_withtag("unit")
                  if win.canvas.type(i) == "text"]
        assert "Updated" in labels and "Original" in labels
        text = win.info.get("1.0", "end")
        assert "Comparing 1U04" in text and "What changed" in text and "Time changed" in text
        win._set(5 * 3600 + 30 * 60)                         # the original has gone; the updated one waits
        assert win._ghost_trains() == [] and "Finished" not in win.info.get("1.0", "end")
        win._manual_show()                                   # a place picked by hand ends the comparison
        assert win._compare is None and win.stop_btn.cget("text") == "Stop following"
        win._close()
    finally:
        root.destroy()


def test_following_a_train_just_after_midnight_shows_the_night_before(tmp_path):
    """A 23:30 train followed at Tuesday 00:30 is Monday's, shown on Monday at 24:30 - not Tuesday's train that
    night (LOW-119)."""
    xml = _plan(tmp_path)
    night = R.routes_for(xml, "2N99", 1)
    got, day, t = R.running_now(night, 1, 1800)
    assert got is not None and (day, t) == (0, 1800 + R.DAY)
    assert R.follow_when(got, 1, 1800, t, day) == (0, 1800 + R.DAY)
    assert R.follow_when(got, 1, 8 * 3600) == (1, 23 * 3600 + 1740)       # no time given: just before it starts
    assert R.follow_when(got, 6, 8 * 3600)[0] == 0                         # not on Sunday: its first day


def test_route_pane_edge_cases(tmp_path, monkeypatch):
    """A train with no units or fleets (no operator) is drawn without a Tk error (MED-32); trains picked quickly one
    after another read the XML once (LOW-127); Real time goes on after 'Train route' is unticked and ticked again
    (LOW-126); the pane works popped out, from the keyboard, and stops cleanly (TEST-46)."""
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        import cwn_compare.gui as g
        app = g.App()
    except tk.TclError:
        pytest.skip("no display")
    errors = []
    app.report_callback_exception = lambda exc, val, tb: errors.append(val)
    try:
        from rstools.live.model import CHANGED, LiveItem, LiveResult, LiveRow
        live = app.live_tab
        live.mode_box.show("cwn")
        live._task_picked()
        app.opts.live_route_xml = _plan(tmp_path)
        res = LiveResult("t", ["Field", "a", "b"],
                         [LiveItem("pair|2N99|SX|23:30", "g", "2N99 SX", CHANGED, "Time changed",
                                   [LiveRow(["Time", "2330", "2332"], CHANGED)]),
                          LiveItem("pair|1A23|SX|06:00", "g", "1A23 SX", CHANGED, "Time changed",
                                   [LiveRow(["Time", "0600", "0602"], CHANGED)])])
        live._loaded("cwn", res, False, {}, None)
        live.listv.selection_set("pair|2N99|SX|23:30")
        live._show_route()
        pane = live.route_pane
        assert _wait(app, lambda: pane.route is not None), pane.status.cget("text")
        assert not errors and pane.route.units == [] and not pane.op_lbl.winfo_manager()
        reads = []
        real = R.routes_for
        monkeypatch.setattr(R, "routes_for", lambda *a, **k: reads.append(a[1]) or real(*a, **k))
        for code in ("1A01", "1A02", "1A03", "1A04"):                           # picked one after another
            pane.show_item(SimpleNamespace(label=f"{code} SX", key=f"pair|{code}|SX|06:00"))
        pane.show_item(live.items["pair|1A23|SX|06:00"])
        assert _wait(app, lambda: pane.route is not None and pane.route.headcode == "1A23")
        assert reads == ["1A23"] and not errors
        assert pane.op_lbl.winfo_manager() and pane.op_lbl.cget("text") == "Southern"
        live.listv.selection_set("pair|1A23|SX|06:00")
        pane.live_var.set(True)
        pane._live_toggled()
        assert pane._job is not None
        live.route_var.set(False)
        live._route_toggled()
        assert pane._job is None
        live.route_var.set(True)
        live._route_toggled()
        assert pane._job is not None                                           # Real time goes on
        pane._at(6 * 3600 - 300)
        pane._step(1)
        assert pane.t == 6 * 3600                                             # Right on the strip: next point
        assert pane.table.bind("<Return>") and pane.table.bind("<Shift-F10>")
        shown = []
        monkeypatch.setattr(tk.Menu, "tk_popup", lambda self, *_a: shown.append(self))
        pane.table.focus("1")
        pane._row_menu(None)
        pane._row_menu(None)
        assert len(shown) == 2 and shown[0] is shown[1]                        # one menu, filled each time
        win = live.window
        assert win.pop_out()
        app.update()
        pane.rescale()
        assert pane.winfo_toplevel() is not app and not errors
        win.bring_back()
        pane.stop()
        assert pane._job is None and pane._lookup_job is None and pane._poll_job is None
    finally:
        app._on_close(ask=False)


def test_clear_options_clears_trackmap_xml():
    """'Clear remembered inputs' also forgets the track map view's XML and place, which the route pane and the
    right-click 'track map' fall back to (LOW-135)."""
    from cwn_compare.options import Options
    from rstools.remembered import clear_options
    opts = Options()
    opts.trackmap_xml, opts.trackmap_place, opts.live_route_xml = "C:/plans/plan.xml", "Brighton", "C:/plans/b.xml"
    clear_options(opts)
    assert (opts.trackmap_xml, opts.trackmap_place, opts.live_route_xml) == ("", "", "")
