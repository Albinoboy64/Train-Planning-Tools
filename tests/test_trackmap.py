"""Track map view: a track diagram PDF read into its layout, the units standing at a place through the day, and where
they are drawn (synthetic map and XML only - real track diagrams are never committed)."""
from pathlib import Path
import os
import sys

import pytest
from waiting import wait_until

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

pytest.importorskip("pypdfium2")
pytest.importorskip("reportlab")

PLATS = {"1": 300, "2": 250, "4": 200, "7": 150}       # platform -> track height (from the top of the page)


def make_map(path, pages=1):
    """One page drawn as route track diagrams are: platform roads as thin blue bands ending at buffer stops on the
    right, joined on the left by a crossover; 'Plat n' labels just above each; the page name and station name.
    pages: how many such pages (a book; page n is named 'Test 24+n')."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    for n in range(1, pages + 1):
        blue, red = Color(66 / 255, 48 / 255, 146 / 255), Color(199 / 255, 46 / 255, 31 / 255)
        for plat, top in PLATS.items():
            y = 595 - top
            c.setFillColor(blue)
            c.rect(480, y, 290, 0.7, fill=1, stroke=0)               # the road, 480 -> 770
            c.setStrokeColor(red)
            c.setLineWidth(0.72)
            c.line(440, y - 20, 480.3, y)                            # a crossover joins its left end
            c.setFillColor(Color(0, 0, 0))
            c.setFont("Helvetica", 5)
            c.drawString(735, y + 4, f"Plat {plat}")
        c.setFont("Helvetica", 14)
        c.drawString(720, 560, f"Test {24 + n}")
        c.setFont("Helvetica", 12)
        c.drawString(650, 520, "BRIGHTON")
        c.showPage()
    c.save()


@pytest.fixture
def world(tmp_path, monkeypatch):
    import test_berthing as tb
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    make_map(str(tmp_path / "map.pdf"))
    return tmp_path


def test_a_track_map_is_read_into_its_layout_and_kept_small(world):
    from rstools.trackmap.pdfmap import import_map, load_map, page_rank, stored_maps
    name = import_map(str(world / "map.pdf"))
    assert name in stored_maps()
    pages = load_map(name)
    page = min(pages, key=lambda p: page_rank(p, "Brighton"))
    assert page.title == "Test 25" and "BRIGHTON" in page.headings
    roads = [t for t in page.tracks if t.kind == "running"]
    assert len(roads) == 4 and all(abs(t.pts[0][1] - t.pts[-1][1]) < 1.5 for t in roads)      # level lines
    assert {lb.text for lb in page.labels} >= {"Plat 1", "Plat 2", "Plat 4", "Plat 7"}
    from rstools.trackmap.pdfmap import store_dir
    kept = os.listdir(store_dir())
    assert kept and not any(f.lower().endswith(".pdf") for f in kept)                          # the PDF is not copied
    assert sorted(os.listdir(world)) == ["appdata", "map.pdf", "plan.xml"]          # nothing written beside the PDF


def test_units_are_drawn_on_their_platform_from_the_buffer_stop(world):
    from rstools.trackmap.engine import build
    from rstools.trackmap.pdfmap import import_map, load_map
    name = import_map(str(world / "map.pdf"))
    page = load_map(name)[0]
    view = build(name, page.index, str(world / "plan.xml"), "Brighton", 0)
    night = view.at(3 * 3600)                   # BI1 came in at 02:02 and forms BI10 (one unit, drawn once);
    by = {u.stand.unit: u for u in night.units}  # BI40 on P7 from the night before
    p1 = [u for u in night.units if abs(u.a[1] - PLATS["1"]) < 2]
    assert [u.stand.unit for u in p1] == ["BI10"] and p1[0].stand.was == "BI1" and p1[0].stand.arrived_as == "5H73BV"
    assert p1[0].a[0] > 760                                     # at the buffer stop end
    assert abs(by["BI40"].a[1] - PLATS["7"]) < 2
    morning = view.at(5 * 3600 + 15 * 60)                       # BI5 has come in behind BI40 on P7
    p7 = sorted((u for u in morning.units if abs(u.a[1] - PLATS["7"]) < 2), key=lambda u: -u.a[0])
    assert [u.stand.unit for u in p7] == ["BI40", "BI5"]
    assert p7[0].b[0] > p7[1].a[0] - 1                           # one behind the other, not on top
    assert p7[1].stand.arrived_as == "5U01BS" and p7[1].stand.leaves_as == "1U04BS"
    assert all(u.stand.unit not in ("BI40", "BI5") for u in view.at(7 * 3600).units)        # gone as 1U04
    assert 5 * 3600 + 10 * 60 in view.events()                   # stepping stops when a train arrives


def test_a_place_not_on_the_page_is_listed_not_guessed(world):
    from rstools.trackmap.occupancy import place_locations
    from rstools.trackmap.scene import label_for
    from rstools.trackmap.pdfmap import Label
    assert place_locations({"BRGHTN": "Brighton", "BRGHWS": "Brighton Wall Siding", "BRGH280": "Brighton Signal T1280",
                            "HOVE": "Hove"}, "Brighton") == ["BRGHTN", "BRGHWS"]
    labels = [Label("WALL SIDING", 0, 0), Label("DEPARTURE ROAD", 0, 0), Label("Plat 7", 0, 0)]
    assert label_for(("BRGHWS", "S2"), "Brighton Wall Siding", "Brighton", labels).text == "WALL SIDING"
    assert label_for(("BRGHRC", ""), "Brighton Reception Road", "Brighton", labels) is None    # not just 'road'
    assert label_for(("BRGHTN", "7F"), "Brighton", "Brighton", labels, (5, 5)).text == "Plat 7"   # front of P7
    # a page that does not name the place: its 'Plat 7' is another station's
    assert label_for(("BRGHTN", "7"), "Brighton", "Brighton", labels) is None


def test_the_window_opens_with_the_kept_maps(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    import_map(str(world / "map.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = TrackMapWindow(root)
        assert win.lib.cget("text").startswith("1 track map")
        win._close()
    finally:
        root.destroy()


def test_the_empty_maps_hint_stays_in_the_middle_as_the_map_is_sized(world):
    """The hint drawn before the map had its size stayed where a 300 x 200 map would have it (seen in a picture of
    the window taken as it opened), and a resize never moved it."""
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.window import TrackMapWindow
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = TrackMapWindow(root)
        win.geometry("1200x800")
        win.update()
        c = win.canvas

        def centre():
            items = c.find_all()
            assert len(items) == 1 and c.type(items[0]) == "text"
            x0, y0, x1, y1 = c.bbox(items[0])
            return (x0 + x1) / 2, (y0 + y1) / 2

        win._draw_empty("Drop the route's track diagram PDFs here")
        c.coords(c.find_all()[0], 150, 100)                         # where it went when drawn before the map's size
        win._fit(keep=True)                                         # what the map's <Configure> runs
        x, y = centre()
        assert abs(x - c.winfo_width() / 2) < 3 and abs(y - c.winfo_height() / 2) < 3
        win.geometry("900x700")
        win.update()
        root.after(120, root.quit)                                  # (the resize's redraw waits 50 ms)
        root.mainloop()
        x, y = centre()
        assert abs(x - c.winfo_width() / 2) < 3 and abs(y - c.winfo_height() / 2) < 3
        win._close()
    finally:
        root.destroy()


def make_strip_map(path):
    """A page as the strip-diagram books (East Midlands, LNE) store it: turned (/Rotate 90), the tracks thick strokes
    coloured by track circuit, a black crossover, 'Platform n' labels and the station's 'STANOX : TIPLOC' code."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(595, 842))
    c.setPageRotation(90)
    c.setStrokeColor(Color(1, 0.85, 0))
    c.setLineWidth(2.5)
    for x in (300, 330, 370, 400):
        c.line(x, 100, x, 500)                                  # shown level, 100 -> 500 across the page
    c.setStrokeColor(Color(0, 0, 0))
    c.line(300, 150, 330, 180)                                  # a crossover between two of them
    for x, size, text in ((290, 6, "Platform 1"), (340, 6, "Platform 2"), (450, 5, "54321 : TESTPL"),
                          (500, 12, "Test Town")):
        c.saveState()
        c.translate(x, 300)
        c.rotate(90)
        c.setFont("Helvetica", size)
        c.drawString(0, 0, text)
        c.restoreState()
    c.showPage()
    c.save()


def test_a_turned_strip_diagram_page_is_read_level_and_found_by_its_tiploc(tmp_path):
    from rstools.trackmap.pdfmap import Label, MapPage, page_from_dict, page_rank, read_page_layout
    from rstools.trackmap.scene import anchor_of, label_for
    make_strip_map(str(tmp_path / "strip.pdf"))
    page = page_from_dict(read_page_layout(str(tmp_path / "strip.pdf"), 0))
    roads = [t for t in page.tracks if t.kind == "running"]
    assert len(roads) == 4 and all(abs(t.pts[0][1] - t.pts[-1][1]) < 1 and t.length > 350 for t in roads)
    assert any(t.kind == "points" for t in page.tracks)          # the black crossover
    assert "TESTPL" in page.codes
    other = MapPage(1, 842, 595, "", page.tracks, [Label("Elsewhere", 0, 0)])
    assert [page_rank(p, "Anywhere", ["TESTPL"]) for p in (other, page)] == [9, 0]    # by its code, whatever its name
    anchor = anchor_of(page, "Anywhere", ["TESTPL"])
    assert anchor == page.codes["TESTPL"]
    lb = label_for(("TESTPL", "2"), "Anywhere", "Anywhere", page.labels, anchor)
    assert lb is not None and lb.text == "Platform 2"


def test_platform_labels_of_the_right_station_on_a_page_of_several():
    from rstools.trackmap.pdfmap import Label, MapPage
    from rstools.trackmap.scene import anchor_of, label_for
    labels = [Label("NORBURY", 160, 210, 6), Label("P1", 161, 257), Label("P2", 155, 296),
              Label("THORNTON HEATH", 436, 217, 6), Label("P1", 409, 258), Label("P2", 404, 296)]
    page = MapPage(0, 842, 595, "", [], labels)
    anchor = anchor_of(page, "Thornton Heath")
    hit = label_for(("THTH", "1"), "Thornton Heath", "Thornton Heath", labels, anchor)
    assert (hit.x, hit.y) == (409, 258)
    assert label_for(("THTH", "1"), "Thornton Heath", "Thornton Heath", labels) is None   # no anchor: not a guess
    assert label_for(("VIC", "8"), "London Victoria (C)", "London Victoria (C)", [Label("Plat 8", 0, 0)],
                     (10, 10)).text == "Plat 8"


def test_place_names_as_maps_write_them_and_the_locations_of_a_place():
    from rstools.trackmap.occupancy import place_locations
    from rstools.trackmap.pdfmap import place_variants
    assert place_variants("London Victoria (C)") == ["london victoria ctl", "london victoria central",
                                                     "london victoria", "victoria"]     # the Central side first
    assert "london bridge" in place_variants("London Bridge (E)") and "bridge" not in place_variants("London Bridge")
    assert place_variants("Selhurst T&R.S.M.D")[-1] == "selhurst"
    assert place_variants("Welwyn G.C.C.S.D.")[-1] == "welwyn garden city"
    locs = {"STRHAM": "Streatham", "STRHCOM": "Streatham Common", "STRHHL": "Streatham Hill",
            "STRHSDG": "Streatham Down Sidings", "STRHJN": "Streatham North Jn"}
    assert place_locations(locs, "Streatham") == ["STRHAM", "STRHSDG"]      # not the stations sharing its name
    assert place_locations({"WATFDJ": "Watford Junction", "WATFJS": "Watford Junction Signal WM372",
                            "WATFYD": "Watford Junction Yard"}, "Watford Junction") == ["WATFDJ", "WATFYD"]


def test_a_long_hostile_place_name_is_read_at_once():
    """CodeQL py/redos: a place name of many depot-like or numbered words ending in something else (from an XML or
    a typed name) is read straight away; before, each extra word doubled the time (40 words: minutes)."""
    import time
    from rstools.trackmap.pdfmap import STABLING_TAIL, place_variants
    for name in (" " + "00 " * 40 + "!", "Brighton" + " emud" * 40 + " !", "X " + "a1b2 " * 60 + "?"):
        start = time.perf_counter()
        STABLING_TAIL.search(name.lower())
        place_variants(name)
        assert time.perf_counter() - start < 0.5, name[:30]
    assert STABLING_TAIL.search("bognor sidings 2 emud").group().strip() == "sidings 2 emud"
    assert STABLING_TAIL.search("lovers walk t and r s m d no2").group().strip() == "t and r s m d no2"


def test_a_depot_shows_only_how_many_units_are_there():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.scene import match_roads, scene
    page = MapPage(0, 842, 595, "", [Track("running", [(100, 100), (400, 100)])],
                   [Label("SELHURST", 300, 60, 8), Label("Selhurst T&RSMD", 700, 300), Label("Plat 1", 380, 95)])
    keys = [("SELHRST", "1"), ("SELHDEP", "GUL"), ("SELHDEP", "YD1")]
    roads = match_roads(page, keys, {"SELHRST": "Selhurst", "SELHDEP": "Selhurst Depot Gullet Road"}, "Selhurst",
                        depots={"SELHDEP": "Selhurst"})
    assert roads[("SELHDEP", "GUL")].depot and roads[("SELHDEP", "GUL")].pts == [(700, 300)]
    stands = [Stand(f"U{i}", "377", "SELHDEP", road, 0, 3600, "", "", (f"U{i}",)) for i, road in
              enumerate(("GUL", "GUL", "YD1"))] + [Stand("U9", "377", "SELHRST", "1", 0, 3600, "", "", ("U9",))]
    sc = scene(stands, roads, 600, {"377": 4})
    assert sc.counts == [("Selhurst", (700, 300), 3)]             # one total for the depot, no units drawn there
    assert [u.stand.unit for u in sc.units] == ["U9"]


def test_coverage_lists_each_place_and_is_saved_without_overwriting(world):
    from rstools.trackmap.engine import coverage, save_coverage
    from rstools.trackmap.pdfmap import import_map
    import_map(str(world / "map.pdf"))
    rows = coverage(str(world / "plan.xml"), 0)
    brighton = next(r for r in rows if r.place == "Brighton")
    assert brighton.placed >= 1 and brighton.map_name == "map" and brighton.page == "Test 25"
    out = world / "out"
    out.mkdir()
    first = save_coverage(rows, str(out), 0)
    second = save_coverage(rows, str(out), 0)
    assert first != second and os.path.isfile(first) and os.path.isfile(second)


def _wait(root, done, timeout=10.0):
    return wait_until(root, done, timeout)                 # the work is done off the window's thread


def test_the_window_finds_the_place_by_itself_and_draws_trains_and_depot_totals(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import shutil
    from types import SimpleNamespace
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.scene import Road
    from rstools.trackmap.window import NIGHT_MODE, TrackMapWindow
    shutil.copy(world / "map.pdf", world / "second.pdf")
    import_map(str(world / "map.pdf"))
    import_map(str(world / "second.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        warned = []
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: warned.append(a))
        win = TrackMapWindow(root)
        win.xml_var.set(str(world / "plan.xml"))          # as if dropped: the places are read for the box
        assert _wait(root, lambda: "Brighton" in win._places or warned), warned
        win.place_var.set("Brighton")
        win._show()                                       # no 'Find pages': the best page is found and drawn
        assert _wait(root, lambda: win.view is not None), (win.status.cget("text"), warned)
        pages = list(win.page_box.cget("values"))
        assert any(p.startswith("Test 25 - BRIGHTON: ") and p.endswith("here (map)") for p in pages)
        assert any(p.endswith("(second)") for p in pages)          # the map named only when several are kept
        first = (win.view.map_name, win.view.page.index)
        win._goto(1)                                      # a page given beside the map: shown when clicked
        assert _wait(root, lambda: win.view is not None and (win.view.map_name, win.view.page.index) != first)
        assert win.page_box.get().endswith(f"({win.view.map_name})")
        assert root.opts.trackmap_place == "Brighton"     # remembered for next time
        win._set(3 * 3600)
        assert win.canvas.find_withtag("unit") and win._scene.trains
        if win.canvas.find_withtag("bar"):                # the view still: the bars drawn smoothly, the canvas
            assert _wait(root, lambda: bool(win.canvas.find_withtag("smoothbars")))       # lines kept unseen
            assert all(win.canvas.itemcget(i, "fill") == "" for i in win.canvas.find_withtag("bar"))
            if not win.canvas.find_withtag("running"):    # Real time, nothing on its way: smooth at once (not
                speed, win.playing = win.speed_var.get(), True              # plain each second, then smooth:
                win.speed_var.set(w.REAL_TIME)                              # a flicker)
                win._draw_units()
                assert win.canvas.find_withtag("smoothbars") and win._smooth_job is None
                win.playing = False
                win.speed_var.set(speed)
        win.view.roads[("BRGHDEP", "")] = Road(("BRGHDEP", ""), "Brighton depot", [(100, 100)], depot=True)
        win.show_vars["length"].set(True)
        win._shown_changed()                              # one bar per train, depot badges drawn with the units
        win.mode_var.set(NIGHT_MODE)
        win._mode_changed()
        assert _wait(root, lambda: win.view is not None and win.view.night)
        assert all(s.end == win.view.stands[0].end for s in win.view.stands)
        win._close()
    finally:
        root.destroy()


def test_dropped_files_go_where_they_belong(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.window import TrackMapWindow
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        import rstools.trackmap.window as w
        shown = []
        monkeypatch.setattr(w.messagebox, "showinfo", lambda *a, **k: shown.append(a))
        win = TrackMapWindow(root)
        added = []
        monkeypatch.setattr(win, "_import", lambda pdfs: added.extend(pdfs))
        win.take_files([str(world / "plan.xml"), str(world / "map.pdf"), str(world / "notes.docx"),
                        str(world / "plan.vpt")])
        assert win.xml_var.get() == str(world / "plan.xml") and added == [str(world / "map.pdf")]
        assert win.vpt_var.get() == str(world / "plan.vpt")          # a VPT dropped: its running lines are used
        assert shown and "notes.docx" in shown[0][1] and "plan.vpt" not in shown[0][1]
        win._close()
    finally:
        root.destroy()


def make_band_map(path):
    """A page as the WCML (LNW) book draws it: tracks as thin filled bands coloured by track circuit (one ending in
    an arrow head), platforms as red blocks numbered '1', '2'..., and a pale upright mileage grid of alike bands."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    yellow, green, red, blue = (Color(1, 0.8, 0), Color(0, 0.5, 0), Color(1, 0, 0), Color(0, 0, 1))
    for x in range(100, 800, 40):                                       # the grid
        c.setFillColor(blue)
        c.rect(x, 200, 0.4, 111, fill=1, stroke=0)
    for i, y in enumerate((400, 350, 300, 250)):
        c.setFillColor(yellow if i % 2 else green)
        p = c.beginPath()                                               # a band 3 pt deep, an arrow at its left
        p.moveTo(60, y + 1.5)
        p.lineTo(66, y + 5.5)
        p.lineTo(66, y + 3)
        p.lineTo(760, y + 3)
        p.lineTo(760, y)
        p.lineTo(66, y)
        p.lineTo(66, y - 2.5)
        p.close()
        c.drawPath(p, fill=1, stroke=0)
    c.setFillColor(red)
    c.rect(500, 230, 150, 17, fill=1, stroke=0)                         # platform 10, below the lowest track
    c.setFillColor(Color(1, 1, 1))
    c.setFont("Helvetica", 6)
    c.drawString(572, 236, "10")
    c.setFillColor(Color(0, 0, 0))
    c.setFont("Helvetica", 12)
    c.drawString(500, 180, "Watford Junction")
    c.showPage()
    c.save()


def test_a_page_drawn_in_filled_bands_reads_its_tracks_and_numbered_platforms(tmp_path):
    from rstools.trackmap.pdfmap import page_from_dict, read_page_layout
    from rstools.trackmap.scene import match_roads
    make_band_map(str(tmp_path / "bands.pdf"))
    page = page_from_dict(read_page_layout(str(tmp_path / "bands.pdf"), 0))
    roads = [t for t in page.tracks if t.kind == "running"]
    assert len(roads) == 4 and all(abs(t.pts[0][1] - t.pts[-1][1]) < 2 and t.length > 650 for t in roads)
    assert "Plat 10" in {lb.text for lb in page.labels}                 # the number in its red block
    got = match_roads(page, [("WATFDJ", "10")], {"WATFDJ": "Watford Junction"}, "Watford Junction")
    assert abs(got[("WATFDJ", "10")].pts[0][1] - (595 - 250)) < 4      # the track along the block


# --------------------------------------------------------------------------- lengths, labels and the overnight view
TPR_LINES = [
    (1, 16.0, False, "5.3 Junction Margins and Station Planning Rules"),
    (1, 13.0, True, "SO500 TESTVILLE TO NOWHERE"),
    (1, 12.0, True, "Testville"),
    (1, 10.0, True, "Berthing Facilities"),
    (1, 10.0, True, "Cars Notes"),
    (1, 10.0, False, "Up No 1 Siding 8"),
    (1, 10.0, False, "Platform 9 12*"),
    (1, 10.0, False, "Shed Road No 2 10 Carriage washing facilities"),
    (1, 10.0, False, "* Maximum to be berthed in Platforms 9-19 = 60 cars"),
    (1, 10.0, True, "Junction Margins"),
    (1, 10.0, False, "Between any departure 3"),
    (2, 12.0, True, "SO250A - Testville Wall Sidings"),
    (2, 10.0, True, "Berthing Facilities"),
    (2, 10.0, True, "Location Cars Notes"),
    (2, 10.0, False, "No 2 Siding 6"),
    (3, 14.0, False, "5.4.2 Platform Lengths"),
    (3, 13.0, True, "SO500 TESTVILLE TO NOWHERE"),
    (3, 12.0, True, "Testville"),
    (3, 10.0, True, "Platform Direction Usable Length Notes"),
    (3, 10.0, False, "1 \u2013 Up Main Up 164"),
    (3, 10.0, False, "9 Both 269"),
    (3, 10.0, False, "18 Both 254 to Signal TVC 497"),
    (3, 10.0, False, "18 Both 318 to Signal TVC 499"),
    (3, 10.0, False, "5"),
    (3, 8.0, False, "# Both 433 International services only"),
]


def test_platform_and_siding_lengths_are_read_from_the_tpr():
    from rstools.trackmap.lengths import parse_lines, road_length
    found = {s.name: s for s in parse_lines(TPR_LINES)}
    t = found["Testville"]
    assert t.platforms == {"1": 164.0, "9": 269.0, "18": 318.0, "5": 433.0}
    assert t.berths == {"Up No 1 Siding": 8, "Platform 9": 12, "Shed Road No 2": 10}      # not the footnote
    assert found["Testville Wall Sidings"].berths == {"No 2 Siding": 6}
    from rstools.trackmap.pdfmap import norm_place
    table = {norm_place(n): s for n, s in found.items()}
    p9 = road_length("Testville", "Testville", "9", table)
    assert (p9.metres, p9.cars) == (269.0, 12)
    assert road_length("Testville", "Testville Wall Siding", "S2", table).cars == 6
    assert road_length("Testville", "Testville Up Siding", "1", table).cars == 8
    assert road_length("Testville", "Testville Down Siding", "", table).cars is None      # not guessed


def test_a_train_takes_its_true_share_of_its_platform_and_is_shown_when_too_long():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import Road, scene
    road = Road(("TV", "1"), "Plat 1", [(200.0, 0.0), (0.0, 0.0)], extent=(0.0, 200.0), platform=True, metres=160.0)
    s = [Stand(u, "377/4", "TV", "1", 0, 3600, "2A01", "2A02", ("A", "B"), i) for i, u in enumerate(("A", "B"))]
    sc = scene(s, {("TV", "1"): road}, 60, {"377/4": 4}, metres={"377/4": 80.0})
    (tr,) = sc.trains                                  # one train: one label for both units
    assert [u.stand.unit for u in sc.units] == ["A", "B"] and not tr.over
    assert abs(tr.a[0] - 199.0) < 0.1 and tr.b[0] < 1.1        # 160 m of a 160 m platform: all of it
    three = s + [Stand("C", "377/4", "TV", "1", 0, 3600, "2A01", "2A02", ("A", "B", "C"), 2)]
    long = scene(three, {("TV", "1"): road}, 60, {"377/4": 4}, metres={"377/4": 80.0})
    assert any(t.over for t in long.trains) and "longer than the 160 m platform" in long.warnings[0]
    through = Road(("TV", "1"), "Plat 1", [(0.0, 0.0), (400.0, 0.0)], guessed_end=True, extent=(100.0, 300.0),
                   platform=True)
    mid = scene(s[:1], {("TV", "1"): through}, 60, {"377/4": 4})
    u = mid.units[0]
    assert 100 < u.a[0] < u.b[0] < 300 and abs((u.a[0] + u.b[0]) / 2 - 200) < 2          # a through platform: middle
    squeezed = scene(three, {("TV", "1"): Road(("TV", "1"), "Plat 1", [(0.0, 0.0), (40.0, 0.0)], platform=True)},
                     60, {"377/4": 4})
    assert max(u.b[0] for u in squeezed.units) <= 40.5      # no TPR length: never drawn off the platform


def _terminus(box_x0, box_x1):
    """Endtown: platform roads drawn apart from the throat (loose at both ends), the platforms from box_x0 to box_x1;
    platform 4 drawn only as long as its platform. The labels sit nearer the throat end."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    tracks, labels = [], [Label("ENDTOWN", 100, 60, 8)]
    for n, y in (("1", 100), ("2", 120), ("3", 140)):
        tracks.append(Track("running", [(50.0, y), (240.0, y)]))
        tracks.append(Track("platform", [(box_x0, y + 3), (box_x1, y + 3), (box_x1, y + 9), (box_x0, y + 9),
                                         (box_x0, y + 3)]))
        labels.append(Label(f"Plat {n}", box_x1 + 35, y + 6, 4))
    tracks.append(Track("running", [(box_x0, 160.0), (box_x1, 160.0)]))
    tracks.append(Track("platform", [(box_x0, 163.0), (box_x1, 163.0), (box_x1, 169.0), (box_x0, 169.0),
                                     (box_x0, 163.0)]))
    labels.append(Label("Plat 4", box_x1 - 10, 166, 4))
    return MapPage(0, 842, 595, "", tracks, labels)


def test_trains_stand_against_the_buffers_at_a_terminus_whatever_their_length():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import match_roads, scene
    keys = [("ENDT", n) for n in "1234"]
    roads = match_roads(_terminus(50.0, 150.0), keys, {"ENDT": "Endtown"}, "Endtown")
    assert set(roads) == set(keys) and all(r.at_buffers and r.pts[0][0] == 50.0 for r in roads.values())
    for n in "14":
        for fleet, cars in (("455", 4), ("377", 12)):
            s = Stand("A", fleet, "ENDT", n, 0, 3600, "2A01", "2A02", ("A",), 0)
            u = scene([s], roads, 60, {fleet: cars}).units[0]
            assert u.a[0] < 52 and u.b[0] > u.a[0]                # from the buffer stop, short train or long
    through = match_roads(_terminus(100.0, 180.0), keys[:3], {"ENDT": "Endtown"}, "Endtown")
    assert not any(r.at_buffers for r in through.values())        # platforms short of the track ends: through
    s = Stand("A", "455", "ENDT", "1", 0, 3600, "2A01", "2A02", ("A",), 0)
    u = scene([s], through, 60, {"455": 4}).units[0]
    assert 100 < min(u.a[0], u.b[0]) and max(u.a[0], u.b[0]) < 180      # in the middle of the platform


def test_a_line_cut_at_the_edge_of_a_strip_is_not_taken_for_buffers():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.scene import match_roads, scene
    tracks = [Track("running", [(42.0, 100.0), (800.0, 100.0)]), Track("running", [(800.0, 100.0), (830.0, 130.0)]),
              Track("running", [(80.0, 200.0), (300.0, 200.0)]), Track("running", [(300.0, 200.0), (330.0, 230.0)])]
    labels = [Label("MIDTOWN", 300, 60, 8), Label("Platform 1", 400, 92, 4), Label("Platform 2", 100, 192, 4)]
    page = MapPage(0, 842, 595, "", tracks, labels)
    roads = match_roads(page, [("MID", "1"), ("MID", "2")], {"MID": "Midtown"}, "Midtown")
    one, two = roads[("MID", "1")], roads[("MID", "2")]
    assert not one.at_buffers and two.at_buffers           # labelled at the cut end: a bay, not a through line
    s = Stand("A", "455", "MID", "1", 0, 3600, "2A01", "2A02", ("A",), 0)
    u = scene([s], roads, 60, {"455": 4}).units[0]
    assert 330 < min(u.a[0], u.b[0]) and max(u.a[0], u.b[0]) < 470     # beside its label, not at the strip's edge


def test_train_labels_give_headcodes_once_and_follow_the_toggles():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import TrainDraw, train_text
    s = [Stand(u, "377/4", "TV", "1", 0, 3600, "2A01", "2A02", ("A", "B"), i) for i, u in enumerate(("BI1", "BI2"))]
    tr = TrainDraw(("TV", "1"), s, (0, 0), (1, 0), 160.0, 8)
    full = train_text(tr, {"headcodes": True, "diagrams": True, "types": True})
    assert full == ["2A01 > 2A02", "377/4 BI1+BI2"]
    assert train_text(tr, {"headcodes": False, "diagrams": False, "types": True}) == ["2x377/4"]
    assert train_text(tr, {"length": True, "types": False}) == ["2A01 > 2A02", "8 cars"]
    assert train_text(tr, {"headcodes": False, "diagrams": False, "types": False}) == []
    night = [Stand("BI1", "377/4", "TV", "1", 0, 3600, "5A01", "", ("BI1",), 0, next_train="2B05", next_unit="BI7",
                   next_time=5 * 3600 + 4 * 60)]
    text = train_text(TrainDraw(("TV", "1"), night, (0, 0), (1, 0), 80.0, 4), {}, night=True)
    assert text == ["5A01 > 2B05 05:04", "377/4 BI1>BI7"]


def test_labels_are_placed_clear_of_each_other_and_of_the_trains():
    from rstools.trackmap.scene import _overlap, place_labels
    items = [((0.0, 100.0 + 12 * i), (200.0, 100.0 + 12 * i), 120.0, 24.0) for i in range(4)]   # tracks 12 px apart
    bars = [(0.0, 97.0 + 12 * i, 200.0, 103.0 + 12 * i) for i in range(4)]
    spots = place_labels(items, bars)
    rects = [(x - 60, y - 12, x + 60, y + 12) for (x, y), _far in spots]
    assert all(_overlap(a, b) == 0 for i, a in enumerate(rects) for b in rects[i + 1:])
    assert all(_overlap(r, b) == 0 for r in rects for b in bars)


def test_only_text_that_helps_planning_is_shown_on_the_map():
    from rstools.trackmap.pdfmap import map_text, useful_label
    for keep in ("WALL SIDING", "Plat 7", "PLATFORM 3", "DOWN MAIN", "Lovers Walk Depot", "Three Bridges"):
        assert useful_label(keep), keep
    for drop in ("T1280", "1844A", "50m32ch", "- 01293847756", "See 17", "Go to Page 62", "Sussex 18", "SO500",
                 "Ext: 0330 085 75006 Int: 085 75006", "Pedestrian Access", "Grid Ref: 042 495", "1709pts at 26m",
                 "CHAINAGE + 26m 47c", "Email Ian.Smith@example.com", "Phone Number"):
        assert not useful_label(drop, "Sussex 25"), drop
    assert map_text("NO. 2 Shed Road (12 CARS) 385yds") == "NO. 2 Shed Road (12 CARS)"


def test_a_road_is_found_by_its_number_among_alike_labels():
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import label_for
    labels = [Label("NO. 2 Shed Road (12 CARS)", 0, 0), Label("NO. 3 Shed Road (12 CARS)", 0, 20)]
    here = (0, 10)                                  # where the page names Littlehampton
    assert label_for(("LTLPSH", "S3"), "Littlehampton Shed", "Littlehampton", labels, here).text.startswith("NO. 3")
    assert label_for(("LTLPSH", "S2"), "Littlehampton Shed", "Littlehampton", labels, here).text.startswith("NO. 2")


def test_overnight_view_lists_each_units_next_working(world):
    from rstools.trackmap.engine import _read_xml, night_stands
    xml = _read_xml(str(world / "plan.xml"))
    from rstools.trackmap.occupancy import END, place_locations
    found = night_stands(xml, place_locations(xml.locations, "Brighton"), 0)
    assert found and all(s.end == END for s in found)
    assert any(s.next_unit and s.next_time >= 0 for s in found)


def test_signal_and_points_numbers_show_only_beside_a_standing_train():
    from rstools.trackmap.pdfmap import track_label, useful_label
    from rstools.trackmap.scene import near_paths
    for on_track in ("T448R", "1844A", "44A 44B", "VTB3", "Brinkley Road LC", "Controlled Signal", "*T236"):
        assert track_label(on_track, "Sussex 25") and not useful_label(on_track, "Sussex 25"), on_track
    for never in ("WALL SIDING", "Plat 7", "28M", "25CH", "50m32ch", "See 17", "Go to Page 62", "Phone Number",
                  "Ext: 0330 085 75006 Int: 085 75006", "Access Point - road rail", "Grid Ref: 042 495", "Sussex 25"):
        assert not track_label(never, "Sussex 25"), never
    labels = [(100.0, 96.0), (300.0, 96.0), (100.0, 150.0), (205.0, 100.0)]
    paths = [[(50.0, 100.0), (200.0, 100.0)]]                    # a train standing from x 50 to 200
    assert near_paths(labels, paths) == [0, 3]                  # beside it and just past its end; not the others
    assert near_paths(labels, []) == []


def test_kept_maps_are_read_once_and_the_lengths_are_not_a_map(world):
    from rstools.trackmap.pdfmap import NOT_A_MAP, import_map, load_map, store_dir, stored_maps
    name = import_map(str(world / "map.pdf"))
    Path(os.path.join(store_dir(), NOT_A_MAP)).write_bytes(b"")
    assert stored_maps() == [name]
    assert load_map(name) is load_map(name)                     # unchanged: not read again
    import shutil
    shutil.copy(world / "map.pdf", world / "lengths.pdf")
    assert import_map(str(world / "lengths.pdf")) == "lengths map"
    assert os.path.getsize(os.path.join(store_dir(), NOT_A_MAP)) == 0     # the lengths kept are left alone
    with open(os.path.join(store_dir(), name + ".json.gz"), "wb") as fh:
        import gzip
        fh.write(gzip.compress(b'{"pages": [{"index": 0}]}'))
    from rstools.trackmap.pdfmap import TrackMapError
    with pytest.raises(TrackMapError, match="damaged"):
        load_map(name)


def make_shaded_map(path):
    """A Sussex-style page drawn in other shades: most lines in the known thin palette (grey running lines), the
    sidings in another green, a red platform box, a signal circle and a signal's lamps, a bridge's mark, a mileage
    post and an arrow's stem."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setLineWidth(1.0)
    c.setStrokeColor(Color(109 / 255, 110 / 255, 112 / 255))
    for i in range(22):                                          # running lines in KINDS' grey
        c.line(40, 40 + i * 20, 800, 40 + i * 20)
    c.setStrokeColor(Color(73 / 255, 183 / 255, 73 / 255))
    c.line(100, 500, 400, 500)                                   # a siding in another green
    c.line(400, 500, 420, 480)                                   # ... joining the line below
    c.circle(600, 495, 2)                                        # a signal head (green circle)
    lamps = c.beginPath()                                        # a signal's four lamps drawn as one path (Kent 3)
    for k in range(4):
        lamps.circle(600 + 6 * k, 470, 3)
    c.drawPath(lamps, stroke=1, fill=0)
    mark = c.beginPath()                                         # a bridge's mark across two lines (Sussex 43)
    mark.moveTo(646, 428)
    mark.lineTo(650, 432)
    mark.lineTo(650, 468)
    mark.lineTo(646, 472)
    c.drawPath(mark, stroke=1, fill=0)
    c.setStrokeColor(Color(241 / 255, 51 / 255, 56 / 255))
    c.rect(450, 512, 120, 14, fill=0)                            # a platform drawn as a red box
    c.setStrokeColor(Color(0, 0, 0))
    c.setLineWidth(2.0)
    c.line(700, 560, 700, 575)                                   # a mileage post joining nothing
    c.setStrokeColor(Color(109 / 255, 110 / 255, 112 / 255))
    c.setLineWidth(1.0)
    c.line(300, 565, 300, 590)                                   # an arrow's upright stem
    c.bezier(100, 300, 150, 300, 150, 340, 200, 340)             # a curved track (Bezier)
    c.showPage()
    c.save()


def test_track_in_other_shades_is_read_and_symbols_are_not(tmp_path):
    from rstools.trackmap.pdfmap import hue_kind, page_from_dict, read_page_layout
    assert hue_kind((73, 183, 73)) == "siding" and hue_kind((0, 120, 190)) == "running"
    assert hue_kind((241, 51, 56)) == "points" and hue_kind((196, 53, 144)) == "platform"
    assert hue_kind((141, 143, 144)) == "running" and hue_kind((35, 31, 32)) is None
    assert hue_kind((249, 237, 148)) is None                              # a yellow highlight
    make_shaded_map(str(tmp_path / "shaded.pdf"))
    page = page_from_dict(read_page_layout(str(tmp_path / "shaded.pdf"), 0))
    sidings = [t for t in page.tracks if t.kind == "siding"]
    assert any(abs(t.pts[0][1] - 95) < 1 and t.length > 290 for t in sidings)           # the green siding
    assert not any(max(abs(p[0] - 600) for p in t.pts) < 5 for t in sidings)             # not the signal circle
    assert not any(all(595 <= p[0] <= 623 and 120 <= p[1] <= 130 for p in t.pts) for t in sidings)   # nor lamps
    assert not any(all(645 <= p[0] <= 651 for p in t.pts) for t in page.tracks)          # nor the bridge's mark
    assert any(t.kind == "platform" and 115 < max(p[0] for p in t.pts) - min(p[0] for p in t.pts) < 125
               for t in page.tracks)                                                     # the red box: a platform
    assert not any(t.kind == "points" for t in page.tracks if all(abs(p[0] - 700) < 1 for p in t.pts))   # post
    assert not any(all(abs(p[0] - 300) < 1 for p in t.pts) and t.pts[0][1] < 40 for t in page.tracks)   # stem
    curve = next(t for t in page.tracks if t.pts[0] == (100.0, 295.0) or t.pts[-1] == (100.0, 295.0))
    assert len(curve.pts) > 4 and (150.0, 295.0) not in curve.pts       # along the curve, not its control points


def test_a_page_pointing_to_a_station_is_not_taken_for_it():
    from rstools.trackmap.pdfmap import Label, MapPage
    from rstools.trackmap.scene import anchor_of, label_for
    labels = [Label("To", 718, 378, 4.4), Label("Horsham", 718, 385, 4.4), Label("See 39", 718, 393, 4.4),
              Label("HOLMWOOD", 500, 300, 8), Label("Plat 1", 520, 320, 4), Label("Plat 2", 520, 340, 4)]
    page = MapPage(0, 842, 595, "Sussex 38", [], labels)
    assert anchor_of(page, "Horsham") is None                     # 'To Horsham, see 39': where the line goes
    assert label_for(("HRSH", "1"), "Horsham", "Horsham", labels, anchor_of(page, "Horsham")) is None
    page = MapPage(0, 842, 595, "Sussex 39", [], labels + [Label("HORSHAM", 300, 100, 9)])
    assert anchor_of(page, "Horsham") == (300, 100)


def test_the_page_showing_most_of_a_place_is_chosen_and_named(world):
    from rstools.trackmap.engine import best_pages, day_to_show
    from rstools.trackmap.pdfmap import import_map
    import_map(str(world / "map.pdf"))
    xml = str(world / "plan.xml")
    picks = best_pages("All track maps", "Brighton", xml, day_to_show(xml, 0))
    assert picks and picks[0].found and picks[0].named
    assert picks[0].name == "Test 25 - BRIGHTON" and len(picks[0].found) <= picks[0].total
    assert all(p.found for p in picks)                            # pages showing none of it are left out


def test_maps_read_by_an_older_version_are_read_again_or_asked_for(world):
    import gzip
    import json
    from rstools.trackmap.engine import refresh_outdated
    from rstools.trackmap.pdfmap import FORMAT, import_map, map_source, outdated_maps, store_dir
    name = import_map(str(world / "map.pdf"))
    assert map_source(name) == (FORMAT, os.path.abspath(str(world / "map.pdf"))) and outdated_maps() == []
    kept = os.path.join(store_dir(), name + ".json.gz")
    with gzip.open(kept, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    data["format"] = 1                                            # as an older version kept it
    with gzip.open(kept, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.utime(kept, (1, 1))
    assert outdated_maps() == [(name, os.path.abspath(str(world / "map.pdf")))]
    assert refresh_outdated() == ([name], [])                    # its PDF is still there: read again
    assert outdated_maps() == []
    data.pop("path")
    with gzip.open(kept, "wt", encoding="utf-8") as fh:
        json.dump(dict(data, format=1), fh)
    os.utime(kept, (2, 2))
    assert refresh_outdated() == ([], [name])                    # not known where: the user is asked for it



def test_only_the_books_of_a_family_whose_reading_changed_are_read_again(world, monkeypatch):
    """Each kept map notes its drawing family and that family's FAMILY_FORMAT: a change to one family's reading reads
    only its books again (not every book, as a change to FORMAT does); several books are read again at once."""
    from rstools.trackmap import engine, pdfmap
    name = pdfmap.import_map(str(world / "map.pdf"))
    family = pdfmap._read_as(name)[2]
    assert family in pdfmap.FAMILY_FORMAT and pdfmap.outdated_maps() == []
    others = {f: n for f, n in pdfmap.FAMILY_FORMAT.items() if f != family}
    monkeypatch.setattr(pdfmap, "FAMILY_FORMAT", dict(others, **{family: pdfmap.FAMILY_FORMAT[family]}))
    for f in others:
        pdfmap.FAMILY_FORMAT[f] += 1                            # another family's reading changed: not this book
    assert pdfmap.outdated_maps() == []
    pdfmap.FAMILY_FORMAT[family] += 1                           # its own family's: read again
    assert pdfmap.outdated_maps() == [(name, os.path.abspath(str(world / "map.pdf")))]
    seen = []
    assert engine.refresh_outdated(progress=lambda f, m: seen.append(m)) == ([name], [])
    assert pdfmap.outdated_maps() == [] and pdfmap._read_as(name)[3] == pdfmap.FAMILY_FORMAT[family]
    assert any("again" in m for m in seen)

def test_the_window_asks_for_maps_an_older_version_read(world):
    tk = pytest.importorskip("tkinter")
    import gzip
    import json
    from rstools.trackmap.pdfmap import import_map, store_dir
    from rstools.trackmap.window import TrackMapWindow
    name = import_map(str(world / "map.pdf"))
    kept = os.path.join(store_dir(), name + ".json.gz")
    with gzip.open(kept, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    data.pop("path")
    with gzip.open(kept, "wt", encoding="utf-8") as fh:
        json.dump(dict(data, format=1), fh)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = TrackMapWindow(root)
        assert _wait(root, lambda: bool(win._outdated))
        assert win.old_note.winfo_manager() and name in win.old_note.cget("text")
        win._close()
    finally:
        root.destroy()


def test_sidings_named_in_short_or_cut_off_are_part_of_their_station():
    from rstools.trackmap.engine import _places
    from rstools.trackmap.occupancy import parent_of, place_locations
    locs = {"THBDGS": "Three Bridges", "THBDNCS": "3Bdgs Down Thameslink Sdgs", "THBDTGS": "Three BridgesTilgate Sdgs",
            "HFDN": "Hertford North", "HFDNCHS": "Hertford Nth C.H.S.", "BOGNORR": "Bognor Regis",
            "BOGNMR": "Bognor Middle Road", "STRHAM": "Streatham", "STRHHL": "Streatham Hill",
            "STRHSH": "Streatham Hill Shed", "REDHILL": "Redhill", "REDHUGL": "Redhill Up Tonbridge Sidin",
            "SOTON": "Southampton Central", "SOTAP": "Southampton Airport Parkwa",
            "SOTOWDL": "Southampton Western Docks Lp",
            "CAMBDGE": "Cambridge", "CAMBNTH": "Cambridge North", "HARGY": "Harringay",
            "HRGYURV": "Harringay Up Rev Sdgs", "THBD200": "Three Bridges Signal T1200"}
    assert parent_of(locs, "3Bdgs Down Thameslink Sdgs") == "Three Bridges"
    assert parent_of(locs, "Three BridgesTilgate Sdgs") == "Three Bridges"
    assert parent_of(locs, "Hertford Nth C.H.S.") == "Hertford North"
    assert parent_of(locs, "Bognor Middle Road") == "Bognor Regis"           # the one station of that first word
    assert parent_of(locs, "Streatham Hill Shed") == "Streatham Hill"        # the most particular station
    assert parent_of(locs, "Redhill Up Tonbridge Sidin") == "Redhill"
    assert parent_of(locs, "Southampton Western Docks Lp") == "Southampton Western Docks Lp"   # two stations:
    # neither (Southampton's goods loops are put at Southampton Central by the built-in Map names list)
    assert parent_of(locs, "Cambridge North") == "Cambridge North"           # a station of its own
    assert place_locations(locs, "Three Bridges") == ["THBDGS", "THBDNCS", "THBDTGS"]       # never its signal
    assert place_locations(locs, "Streatham") == ["STRHAM"]
    places = _places(locs, ["THBDNCS", "THBDTGS", "HRGYURV", "BOGNMR", "STRHSH"])
    assert places == {"Three Bridges": ["THBDNCS", "THBDTGS"], "Harringay": ["HRGYURV"],
                      "Bognor Regis": ["BOGNMR"], "Streatham Hill": ["STRHSH"]}    # even with no unit at the station


def test_platform_and_siding_labels_are_matched_by_their_whole_name():
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import label_for
    anchor = (100.0, 0.0)
    row = [Label(f"Platform {n}", 100, 300 + 45 * (4 - n)) for n in range(5)]       # 0 is 480 below the name
    assert label_for(("KX", "0"), "Kings Cross", "Kings Cross", row, anchor).text == "Platform 0"   # the same row
    far = [Label("Plat 1", 100, 100), Label("Plat 2", 100, 600)]
    assert label_for(("KX", "2"), "Kings Cross", "Kings Cross", far, anchor) is None      # another station's
    parts = [Label("Platform 4", 100, 100), Label("Platform 4a", 160, 100)]
    assert label_for(("CB", "4"), "Cambridge", "Cambridge", parts, anchor).text == "Platform 4"
    assert label_for(("CB", "4A"), "Cambridge", "Cambridge", parts, anchor).text == "Platform 4a"
    assert label_for(("CB", "4F"), "Cambridge", "Cambridge", parts, anchor).text == "Platform 4"   # front of 4

    def road(name, plat, labels):
        lb = label_for(("X", plat), name, name.split()[0], labels, anchor)
        return lb.text if lb else None
    assert road("Streatham Up Siding W", "S1", [Label("UP SIDING EAST", 100, 50),
                                               Label("UP SIDING WEST", 100, 90)]) == "UP SIDING WEST"
    assert road("Peterborough Spital Sdgs", "", [Label("Spital Tamper Sidings", 100, 50),
                                                 Label("Spital Sidings", 100, 90)]) == "Spital Sidings"
    assert road("Hove Yard Sidings 3-6", "S3", [Label("No.6 Siding", 100, 50), Label("No.3 Siding", 100, 90)]) \
        == "No.3 Siding"
    assert road("Cambridge Reception Sdgs", "", [Label("Engineering Sidings", 100, 50),
                                                 Label("Reception", 100, 90)]) == "Reception"
    assert road("Caterham Sidings", "SDG", [Label("SIDINGS", 100, 50)]) == "SIDINGS"     # its whole name
    assert road("Gatwick C.H.S.", "S2", [Label("2", 100, 50), Label("DOWN MAIN", 100, 60)]) is None   # not a '2'
    assert road("Brighton Down Siding", "1N", [Label("1", 100, 50), Label("DOWN MAIN", 100, 60)]) is None


def test_two_roads_never_share_one_track():
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.scene import match_roads
    tracks = [Track("siding", [(100.0, 100.0), (300.0, 100.0)]), Track("siding", [(100.0, 130.0), (300.0, 130.0)]),
              Track("running", [(0.0, 200.0), (400.0, 200.0)]), Track("running", [(0.0, 225.0), (400.0, 225.0)])]
    labels = [Label("HOME", 200, 20, 8), Label("CARRIAGE SIDINGS", 150, 112), Label("MALTHOUSE SIDING", 250, 102),
              Label("Plat 1", 200, 207), Label("Plat 2", 236, 210), Label("NENE SIDING", 380, 196)]
    page = MapPage(0, 842, 595, "", tracks, labels)
    names = {"HM": "Home", "HMCS": "Home Carriage Sidings", "HMMS": "Home Malthouse Siding", "HMNS": "Home Nene Siding"}
    keys = [("HMCS", "S1"), ("HMMS", ""), ("HM", "1"), ("HM", "2"), ("HMNS", "")]
    roads = match_roads(page, keys, names, "Home")
    assert roads[("HMMS", "")].pts[0][1] == 100 and roads[("HMCS", "S1")].pts[0][1] == 130   # nearest label first
    assert roads[("HM", "1")].pts[0][1] == 200 and roads[("HM", "2")].pts[0][1] == 225     # not both on one track
    assert ("HMNS", "") not in roads                # a siding never stands on a platform's track: not on this page


def test_parts_of_a_platform_stand_one_behind_the_other_and_units_at_a_signal_at_it():
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import Road, scene
    road = Road(("TV", "7"), "Plat 7", [(0.0, 0.0), (400.0, 0.0)], extent=(0.0, 400.0), platform=True,
                buffers=True)
    roads = {("TV", "7"): road, ("TV", "7F"): road}
    s = [Stand("A", "377/4", "TV", "7", 0, 3600, "2A01", "2A02", ("A",), 0),
         Stand("B", "377/4", "TV", "7F", 0, 3600, "2B01", "2B02", ("B",), 0)]
    sc = scene(s, roads, 60, {"377/4": 4})
    (b, a) = sorted(sc.units, key=lambda u: u.a[0])
    assert b.stand.unit == "B" and a.stand.unit == "A" and b.b[0] <= a.a[0]   # 7F at the front, never over 7
    assert {tr.key for tr in sc.trains} == {("TV", "7"), ("TV", "7F")}
    sig = Road(("HT1", ""), "T1401", [(0.0, 0.0), (400.0, 0.0)], guessed_end=True, label_at=300.0, signal=True)
    u = scene([Stand("C", "377/4", "HT1", "", 0, 3600, "2C01", "2C02", ("C",), 0)], {("HT1", ""): sig}, 60,
              {"377/4": 4}).units[0]
    assert u.a[0] < 300 < u.b[0]                    # at the signal, not at the end of the line


def test_track_circuit_names_are_not_shown_and_pages_named_by_code_say_the_place():
    from rstools.trackmap.engine import _head
    from rstools.trackmap.pdfmap import Label, MapPage, Track, shown_names
    circuits = [Label(f"AB{chr(65 + i)}{chr(70 + i)}", 10 + 30 * i, 100, 3) for i in range(12)]
    page = MapPage(0, 842, 595, "Page 9", [Track("running", [(0, 0), (500, 0)])] * 4,
                   circuits + [Label("Platform 1", 50, 50, 4), Label("DOWN MAIN", 70, 70, 4), Label("HOVE", 9, 9, 3)],
                   codes={"KNGX": (10.0, 100.0)})
    assert [lb.text for lb in shown_names(page)] == ["Platform 1", "DOWN MAIN", "HOVE"]
    assert _head(page, (10.0, 100.0), "London Kings Cross") == "London Kings Cross"   # not its circuit 'ABAF'


def _sidings_page(numbers=True, order=(1, 2, 3, 4, 5, 6), title="CARRIAGE SIDINGS"):
    """A siding fan beside the running line, named only 'CARRIAGE SIDINGS' (as Streatham Hill's is), its roads
    numbered on the map ('1' .. '6', in `order` from the running line outwards) or not at all; the label is nearest
    the outermost road, so the nearest road is not road 1."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    tracks = [Track("running", [(0.0, 300.0), (600.0, 300.0)]), Track("running", [(0.0, 320.0), (600.0, 320.0)])]
    labels = [Label("STREATHAM HILL", 300, 360, 10), Label("Plat 1", 300, 312), Label(title, 250, 150, 5)]
    for i, n in enumerate(order):
        y = 280.0 - 22 * i                                       # 280 nearest the running line ... 170 furthest
        tracks.append(Track("siding", [(150.0, y), (450.0, y)]))
        if numbers:
            labels.append(Label(str(n), 140, y, 4))
    tracks.append(Track("points", [(450.0, 280.0), (480.0, 300.0)]))
    return MapPage(0, 842, 595, "Test 7", tracks, labels)


def test_numbered_sidings_go_on_the_road_the_map_numbers():
    """'Streatham Hill Sidings' road 3 is drawn on the road the map numbers 3 - not on the road nearest the
    sidings' label - whichever other roads are in use, and with the same road every time."""
    from rstools.trackmap.scene import match_roads
    names = {"STRH": "Streatham Hill", "STRHS": "Streatham Hill Sidings"}
    page = _sidings_page(order=(6, 5, 4, 3, 2, 1))              # numbered from the outside in
    y = {n: 280.0 - 22 * i for i, n in enumerate((6, 5, 4, 3, 2, 1))}
    for keys in ([("STRHS", "3"), ("STRHS", "5")], [("STRHS", "5")], [("STRHS", "1"), ("STRHS", "3"), ("STRH", "1")]):
        roads = match_roads(page, keys, names, "Streatham Hill", used={"STRHS": ["1", "2", "3", "4", "5", "6"]})
        for k in keys:
            if k[0] == "STRHS":
                r = roads[k]
                assert r.pts[0][1] == y[int(k[1])] and r.number == k[1] and not r.counted, (keys, k)
                assert r.name == f"CARRIAGE SIDINGS road {k[1]}"
    roads = match_roads(page, [("STRHS", "S4"), ("STRHS", "9")], names, "Streatham Hill")
    assert roads[("STRHS", "S4")].pts[0][1] == y[4] and ("STRHS", "9") not in roads    # no road 9: not guessed


def test_sidings_the_map_does_not_number_are_counted_from_the_running_line():
    from rstools.trackmap.scene import match_roads
    names = {"STRHS": "Streatham Hill Sidings"}
    page = _sidings_page(numbers=False)
    roads = match_roads(page, [("STRHS", "2"), ("STRHS", "6")], names, "Streatham Hill",
                        used={"STRHS": ["1", "2", "3", "4", "5", "6"]})
    assert roads[("STRHS", "2")].pts[0][1] == 258 and roads[("STRHS", "6")].pts[0][1] == 170
    assert roads[("STRHS", "2")].counted
    alone = match_roads(page, [("STRHS", "6")], names, "Streatham Hill", used={"STRHS": ["1", "2", "6"]})
    assert alone[("STRHS", "6")].pts[0][1] == 170                # the same road on a day only road 6 is used


def test_a_named_road_beside_numbered_sidings_keeps_its_own_track():
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import match_roads
    page = _sidings_page(numbers=False)
    page.labels.append(Label("UP SIDING WEST", 300, 166, 4))     # names the outermost road itself
    names = {"STRHS": "Streatham Hill Sidings", "STRHW": "Streatham Hill Up Siding West"}
    roads = match_roads(page, [("STRHS", "5"), ("STRHW", "")], names, "Streatham Hill",
                        used={"STRHS": ["1", "2", "3", "4", "5"]})
    assert roads[("STRHW", "")].pts[0][1] == 170 and roads[("STRHS", "5")].pts[0][1] == 192


def test_a_unit_stays_on_the_road_it_came_in_on_all_day_and_overnight(world):
    """The road a unit stands on is the one it arrived on (as on the berthing charts), through the day and in the
    overnight view, and the morning picture shows it where it was berthed the night before."""
    from rstools.trackmap.engine import _read_xml, _stands_for
    xml = _read_xml(str(world / "plan.xml"))
    tr = next(t for t in xml.trains.values() if any(c.loc == "BRGHTN" and c.plat for c in t.calls))
    for t in xml.trains.values():                               # every train leaves Brighton from platform 9
        for c in t.calls:
            if c.loc == "BRGHTN" and c.dep is not None and c.arr is None and c.plat:
                c.plat = "9"
    assert tr is not None
    day = [s for s in _stands_for(xml, ["BRGHTN"], 0, False) if s.arrived_as and not s.passing]
    assert day and all(s.plat != "9" or s.leaves_from == "" for s in day)
    assert any(s.leaves_from == "9" for s in day)
    night = {s.unit: s.plat for s in _stands_for(xml, ["BRGHTN"], 0, True)}
    tue = [s for s in _stands_for(xml, ["BRGHTN"], 1, False) if s.start == 0 and not s.arrived_as]
    from rstools.trackmap.engine import night_stands
    put = {(n.next_unit or n.unit): n.plat for n in night_stands(xml, ["BRGHTN"], 0) if n.plat}
    assert all(s.plat == put[s.unit] for s in tue if s.unit in put)
    assert night


def test_the_list_names_numbered_roads_and_a_picked_train_stays_picked(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import Road
    from rstools.trackmap import window as W
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    try:
        win = W.TrackMapWindow(root)
        page = _sidings_page()
        road = Road(("STRHS", "3"), "CARRIAGE SIDINGS", [(150.0, 236.0), (450.0, 236.0)], number="3", counted=True)
        a = Stand("BI1", "377/4", "STRHS", "3", 0, 4 * 3600, "5A01", "5A02", ("BI1",), 0)
        b = Stand("BI2", "377/4", "STRHS", "3", 3 * 3600, 9 * 3600, "5B01", "5B02", ("BI2",), 0)
        from rstools.trackmap.engine import View
        win.view = View(page, "Streatham Hill", 0, {"STRHS": "Streatham Hill Sidings"}, [a, b],
                        {("STRHS", "3"): road}, {"377/4": 4})
        win.t = 2 * 3600
        win.update()
        win._fit()
        win._pick(0)
        assert win._pick_key == ("BI1", 0)
        text = win.info.get("1.0", "end")
        assert "CARRIAGE SIDINGS road 3" in text and "Selected" in text
        assert any(win.canvas.itemcget(i, "text") == "Rd 3" for i in win.canvas.find_all()
                   if win.canvas.type(i) == "text")             # the counted number drawn at its road
        win._set(3 * 3600 + 60)                                 # BI2 comes in in front: BI1 is still the one picked
        assert win._picked is not None and win._scene.trains[win._picked].stands[0].unit == "BI1"
        win._set(5 * 3600)                                      # BI1 gone: nothing picked
        assert win._picked is None
        win._close()
    finally:
        root.destroy()


def test_a_sidings_name_over_two_lines_does_not_take_a_road_from_it():
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import match_roads
    page = _sidings_page(numbers=False)
    page.labels.append(Label("SIDINGS", 300, 175, 5))            # 'CARRIAGE' / 'SIDINGS': its second line
    roads = match_roads(page, [("STRHS", "6")], {"STRHS": "Streatham Hill Carriage Sidings"}, "Streatham Hill",
                        used={"STRHS": ["1", "2", "3", "4", "5", "6"]})
    assert roads[("STRHS", "6")].pts[0][1] == 170


def test_sidings_named_otherwise_on_the_map_are_still_found(tmp_path, monkeypatch):
    """The XML's 'Streatham Hill Shed' is the map's CARRIAGE SIDINGS (its roads by the map's numbers); a name the
    XML cut short ('Selhurst Depot Field Sidin') is matched in full; the Map names list (Settings > Track map
    names) gives the map's label for any other."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap import mapnames
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import label_for, match_roads
    page = _sidings_page(order=(6, 5, 4, 3, 2, 1))
    y = {n: 280.0 - 22 * i for i, n in enumerate((6, 5, 4, 3, 2, 1))}
    names = {"STRH": "Streatham Hill", "STRHSH": "Streatham Hill Shed"}
    roads = match_roads(page, [("STRHSH", "S3"), ("STRHSH", "S5")], names, "Streatham Hill")
    assert roads[("STRHSH", "S3")].pts[0][1] == y[3] and roads[("STRHSH", "S5")].pts[0][1] == y[5]
    anchor = (100.0, 0.0)
    cut = label_for(("SLHRSTF", "S1"), "Selhurst Depot Field Sidin", "Selhurst",
                    [Label("FIELD SIDINGS", 100, 50), Label("DEPOT", 100, 80)], anchor)
    assert cut is not None and cut.text == "FIELD SIDINGS"
    odd = [Label("THE BANK", 100, 50), Label("WASH ROAD", 100, 90)]
    assert label_for(("LTLHOSH", "S3"), "Littlehampton Outside Shed", "Littlehampton", odd, anchor) is None
    path = mapnames.ensure_user_names()
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("LTLHOSH,The Bank,checked on the map\n")
    assert mapnames.map_label("LTLHOSH", "Littlehampton Outside Shed") == "The Bank"
    got = label_for(("LTLHOSH", "S3"), "Littlehampton Outside Shed", "Littlehampton", odd, anchor,
                    alias=mapnames.map_label("LTLHOSH", ""))
    assert got is not None and got.text == "THE BANK"


def test_the_built_in_map_names_put_gtr_sidings_on_the_roads_the_maps_label(tmp_path, monkeypatch):
    """The maps' own labels (checked against the Sussex and Kent diagrams): Streatham Hill Shed is the UP SIDINGS
    (not a standage table's 'UP SIDINGS' away from any siding), Eastbourne Sidings' roads are 'NO. 3 ROAD' ...,
    Littlehampton's Up Sdgs 1&2 are 'UP SIDING NO. 1' / 'NO. 2' and its Outside Shed 'No. 3 UP SIDING'; sidings
    drawn as one line take every road; a user's copy of the list from 3.42.9 loses its wrong Streatham row."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap import mapnames
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.scene import label_for, match_roads
    assert mapnames.map_label("STRHSH", "Streatham Hill Shed") == "UP SIDINGS"
    assert mapnames.map_label("EBOUSID", "", "S3") == "NO. 3 ROAD"
    assert mapnames.map_label("EBOUSID", "", "") == "NO. ROAD"
    page = _sidings_page(order=(8, 7, 6, 5, 4, 3), title="UP SIDINGS")
    page.labels.append(Label("UP SIDINGS", 520, 40, 4))               # the clear-standage table, nearer the name
    page.labels[0] = Label("STREATHAM HILL", 520, 60, 10)
    y = {n: 280.0 - 22 * i for i, n in enumerate((8, 7, 6, 5, 4, 3))}
    roads = match_roads(page, [("STRHSH", "S4"), ("STRHSH", "S7")], {"STRHSH": "Streatham Hill Shed"},
                        "Streatham Hill")
    assert roads[("STRHSH", "S4")].pts[0][1] == y[4] and roads[("STRHSH", "S7")].pts[0][1] == y[7]
    anchor = (100.0, 0.0)
    east = [Label("NO. 5 ROAD", 100, 50), Label("NO. 6 ROAD CARRIAGE CLEANING SIDING", 100, 70),
            Label("UP CARRIAGE SIDING", 100, 90)]
    for road, want in (("S5", "NO. 5 ROAD"), ("S6", "NO. 6 ROAD CARRIAGE CLEANING SIDING")):
        got = label_for(("EBOUSID", road), "Eastbourne Sidings", "Eastbourne", east, anchor,
                        alias=mapnames.map_label("EBOUSID", "", road))
        assert got is not None and got.text == want
    lit = [Label("No. 3 UP SIDING (12 CARS)", 100, 40), Label("UP SIDING NO. 1 (8 CARS)", 100, 60),
           Label("NO. 1 Shed Road (12 CARS)", 100, 80)]
    for loc, road, want in (("LTLHUPS", "S1", "UP SIDING NO. 1 (8 CARS)"),
                            ("LTLHOSH", "S3", "No. 3 UP SIDING (12 CARS)"),
                            ("LTLHSHD", "S1", "NO. 1 Shed Road (12 CARS)")):
        got = label_for((loc, road), "", "Littlehampton", lit, anchor, alias=mapnames.map_label(loc, "", road))
        assert got is not None and got.text == want, loc
    one = MapPage(0, 842, 595, "Sussex 8", [Track("running", [(0.0, 300.0), (600.0, 300.0)]),
                                           Track("siding", [(150.0, 270.0), (450.0, 270.0)])],
                  [Label("SELHURST", 300, 330, 10), Label("FIELD SIDINGS", 300, 260, 5)])
    keys = [("SLHRSTF", "S1"), ("SLHRSTF", "S3")]
    roads = match_roads(one, keys, {"SLHRSTF": "Selhurst Depot Field Sidin"}, "Selhurst")
    assert all(roads[k].pts[0][1] == 270.0 for k in keys)
    with open(mapnames.user_names_path(), "w", encoding="utf-8") as fh:     # a copy made by 3.42.9
        fh.write("XML location,Map label,Notes\nStreatham Hill Shed,CARRIAGE SIDINGS,old\nLTLHOSH,The Bank,mine\n")
    mapnames.ensure_user_names()
    with open(mapnames.user_names_path(), encoding="utf-8-sig") as fh:
        text = fh.read()
    assert "CARRIAGE SIDINGS,old" not in text and "LTLHOSH,The Bank,mine" in text and "STRHSH,UP SIDINGS" in text
    assert mapnames.map_label("LTLHOSH", "") == "The Bank"           # the user's own row wins


def test_a_road_put_on_its_track_by_hand_stays_there(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap import mapnames
    from rstools.trackmap.scene import match_roads
    page = _sidings_page(numbers=False)
    names = {"STRHDS": "Streatham Hill Down Siding"}
    assert ("STRHDS", "S2") not in match_roads(page, [("STRHDS", "S2")], names, "Streatham Hill", map_name="Test")
    assert mapnames.set_hand("Test", 0, "STRHDS", "S2", (300.0, 215.0), "Streatham Hill Down Siding S2")
    got = match_roads(page, [("STRHDS", "S2")], names, "Streatham Hill", map_name="Test")[("STRHDS", "S2")]
    assert got.hand and got.pts[0][1] == 214.0                 # the road nearest the click
    other = match_roads(page, [("STRHDS", "S2")], names, "Streatham Hill", map_name="Other")
    assert ("STRHDS", "S2") not in other                       # kept for that page of that map only
    with open(mapnames.hand_path(), encoding="utf-8") as fh:
        assert '"road": "S2"' in fh.read()
    assert mapnames.forget_hand("Test", 0, "STRHDS", "S2")
    assert ("STRHDS", "S2") not in match_roads(page, [("STRHDS", "S2")], names, "Streatham Hill", map_name="Test")


def test_a_road_on_the_wrong_track_is_put_right_by_clicking_its_track(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from types import SimpleNamespace
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap.window import TrackMapWindow
    import_map(str(world / "map.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = SimpleNamespace(trackmap_xml="", trackmap_place="", trackmap_show={}, save=lambda: None)
        import rstools.trackmap.window as w
        monkeypatch.setattr(w.messagebox, "showwarning", lambda *a, **k: None)
        win = TrackMapWindow(root)
        win.place_var.set("Brighton")
        win.xml_var.set(str(world / "plan.xml"))
        assert _wait(root, lambda: win.view is not None), win.status.cget("text")
        assert round(win.view.roads[("BRGHTN", "1")].pts[0][1]) == 299
        win.pick_track("BRGHTN", "1", "Brighton 1")
        assert "Click the track" in win.status.cget("text") and win.canvas.cget("cursor") == "crosshair"
        x, y = (600 - win.ox) * win.k, (250 - win.oy) * win.k          # platform 2's track, as if clicked
        win._picked_track(x, y + 400 * win.k)                          # nothing there: asked again
        assert "No track there" in win.status.cget("text") and win._picking is not None
        win._picked_track(x, y)
        assert _wait(root, lambda: win.view is not None and win.view.roads[("BRGHTN", "1")].hand)
        road = win.view.roads[("BRGHTN", "1")]
        assert round(road.pts[0][1]) in (249, 250) and win._picking is None
        win._forget_track("BRGHTN", "1")
        assert _wait(root, lambda: not win.view.roads[("BRGHTN", "1")].hand)
        assert round(win.view.roads[("BRGHTN", "1")].pts[0][1]) == 299
        win._close()
    finally:
        root.destroy()


# --------------------------------------------------------------------------- audit Batch 4b: the PDF reader
def test_join_pieces_speed():
    """A page drawn in 1,000 short pieces beside 300 lines is joined in well under a second (MED-33: the plain search
    took minutes), with the curves still joined on to their lines."""
    import time
    from rstools.trackmap.pdfmap import _join_pieces
    tracks = [{"kind": "running", "pts": [(0.0, i * 12.0), (100.0, i * 12.0)]} for i in range(300)]
    pieces = []
    for i in range(300):                                          # three pieces carrying each line on
        x, y = 100.0, i * 12.0
        for _k in range(3):
            pieces.append({"kind": "running", "pts": [(x, y), (x + 5.0, y + 1.0)]})
            x, y = x + 5.0, y + 1.0
    pieces += [{"kind": "running", "pts": [(300.0 + k, 5000.0 + 7 * k), (303.0 + k, 5004.0 + 7 * k)]}
               for k in range(100)]                               # and loose ones joining nothing
    pieces.reverse()                                              # drawn last piece first: the hardest order
    start = time.perf_counter()
    _join_pieces(tracks, pieces)
    assert time.perf_counter() - start < 1.0
    assert all(t["pts"][-1] == (115.0, i * 12.0 + 3.0) for i, t in enumerate(tracks[:300]))


def test_snap_ends_keeps_parallel_siding():
    """A siding drawn 4 pt beside a running line keeps both its ends (LOW-113), while a crossover stopping 3 pt
    short of the line it leaves is still drawn on to it."""
    from rstools.trackmap.pdfmap import _snap_ends
    tracks = [{"kind": "running", "pts": [(0.0, 100.0), (300.0, 100.0)]},
              {"kind": "siding", "pts": [(50.0, 104.0), (250.0, 104.0)]},          # alongside
              {"kind": "points", "pts": [(100.0, 97.0), (130.0, 70.0)]},           # a crossover, 3 pt short
              {"kind": "running", "pts": [(130.0, 70.0), (300.0, 70.0)]}]
    _snap_ends(tracks)
    assert tracks[1]["pts"] == [(50.0, 104.0), (250.0, 104.0)]
    assert tracks[0]["pts"] == [(0.0, 100.0), (300.0, 100.0)]
    assert tracks[2]["pts"][0] == (100.0, 100.0)


def test_drop_boxes_keeps_siding_loop():
    """A 100 x 40 pt loop of siding strokes, and the siding inside it, is track (LOW-114); a 10 x 8 pt box is the
    signal box symbol and is dropped with the line inside it."""
    from rstools.trackmap.pdfmap import _drop_boxes

    def loop(x, y, w, h):
        corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
        return [{"kind": "siding", "pts": [a, b]} for a, b in zip(corners, corners[1:])]
    tracks = (loop(0, 0, 100, 40) + [{"kind": "siding", "pts": [(10.0, 20.0), (90.0, 20.0)]}]
              + loop(500, 500, 10, 8) + [{"kind": "siding", "pts": [(502.0, 504.0), (508.0, 504.0)]}])
    _drop_boxes(tracks)
    assert len(tracks) == 5 and all(p[0] < 200 for t in tracks for p in t["pts"])


def test_thick_kind_yellow():
    """A strong yellow bar (255, 242, 0) is a 'No TCODS' bar, not a running line (LOW-115); blue and red are still
    running lines."""
    from rstools.trackmap.pdfmap import _thick_kind
    assert _thick_kind((255, 242, 0), 8.0, 300.0) == "pale"
    assert _thick_kind((255, 255, 0), 3.0, 300.0) == "pale"
    assert _thick_kind((66, 48, 146), 3.0, 300.0) == "running"
    assert _thick_kind((230, 30, 30), 3.0, 300.0) == "running"


def test_a_yellow_line_with_nothing_under_it_is_a_running_line(tmp_path):
    """LOW-144: a strip page with a blue running line, a strong-yellow 'No TCODS' bar laid along it, and a line
    drawn in the same yellow on its own (the LNE book's Moorgate branch) keeps the lone yellow line as a running
    line and the bar out; a second yellow bar over the lone yellow line is still a bar. A yellow crossover between
    two lines (touching them only at its ends, the Moorgate platforms') is kept; a yellow outline along two blue
    lines (crossing between them at one end, the EM book's) is not."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    from rstools.trackmap.pdfmap import page_from_dict, read_page_layout
    path = str(tmp_path / "yellow.pdf")
    blue, yellow = Color(66 / 255, 48 / 255, 146 / 255), Color(246 / 255, 225 / 255, 17 / 255)
    bar = Color(1, 242 / 255, 0)
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setLineWidth(4)
    c.setStrokeColor(blue)
    c.line(100, 400, 700, 400)                                  # a running line (y 195 as shown)
    c.line(100, 500, 700, 500)                                  # two lines the outline runs along (y 95 and 65)
    c.line(100, 530, 700, 530)
    c.setStrokeColor(yellow)
    c.line(100, 200, 700, 200)                                  # a running line drawn in yellow, nothing under it
    c.line(100, 100, 700, 100)                                  # two yellow lines (y 495 and 465) ...
    c.line(100, 130, 700, 130)
    c.line(300, 100, 340, 130)                                  # ... and a yellow crossover between them
    c.setLineWidth(8)
    c.setStrokeColor(bar)
    c.line(250, 400, 450, 400)                                  # a No TCODS bar over the blue line
    c.line(300, 200, 500, 200)                                  # and one over the yellow line
    c.setLineWidth(2)
    p = c.beginPath()                                           # an outline along both lines, crossing at one end
    p.moveTo(150, 500)
    p.lineTo(650, 500)
    p.lineTo(660, 530)
    p.lineTo(150, 530)
    c.drawPath(p, stroke=1, fill=0)
    c.showPage()
    c.save()
    page = page_from_dict(read_page_layout(path, 0))
    roads = [t for t in page.tracks if t.kind == "running"]

    def at(y):
        return sorted(round(t.length) for t in roads if all(abs(q[1] - y) < 1 for q in t.pts))
    assert at(195) == [600]                                     # the blue line, not the bar
    assert at(395) == [600]                                     # the lone yellow line, not the bar over it
    assert at(495) == [600] and at(465) == [600]
    assert any(abs(t.length - 50) < 1 for t in roads)           # the crossover
    assert at(95) == [600] and at(65) == [600]                  # the outline's two lines only
    assert not [t for t in roads if t.length > 900], [round(t.length) for t in roads]     # not the outline


def test_kept_map_format_is_read_from_its_note_and_few_maps_stay_in_memory(world, monkeypatch):
    """Opening the window reads each kept map's format from the small note beside it, not the whole map (LOW-116),
    only a few maps are kept in memory, and a map unpacking past TRACKMAP_MAX_BYTES is refused (IMP-33)."""
    import gzip
    import shutil
    from rstools import limits
    from rstools.trackmap import pdfmap
    name = pdfmap.import_map(str(world / "map.pdf"))
    kept = os.path.join(pdfmap.store_dir(), name + ".json.gz")
    assert os.path.isfile(kept[:-len(".json.gz")] + ".info.json")
    pdfmap._LOADED.clear()
    reads = []
    real = pdfmap._read_capped
    monkeypatch.setattr(pdfmap, "_read_capped", lambda p: reads.append(p) or real(p))
    assert pdfmap.outdated_maps() == [] and reads == []
    for i in range(pdfmap.KEEP_LOADED + 3):
        shutil.copy(kept, os.path.join(pdfmap.store_dir(), f"copy {i}.json.gz"))
        pdfmap.load_map(f"copy {i}")
    assert len(pdfmap._LOADED) == pdfmap.KEEP_LOADED
    with gzip.open(kept, "rb") as fh:
        size = len(fh.read())
    monkeypatch.setattr(limits, "_cache", dict(limits.DEFAULTS, TRACKMAP_MAX_BYTES=size - 1))
    pdfmap._LOADED.clear()
    with pytest.raises(pdfmap.TrackMapError, match="'Saved track map \\(unpacked\\)' in Settings > File limits"):
        pdfmap.load_map(name)


def test_refresh_outdated_carries_on_and_remembers_failures(world, monkeypatch):
    """A kept map whose PDF fails to be read again (an OSError included) doesn't stop the others being read, and
    isn't read again at the next window open while its PDF is unchanged (LOW-118)."""
    import gzip
    import json
    import shutil
    from rstools.trackmap import engine, pdfmap
    shutil.copy(world / "map.pdf", world / "other.pdf")
    names = [pdfmap.import_map(str(world / "map.pdf")), pdfmap.import_map(str(world / "other.pdf"))]
    for i, name in enumerate(names):
        kept = os.path.join(pdfmap.store_dir(), name + ".json.gz")
        with gzip.open(kept, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        with gzip.open(kept, "wt", encoding="utf-8") as fh:
            json.dump(dict(data, format=1), fh)
        os.utime(kept, (10 + i, 10 + i))
    real = pdfmap.import_map
    tried = []

    def flaky(path, log=lambda m: None, progress=None):
        tried.append(os.path.basename(path))
        if path.endswith("map.pdf"):
            raise PermissionError("locked")
        return real(path, log, progress)
    monkeypatch.setattr(pdfmap, "import_map", flaky)
    assert engine.refresh_outdated() == ([names[1]], [names[0]])
    assert sorted(tried) == ["map.pdf", "other.pdf"]
    assert engine.can_refresh() == []                             # the failing PDF is not tried again...
    tried.clear()
    assert engine.refresh_outdated() == ([], [names[0]]) and tried == []
    os.utime(world / "map.pdf", (99, 99))                         # ...until it changes
    assert [n for n, _s in engine.can_refresh()] == [names[0]]


# --------------------------------------------------------------------------- audit Batch 4b: names, network, window
def test_mapnames_user_rows(world):
    """A built-in row deleted from the user's copy, or given the label '-', stays off; an unquoted comma in the Notes
    survives an upgrade; a cp1252 copy keeps its rows; a malformed matches file gives no matches (LOW-120 ...
    LOW-122)."""
    import csv
    import json
    from rstools.trackmap import mapnames as M
    path = M.ensure_user_names()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert {"strhsh", "strhds"} <= set(M.names())
    rows = [r for r in rows if r["XML location"] != "STRHSH"]                 # deleted by the user
    for r in rows:
        if r["XML location"] == "STRHDS":
            r["Map label"] = M.OFF                                           # switched off
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, M.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    M.ensure_user_names()                                                     # (as Settings opens the list)
    table = M.names()
    assert "strhsh" not in table and "strhds" not in table
    with open(path, encoding="utf-8-sig") as fh:
        assert "STRHSH" not in fh.read()
    with open(path, "a", encoding="utf-8-sig", newline="") as fh:
        fh.write("MYSDG,MY SIDINGS,first, second\r\n")                        # a comma typed without quotes
    os.remove(M.seen_path())                                                  # (as a copy from an older version)
    M.ensure_user_names()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        mine = [r for r in csv.DictReader(fh) if r["XML location"] == "MYSDG"]
    assert mine and mine[0]["Notes"] == "first, second"
    with open(path, "w", encoding="cp1252", newline="") as fh:
        fh.write("XML location,Map label,Notes\r\nCAFE,CAF\xc9 ROAD,caf\xe9\r\n")
    M._CACHE.clear()
    M.ensure_user_names()
    assert M.names().get("cafe") == "CAF\xc9 ROAD"
    for bad in ({"matches": 5}, [1, 2], {"matches": "x"}):
        with open(M.hand_path(), "w", encoding="utf-8") as fh:
            json.dump(bad, fh)
        M._CACHE.clear()
        assert M.hand_matches("map", 0) == {}


def test_track_network_skips_bad_points_and_keeps_its_page():
    """inf / nan points are left out and a line running far off the page is cut back, so the network is made at once
    (LOW-124); a cached network is only used for its own page (LOW-125); a way round far longer than the gap is not
    searched to the end (IMP-34)."""
    import time
    from rstools.trackmap.pdfmap import MapPage, Track
    from rstools.trackmap.running import TrackGraph, graph_of
    page = MapPage(0, 800.0, 600.0, tracks=[Track("running", [(0.0, 100.0), (float("inf"), 100.0), (400.0, 100.0)]),
                                            Track("running", [(0.0, 200.0), (float("nan"), float("nan"))]),
                                            Track("running", [(10.0, 10.0), (30000.0, 30000.0)])])
    start = time.perf_counter()
    g = TrackGraph(page)
    assert time.perf_counter() - start < 0.5
    assert all(-60 <= x <= 860 and -60 <= y <= 660 for x, y in g.nodes)
    other = MapPage(0, 800.0, 600.0, tracks=[Track("running", [(0.0, 300.0), (400.0, 300.0)])])
    cache = {id(other): (page, g)}                                            # another page that had the same id
    assert graph_of(other, cache) is not g and graph_of(other, cache) is graph_of(other, cache)
    loop = MapPage(0, 800.0, 600.0, tracks=[Track("running", [(0.0, 0.0), (0.0, 450.0), (50.0, 500.0), (450.0, 500.0),
                                                              (500.0, 450.0), (500.0, 50.0), (450.0, 0.0),
                                                              (10.0, 0.0)])])   # (a loop: its corners drawn cut,
    #                                                                             not square like a frame's)
    lg = TrackGraph(loop)
    assert lg._search((0.0, 0.0), (10.0, 0.0), longest=200.0) == []
    assert lg.path((0.0, 0.0), (10.0, 0.0)) == [(0.0, 0.0), (10.0, 0.0)]       # straight across instead
    assert lg._search((0.0, 0.0), (450.0, 500.0))[-1] == (450.0, 500.0)


def _window(root, monkeypatch):
    from rstools.trackmap import window as W
    monkeypatch.setattr(W.TrackMapWindow, "_check_outdated", lambda self: None)
    return W.TrackMapWindow(root)


def test_trackmap_playback_and_midnight(world, monkeypatch):
    """Pause then Play within 100 ms never runs two play loops (LOW-117); a page change cancels 'Pick its track'
    (LOW-123); Space and the arrows on a focused button are the button's (LOW-47); nothing is left to run once the
    window closes (LOW-49)."""
    import time
    import types
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = _window(root, monkeypatch)
        for quiet in ("_report", "_fit", "_draw", "_draw_units"):
            monkeypatch.setattr(win, quiet, lambda *a, **k: None)              # (a stand-in page: nothing drawn)
        win.view = types.SimpleNamespace(night=False, map_name="map", page=types.SimpleNamespace(index=0))
        steps = []
        monkeypatch.setattr(win, "_set", lambda t, part=0.0: (steps.append(t), setattr(win, "t", t)))
        win._toggle_play()
        win._toggle_play()
        win._toggle_play()                                                    # Pause and Play again at once
        start = time.monotonic()        # one play loop: a picture every PLAY_MS[0] ms at most, so in 0.6 s no
        while time.monotonic() < start + 0.6:                           # more than 0.6 / 0.04 + 2 of them (two
            root.update()                                               # loops at once would be twice that); at
            time.sleep(0.005)                                           # least a few however busy the PC
        from rstools.trackmap.window import PLAY_MS
        assert 3 <= len(steps) <= 0.6 * 1000 / PLAY_MS[0] + 2, steps
        win._toggle_play()
        win.pick_track("BRGHTN", "1", "Brighton P1")
        assert win._picking is not None
        win._show()                                                           # (another page or place asked for)
        assert win._picking is None and win.canvas.cget("cursor") == ""
        btn = tk.Button(win)
        assert win._typing(types.SimpleNamespace(widget=btn))
        assert not win._typing(types.SimpleNamespace(widget=win.canvas))
        win.after(5000, lambda: None)
        jobs = set(win._jobs)
        assert jobs
        win._close()
        assert not jobs & set(root.tk.splitlist(root.tk.call("after", "info")))
    finally:
        root.destroy()


def test_trackmap_coverage_folder_and_stale_places(world, monkeypatch):
    """The coverage workbook is saved to the folder chosen (LOW-45); an answer for an XML or day since changed is
    dropped, and a failed places read leaves the Coverage button as it was (LOW-48)."""
    import types
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.pdfmap import import_map
    from rstools.trackmap import window as W
    import_map(str(world / "map.pdf"))
    out = world / "chosen"
    out.mkdir()
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.opts = types.SimpleNamespace(output_dir=str(out), trackmap_xml="", trackmap_place="", save=lambda: None)
        win = _window(root, monkeypatch)
        warned = []
        monkeypatch.setattr(W.messagebox, "showwarning", lambda *a, **k: warned.append(a))
        win.xml_var.set(str(world / "plan.xml"))
        # the places read the XML starts ends first: its status line ('2 places where units stand...') would
        # otherwise replace 'Saved:' when it ends after the coverage (seen with the tests run in parallel)
        assert _wait(root, lambda: win._places_req > 0 and bool(win._places))
        win._coverage()
        assert _wait(root, lambda: "Saved:" in win.status.cget("text"))
        assert os.listdir(out) and win.status.cget("text").split("Saved: ")[1].startswith(str(out))
        before = list(win._places)
        win._handle("places", (win._places_req - 1, [("Somewhere Else", 3)], False, []), "")
        assert win._places == before                                          # an older read: dropped
        win.cover_btn.state(["disabled"])
        win._handle("places", (win._places_req,), "The XML could not be read.")
        assert win.cover_btn.instate(["disabled"]) and warned
        win._close()
    finally:
        root.destroy()


def test_help_failures_are_logged_once(world):
    """A help that fails (the fleet data, the TIPLOC list) is in the error log once a session, not silent and not
    once per train (IMP-32)."""
    from rstools import errorlog
    errorlog._NOTED.clear()
    for _ in range(3):
        errorlog.note_once("Track map operator: the fleet data could not be read", ValueError("bad fleet.csv"))
    assert errorlog.read().count("the fleet data could not be read") == 1


def test_the_window_asks_before_reading_older_maps_again(world, monkeypatch):
    """Maps an older version read are read again from their PDF only when the user says yes (IMP-35)."""
    import gzip
    import json
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap import engine, pdfmap
    from rstools.trackmap import window as W
    name = pdfmap.import_map(str(world / "map.pdf"))
    kept = os.path.join(pdfmap.store_dir(), name + ".json.gz")
    with gzip.open(kept, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    with gzip.open(kept, "wt", encoding="utf-8") as fh:
        json.dump(dict(data, format=1), fh)
    asked, read = [], []
    monkeypatch.setattr(W.messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    monkeypatch.setattr(engine, "refresh_outdated", lambda names=None: read.append(names) or ([], []))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = W.TrackMapWindow(root)
        assert _wait(root, lambda: bool(asked))
        assert name in asked[0][1] and read == [] and win._outdated == [name]
        win._close()
    finally:
        root.destroy()


def test_a_book_titles_its_pages_with_its_own_name():
    """LOW-145: a page's title is its largest 'Name N' label of 10 pt or more; failing that, a 'Name N' label of any
    size naming the book itself (the first word of its PDF's name): the Wessex book's titles are about 9 pt, the size
    of its place names, so 'Ashford WS 1' or 'Panel 10' (9 pt in the Kent book) must not become a title."""
    from rstools.trackmap.pdfmap import page_title
    wessex = [("WATERLOO", 9.0), ("Wessex 73", 9.6), ("Up Siding 2", 4.1)]
    assert page_title(wessex, r"C:\maps\Wessex Track Diagrams - November 2020.pdf") == "Wessex 73"
    assert page_title(wessex, "Track book.pdf") == ""              # another name: the 10 pt rule only
    kent = [("Kent 6 & 27", 12.0), ("Ashford WS 1", 9.0), ("Panel 10", 9.0)]
    assert page_title(kent, "Kent Track Diagrams November 2024.pdf") == ""
    assert page_title([("Kent 5", 12.0), ("Sussex 9", 14.0), ("Kent 7", 9.0)], "Kent.pdf") == "Sussex 9"


def test_a_map_kept_before_titles_by_name_gets_them_when_read(tmp_path):
    import gzip
    import json
    from rstools.trackmap.pdfmap import load_map, store_dir
    os.makedirs(store_dir(), exist_ok=True)
    page = {"index": 0, "width": 800, "height": 600, "title": "", "tracks": [], "codes": {},
            "labels": [{"text": "Wessex 12", "x": 40, "y": 20, "size": 8.9},
                       {"text": "Up Siding 3", "x": 300, "y": 200, "size": 8.9}]}
    with open(os.path.join(store_dir(), "wessex.json.gz"), "wb") as fh:
        fh.write(gzip.compress(json.dumps({"source": "Wessex Track Diagrams.pdf", "format": 3,
                                           "pages": [page]}).encode()))
    assert load_map("wessex")[0].title == "Wessex 12"


def test_track_map_drawing_does_less_work(world, monkeypatch):
    """IMP-17: a burst of resizes fits the map once, after it stops; the list beside the map is written only when
    what it lists changes (not on every tick of the clock); the time reads '01:10 +1' once it runs past midnight."""
    import time
    import types
    tk = pytest.importorskip("tkinter")
    from rstools.trackmap.engine import clock_day
    assert (clock_day(5 * 3600 + 34 * 60), clock_day(86400 + 70 * 60), clock_day(86400)) == ("05:34", "01:10 +1",
                                                                                            "00:00 +1")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        win = _window(root, monkeypatch)
        fits = []
        monkeypatch.setattr(win, "_fit", lambda keep=False: fits.append(keep))
        root.update()
        fits.clear()
        for w in (300, 320, 340, 360, 380):
            win.canvas.event_generate("<Configure>", width=w, height=200)
        root.update()
        assert fits == []                                            # not once per step of the resize
        end = time.monotonic() + 0.5
        while time.monotonic() < end and not fits:
            root.update()
            time.sleep(0.01)
        assert fits == [True]
        written = []
        real_text = win._text
        monkeypatch.setattr(win, "_text", lambda rows: (written.append(list(rows)), real_text(rows)))
        win.view = types.SimpleNamespace(night=False, locations={}, place="Brighton", roads={}, cars={})
        sc = types.SimpleNamespace(trains=[], counts=[], unplaced={}, warnings=[])
        for t in (8 * 3600, 8 * 3600 + 60, 8 * 3600 + 120):
            win.t = t
            win._list(sc)
        assert len(written) == 1                                     # the same list: written once
        assert win.side_head.cget("text") == "At Brighton at 08:02"   # (the time beside it still moves on)
        win.t = 86400 + 600
        win._list(sc)
        assert len(written) == 1 and win.side_head.cget("text") == "At Brighton at 00:10 +1"
        sc.warnings = ["Something to say."]
        win._list(sc)
        assert len(written) == 2                                     # something new: written again
        win._close()
    finally:
        root.destroy()


def test_same_lines_index_matches_the_plain_search():
    """IMP-17: the grid lookup for a line drawn twice gives exactly the plain search's answer, much faster."""
    import random
    import time
    from rstools.trackmap.pdfmap import _SameLines, _same_line
    rnd = random.Random(3)
    tracks: list = []
    same = _SameLines(tracks)
    for _ in range(3000):
        kind = rnd.choice(("running", "siding"))
        x, y = rnd.uniform(0, 400), rnd.uniform(0, 300)
        pts = [(x, y), (x + rnd.uniform(-60, 60), y + rnd.uniform(-60, 60))]
        if tracks and rnd.random() < 0.3:                         # near an existing track's ends, either way round
            t = rnd.choice(tracks)
            a, b = t["pts"][0], t["pts"][-1]
            jit = lambda p: (p[0] + rnd.uniform(-3, 3), p[1] + rnd.uniform(-3, 3))   # noqa: E731
            pts = [jit(b), jit(a)] if rnd.random() < 0.5 else [jit(a), jit(b)]
            kind = t["kind"] if rnd.random() < 0.8 else kind
        plain = any(t["kind"] == kind and _same_line(t["pts"], pts) for t in tracks)
        assert same.has(kind, pts) == plain
        if not plain:
            tracks.append({"kind": kind, "pts": pts})
    lines = [{"kind": "running", "pts": [(i * 0.5, 0.0), (i * 0.5, 50.0)]} for i in range(20000)]
    start = time.perf_counter()
    grid = _SameLines(lines)
    assert all(grid.has("running", [(i * 0.5 + 7.0, 0.0), (i * 0.5 + 7.0, 50.0)]) for i in range(0, 20000, 50))
    assert time.perf_counter() - start < 5.0                          # (the plain search: 8 million comparisons)


def test_a_track_map_pdf_is_opened_once_and_the_lengths_file_is_size_checked(world, monkeypatch):
    """IMP-17: reading a whole book opens its PDF once, not once a page; the kept TPR lengths file is never unpacked
    past TRACKMAP_MAX_BYTES (it is then read as empty)."""
    import gzip
    import json
    import pypdfium2 as pdfium
    from rstools import limits
    from rstools.trackmap import lengths
    from rstools.trackmap.pdfmap import _read_all
    from reportlab.pdfgen import canvas
    path = str(world / "three.pdf")
    c = canvas.Canvas(path, pagesize=(400, 300))
    for _ in range(3):
        c.setLineWidth(2)
        c.line(20, 100, 380, 100)
        c.showPage()
    c.save()
    opened = []
    real = pdfium.PdfDocument

    class Counting(real):                                          # type: ignore[misc, valid-type]
        def __init__(self, *a, **k):
            opened.append(a[0])
            super().__init__(*a, **k)
    monkeypatch.setattr(pdfium, "PdfDocument", Counting)
    assert len(_read_all(path)) == 3 and opened == [path]
    os.makedirs(os.path.dirname(lengths.store_path()), exist_ok=True)
    with open(lengths.store_path(), "wb") as fh:
        fh.write(gzip.compress(json.dumps({"brighton": {"name": "Brighton", "platforms": {"1": 200.0},
                                                         "berths": {}}}).encode() + b" " * 5000))
    lengths._CACHE.clear()
    assert "brighton" in lengths._load_raw()
    try:
        limits.use({**limits.current(), "TRACKMAP_MAX_BYTES": 1000})
        assert lengths._load_raw() == {}
    finally:
        limits.reload()
        lengths._CACHE.clear()


# TEST-43: the track diagram reader's page limit and the folder the maps are kept in ---------------------------------

def _kept_files():
    from rstools.trackmap.pdfmap import store_dir
    try:
        return sorted(os.listdir(store_dir()))
    except FileNotFoundError:
        return []


def _set_page_limit(pages):
    """PDF_MAX_PAGES in limits.json in the data folder: the helper process that reads the PDF reads it there."""
    import json
    from rstools import limits
    from rstools.branding import settings_dir
    os.makedirs(settings_dir(), exist_ok=True)
    Path(settings_dir(), limits.FILE_NAME).write_text(json.dumps({"PDF_MAX_PAGES": pages}), encoding="utf-8")
    limits.reload()


def test_a_book_at_the_page_limit_is_read_and_one_over_it_is_refused_keeping_nothing(world, monkeypatch):
    """A book with exactly PDF_MAX_PAGES pages is read whole; one page more is refused, naming the file, its page
    count and the setting, before any page is read; nothing is kept and a map kept earlier is left as it was."""
    from rstools import limits
    from rstools.branding import settings_dir
    from rstools.trackmap import engine, pdfmap
    from rstools.trackmap.pdfmap import TrackMapError, import_map, load_map, store_dir
    book = str(world / "Book.pdf")
    make_map(book, pages=3)
    try:
        _set_page_limit(3)
        name = import_map(book)
        assert [p.title for p in load_map(name)] == ["Test 25", "Test 26", "Test 27"]
        kept = Path(store_dir(), name + ".json.gz")
        before, files = kept.read_bytes(), _kept_files()
        _set_page_limit(2)
        for add in (import_map, engine.add_pdf):                  # read in the helper process, as the app does
            with pytest.raises(TrackMapError) as err:
                add(book)
            msg = str(err.value)
            assert "Book.pdf" in msg and "3 pages" in msg and "'PDF pages' in Settings > File limits" in msg, msg
        assert _kept_files() == files and kept.read_bytes() == before      # nothing new, the earlier map unchanged
        assert [p.title for p in load_map(name)] == ["Test 25", "Test 26", "Test 27"]
        read = []                                                   # the reader itself, here: no page is read
        monkeypatch.setattr(pdfmap, "read_page_layout", lambda *a: read.append(a[1]))
        with pytest.raises(limits.TooLargeError):
            pdfmap._read_all(book)
        assert read == []
    finally:
        Path(settings_dir(), limits.FILE_NAME).unlink(missing_ok=True)
        limits.reload()


def test_maps_are_kept_in_the_data_folder_under_a_safe_name(world):
    """A map is kept in the data folder's 'trackmaps' folder (never beside the PDF), under the PDF's name made safe
    for a file name and cut to 80 characters, with no temporary file left behind. Reading the same PDF again
    replaces the kept map, and the map shown is the new one."""
    from rstools.branding import settings_dir
    from rstools.trackmap.pdfmap import import_map, load_map, store_dir, stored_maps
    assert os.path.dirname(store_dir()) == settings_dir() and os.path.basename(store_dir()) == "trackmaps"
    long = "Wessex track diagrams " + "x" * 100
    make_map(str(world / f"{long}.pdf"))
    name = import_map(str(world / f"{long}.pdf"))
    assert name == long[:80] and stored_maps() == [name]
    assert _kept_files() == [name + ".info.json", name + ".json.gz"]       # no temporary file left
    make_map(str(world / "Book.pdf"))
    first = load_map(import_map(str(world / "Book.pdf")))
    assert len(first) == 1
    make_map(str(world / "Book.pdf"), pages=2)                              # a new issue of the same book
    assert import_map(str(world / "Book.pdf")) == "Book" and len(load_map("Book")) == 2
    assert sorted(os.listdir(world)) == ["Book.pdf", f"{long}.pdf", "appdata", "map.pdf", "plan.xml"]


def test_a_data_folder_that_cannot_be_written_is_reported_and_nothing_is_kept(world):
    """When the maps folder cannot be made (a file is in its place) the reader says the data folder could not be
    written, and leaves that file alone."""
    from rstools.trackmap.pdfmap import TrackMapError, import_map, store_dir
    os.makedirs(os.path.dirname(store_dir()), exist_ok=True)
    Path(store_dir()).write_bytes(b"not a folder")
    with pytest.raises(TrackMapError, match="settings folder could not be written"):
        import_map(str(world / "map.pdf"))
    assert Path(store_dir()).read_bytes() == b"not a folder"
    assert sorted(os.listdir(world)) == ["appdata", "map.pdf", "plan.xml"]


def test_the_day_shown_is_today_or_the_next_day_with_diagrams(tmp_path):
    """(busiest) is gone: the map opens on today, moved on to the next day the XML has unit diagrams for (an XML
    exported without its Saturday diagrams opens on Sunday on a Saturday). A day the user picks is kept."""
    import test_berthing as tb
    from rstools.trackmap.engine import day_to_show
    from rstools.trackmap.window import TrackMapWindow
    moves = [("HOVE", "01:50:00", "BRGHTN", "02:02:00", "5H73BV", "1", [])]
    weekdays = tb.diagram("BI1", "387/3", moves, "Berth", days=tb.WEEKDAYS)       # Monday to Friday only
    path = tmp_path / "plan.xml"
    path.write_text(tb.xml([tb.train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", "02:02:00", "", "1")])],
                           [weekdays]))
    xml = str(path)
    assert day_to_show(xml, 2) == 2                         # Wednesday: it has diagrams
    assert day_to_show(xml, 5) == 0 and day_to_show(xml, 6) == 0    # Saturday, Sunday: on to Monday
    assert TrackMapWindow._day(xml, "Saturday") == 5        # picked by the user: kept
    assert TrackMapWindow._day(xml, "Saturday", chosen=False) == 0


def test_a_book_read_a_few_pages_at_a_time_is_the_same_and_shows_progress(world):
    """Reading a book in parts (for the progress bar) gives the same layout as reading it in one go."""
    import gzip
    import json
    from rstools.trackmap import pdfmap
    book = str(world / "book.pdf")
    make_map(book, pages=pdfmap.PAGE_CHUNK * 2 + 1)             # three parts, the last of one page
    name = pdfmap.import_map(book)
    path = os.path.join(pdfmap.store_dir(), name + ".json.gz")
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        whole = json.load(fh)["pages"]
    seen = []
    assert pdfmap.import_map(book, progress=seen.append) == name
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        parts = json.load(fh)["pages"]
    assert parts == whole and len(parts) == pdfmap.PAGE_CHUNK * 2 + 1
    assert seen == sorted(seen) and len(seen) == 4 and seen[-1] == 1.0         # (its labels first, then 3 parts)



def test_a_page_drawn_twice_in_its_book_is_read_once(tmp_path):
    """The East Midlands book draws its pages a second time with each track circuit numbered: the copy (found by its
    names written at the same places) is not read, and the map notes which page it was a copy of; the plainer copy
    is the one read. A page sharing a few names with another is still read."""
    import gzip
    import json

    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    from rstools.trackmap import pdfmap
    names = [f"Signal {k}" for k in range(12)]
    path = str(tmp_path / "Strip book.pdf")
    c = canvas.Canvas(path, pagesize=(842, 595))
    for page in ("plain", "other", "circuits"):
        c.setStrokeColor(Color(109 / 255, 110 / 255, 112 / 255))
        c.setLineWidth(1.0)
        for y in (200, 230, 260, 290):
            c.line(40, y, 800, y)
        c.setFont("Helvetica", 6)
        shown = names if page != "other" else names[:3] + [f"Elsewhere {k}" for k in range(12)]
        for k, t in enumerate(shown):
            c.drawString(60 + 55 * k, 320 + 9 * (k % 4), t)
        if page == "circuits":
            for k in range(14):
                c.drawString(70 + 50 * k, 150, f"{600 + k}")
        c.showPage()
    c.save()
    name = pdfmap.import_map(path, progress=lambda _f: None)
    with gzip.open(os.path.join(pdfmap.store_dir(), name + ".json.gz"), "rt", encoding="utf-8") as fh:
        pages = json.load(fh)["pages"]
    assert [p["index"] for p in pages] == [0, 1] and pages[0][pdfmap.COPIES] == {"2": 0}
    name = pdfmap.import_map(path)                              # (read in one go: the same)
    assert [p.index for p in pdfmap.load_map(name)] == [0, 1]

def test_regenerate_reads_every_map_again_and_names_a_moved_pdf(world):
    from rstools.trackmap import engine, pdfmap
    first = pdfmap.import_map(str(world / "map.pdf"))
    make_map(str(world / "other.pdf"))
    second = pdfmap.import_map(str(world / "other.pdf"))
    os.replace(world / "other.pdf", world / "moved.pdf")           # its PDF is no longer where it was
    seen = []
    done, missing, failed = engine.regenerate_maps(lambda f, m: seen.append((f, m)))
    assert done == [first] and missing == [second] and failed == []
    assert seen[0][1].startswith(f"Reading {first} again") and seen[-1] == (1.0, "Done")
    assert [f for f, _m in seen] == sorted(f for f, _m in seen)


def test_the_window_regenerates_the_maps_with_a_progress_bar(world, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import rstools.trackmap.window as w
    from rstools.trackmap.pdfmap import import_map
    import_map(str(world / "map.pdf"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        monkeypatch.setattr(w.messagebox, "askyesno", lambda *a, **k: True)
        win = w.TrackMapWindow(root)
        win._ask_regenerate()
        assert win.regen_btn.instate(["disabled"]) and win.regen_bar.winfo_manager()
        assert wait_until(root, lambda: "read again" in win.status.cget("text"), 60), win.status.cget("text")
        assert win.status.cget("text").startswith("1 track map read again.")
        assert win.regen_btn.instate(["!disabled"]) and not win.regen_bar.winfo_manager()
        win._close()
    finally:
        root.destroy()


def test_a_station_with_no_platform_given_is_placed_only_where_that_is_clear():
    """A unit at 'Uckfield' with no platform: on its one platform, or beside its name where the page draws no
    platform there; never guessed among several platforms."""
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.scene import label_for
    name = Label("UCKFIELD", 750, 185, 9)
    key = ("UCKFILD", "")
    assert label_for(key, "Uckfield", "Uckfield", [name], (750, 185)) is name
    one = Label("Plat 1", 760, 200, 7)
    assert label_for(key, "Uckfield", "Uckfield", [name, one], (750, 185)) is one
    two = [name, one, Label("Plat 2", 760, 170, 7)]
    assert label_for(key, "Uckfield", "Uckfield", two, (750, 185)) is None
    assert label_for(key, "Uckfield", "Uckfield", [name], None) is None        # a page not naming it


def test_every_train_on_its_way_over_the_page_is_drawn_moving():
    """With Trains between stations ticked, every train running over the page is drawn on its way, not only the
    one followed; a train standing at the place (drawn by its units), one stopped at a station, the followed one
    (drawn as picked) and every train during a comparison are not drawn again as others."""
    from types import SimpleNamespace as NS
    from rstools.trackmap.follow import runs

    def route(code):
        return NS(train=code + "XX", headcode=code, fleets=["377/4"], units=[])
    moving = {"1A01XX": True, "1A02XX": True, "1A03XX": False, "1A04XX": True, "1A05XX": True}
    others = [route(c) for c in ("1A01", "1A02", "1A03", "1A04")]

    def locate(r, _linger):
        return NS(moving=moving[r.train], to="Victoria", frm="Brighton", body=[(0, 0), (1, 1)], front=(1, 1))
    standing = {"1A02XX"}
    got = runs(None, route("1A04"), False, False, True, False, locate, lambda t: t in standing, "#000", "#F00",
               others=others)
    assert [(lines[0], style) for _r, style, lines, _c in got] == [("1A04", "run"), ("1A01", "other")]
    assert runs(None, None, False, False, False, False, locate, lambda t: False, "#000", "#F00",
                others=others) == []                                    # Trains between stations not ticked
    cmp = NS(a=None, b=route("1A05"), names=["Old", "New"])
    assert all(s != "other" for _r, s, _l, _c in runs(cmp, None, False, False, True, False, locate,
                                                       lambda t: False, "#000", "#F00", others=others))
