"""The Qt window's track map (tpt_qt 0.4): a synthetic track diagram page and plan (tests/test_trackmap.py's world),
shown, played, picked, followed, listed, exported and printed, in the main window and in windows of their own.
Synthetic data only; skipped where PySide6 is not installed."""
import json
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QMessageBox

from cwn_compare.options import Options
from tpt_qt import app as qt_app, shell


def _told(page) -> str:
    """What the map said went wrong (or must be done first): the status line in the warning colour, '' when it is
    not (the map has no message boxes for these)."""
    return page.status.text() if page.status.warn and page.status.isVisibleTo(page) else ""


def _shown(page, qtbot, world):
    page.status.setText("")                                   # (an earlier message gone: this read's own said)
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: page.place.count() > 0 or bool(page.said) or bool(_told(page)), timeout=30000)
    assert not page.said and not _told(page), (page.said, _told(page))
    page.place.setCurrentText("Brighton")
    page.show_place()
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)


def _not_near_midnight(margin: int = 20) -> None:
    """For a test that reads today's date or the time of day once and checks the page against it later (Live's
    timetable, Section 4 for today): within `margin` minutes of midnight the day can change part way through."""
    import time
    now = time.localtime()
    minute = now.tm_hour * 60 + now.tm_min
    if minute < margin or minute >= 24 * 60 - margin:
        pytest.skip(f"reads today's date and time: not run within {margin} minutes of midnight")


def test_a_place_is_found_on_its_best_page_and_its_trains_drawn(page, qtbot, world):
    _shown(page, qtbot, world)
    labels = [page.page_box.itemText(i) for i in range(page.page_box.count())]
    assert any(t.startswith("Test 25 \u2013 BRIGHTON: ") and t.endswith("here (map)") for t in labels)
    assert any(t.endswith("(second)") for t in labels)
    assert page.window_.opts.trackmap_place == "Brighton"
    page.set_time(3 * 3600)
    assert page.scene is not None and page.scene.trains
    polys, boxes, _dots, words = page.map.overlay._items[:4]
    assert polys and boxes and words                         # bars, label boxes and their text
    assert page.map.lines.triangle_count() > 0               # the track
    assert "At Brighton at" in page.side_head.text()
    assert page.table.rowCount() == len(page.scene.trains)
    assert page.minimap.image is not None and page.minimap.isVisible()


def test_play_step_and_real_time_move_the_day(page, qtbot, world):
    _shown(page, qtbot, world)
    page.set_time(2 * 3600)
    page.step(1)
    assert page.t > 2 * 3600
    before = page.t
    page.toggle_play()
    qtbot.waitUntil(lambda: page.t > before, timeout=5000)
    page.toggle_play()
    assert not page.playing and not page.play_timer.isActive()
    page.speed.setCurrentText("Real time")
    page.toggle_play()
    start = page.t
    qtbot.waitUntil(lambda: page.t > start, timeout=4000)
    page.toggle_play()


def test_a_train_is_picked_from_the_map_and_the_list(page, qtbot, world):
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    i, pts = page._hit[0]
    x, y = pts[0]
    page._clicked(x, y, __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.MouseButton.LeftButton)
    assert page.picked == i and "Picked" in page.info.toPlainText()
    page._table_picked(0)                                     # the same train from the list: let go
    item = page.table.item(0, 0)
    assert item is not None
    page.filter.setText("zzz-no-such")
    assert all(page.table.isRowHidden(r) for r in range(page.table.rowCount()))


def test_zoom_pan_and_fit(page, qtbot, world):
    _shown(page, qtbot, world)
    k = page.map.scale_
    page.map.animations = False                                     # Windows' animation effects off: at once
    page._zoom_key(1.25)
    assert page.map.scale_ == pytest.approx(k * 1.25) and not page.map.animating()
    page.map.animations = True                                      # eased: there in a few frames, about the centre
    page._zoom_key(1 / 1.25)
    assert page.map.animating()
    qtbot.waitUntil(lambda: not page.map.animating(), timeout=5000)
    assert page.map.scale_ == pytest.approx(k)
    x = page.map.dx
    page.map.pan(40, 0)
    assert page.map.dx == pytest.approx(x + 40)
    page.fit()
    assert page.map.scale_ == pytest.approx(k)


def test_overnight_and_dark_mode(page, qtbot, world):
    _shown(page, qtbot, world)
    page.mode.setCurrentIndex(1)
    page._mode_changed()
    qtbot.waitUntil(lambda: page.view is not None and page.view.night, timeout=30000)
    assert not page.slider.isEnabled()
    page.window_.do("theme", "dark")
    assert page._dark and page.colours()["background"] == "#1E1E1E"
    page.window_.do("theme", "light")


def test_the_map_is_exported_as_a_picture_and_a_pdf_never_over_a_file(page, qtbot, world, monkeypatch):
    _shown(page, qtbot, world)
    first = page.save_picture(str(world / "map picture.png"))
    second = page.save_picture(str(world / "map picture.png"))
    assert first and second and first != second and os.path.getsize(first) > 1000
    pdf = page.save_picture(str(world / "map page.pdf"))
    assert pdf and pdf.endswith(".pdf")
    with open(pdf, "rb") as fh:
        assert fh.read(4) == b"%PDF"
    assert page.minimap.isVisible()
    shown = []
    from tpt_qt.trackmap import scene
    real = scene.grab_scene
    monkeypatch.setattr(scene, "grab_scene", lambda quick: (shown.append(page.minimap.isVisible()), real(quick))[1])
    image = page.picture()
    assert shown == [False] and page.minimap.isVisible()          # the overview corner is left out, then back
    assert not image.isNull() and image.width() >= int(page.quick.width())


def test_a_wheel_turn_eases_and_turns_meanwhile_add_to_it(page, qtbot, world):
    _shown(page, qtbot, world)
    m = page.map
    m.animations = True
    k = m.scale_
    page_point = m.to_page(100, 80)
    m.ease_zoom(m.ZOOM_STEP, 100, 80)
    m.ease_zoom(m.ZOOM_STEP, 100, 80)
    qtbot.waitUntil(lambda: not m.animating(), timeout=5000)
    assert m.scale_ == pytest.approx(k * m.ZOOM_STEP ** 2, rel=1e-3)
    assert m.to_screen(page_point) == pytest.approx((100, 80), abs=0.5)    # the point under the pointer stays


def test_a_flick_coasts_and_slows_to_a_stop_and_a_press_catches_it(page, qtbot, world):
    _shown(page, qtbot, world)
    m = page.map
    m.animations = True
    x = m.dx
    m.flick(m.FLICK_MIN / 2, 0)                                     # too slow to coast
    assert not m.animating()
    m.flick(1500, 0)
    assert m.animating()
    qtbot.waitUntil(lambda: not m.animating(), timeout=5000)
    moved = m.dx - x
    assert 1500 * m.FLICK_FADE * 0.8 < moved < 1500 * m.FLICK_FADE * 1.05
    m.flick(1500, 0)
    m.stop(settle=False)                                            # as a press does
    assert not m.animating()
    m.animations = False
    m.flick(1500, 0)
    assert not m.animating()


def test_the_map_flies_to_a_box_and_lands_on_it(page, qtbot, world):
    """fly_to glides (a Qt animation) to the box with room round it and settles there; with Windows' animation
    effects off it is there at once. A press during the flight lands it at once."""
    from PySide6.QtCore import QRectF
    _shown(page, qtbot, world)
    m = page.map
    settled = []
    m.settled.connect(lambda: settled.append(1))
    box = QRectF(100, 100, 50, 30)
    m.animations = True
    m.fly_to(box)
    assert m.animating()
    qtbot.waitUntil(lambda: not m.animating(), timeout=5000)
    cx, cy = m.to_screen((125, 115))
    assert (cx, cy) == pytest.approx((m.width() / 2, m.height() / 2), abs=1.0) and settled
    m.fit()
    m.fly_to(box)
    m.stop(settle=False)                                            # as a press does: there at once
    assert m.to_screen((125, 115)) == pytest.approx((m.width() / 2, m.height() / 2), abs=1.0)
    m.fit()
    m.animations = False
    m.fly_to(QRectF(300, 200, 0, 0))                                # a point: room round it all the same
    assert not m.animating() and m.to_screen((300, 200)) == pytest.approx((m.width() / 2, m.height() / 2), abs=1.0)


def test_train_overlay_nodes_are_kept_from_frame_to_frame(page, qtbot, world):
    _shown(page, qtbot, world)
    page.toggle_play()
    qtbot.wait(600)  # (fixed wait: frames played while time passes are the test)
    page.toggle_play()
    made = page.map.overlay.nodes_made
    assert made > 0
    for t in range(9 * 3600, 9 * 3600 + 600, 30):                   # ten minutes of the day, frame by frame
        page.set_time(t)
        page.quick.update()
        qtbot.wait(20)                                          # (fixed wait: one frame each step)
    assert page.map.overlay.nodes_made - made <= 4                  # a new colour or text size now and then only


def test_the_overlay_makes_again_only_what_changed(page, qtbot, world, monkeypatch):
    """A Live glide moves the trains' dots alone: the lines and words over the map are not made again for it."""
    from tpt_qt.trackmap import scene
    _shown(page, qtbot, world)
    overlay = page.map.overlay
    made = []
    real = scene.quads
    monkeypatch.setattr(scene, "quads", lambda *a, **k: (made.append(1), real(*a, **k))[1])
    line = ([(10.0, 10.0), (90.0, 40.0)], 3.0, (200, 0, 0))
    words = [(50.0, 50.0, "1A01", 9, (0, 0, 0), True)]

    def frame(dots):
        overlay.set_items([line], [], dots, words)
        with qtbot.waitSignal(page.quick.frameSwapped, timeout=5000):
            page.quick.update()
        qtbot.waitUntil(lambda: not overlay._changed, timeout=5000)
    frame([(20.0, 20.0, 5.0, (0, 120, 0), (255, 255, 255))])
    assert made
    made.clear()
    texts = dict(overlay._texts)
    frame([(25.0, 20.0, 5.0, (0, 120, 0), (255, 255, 255))])       # the dot moved, nothing else
    assert not made and overlay._texts == texts and overlay._items[2][0][0] == 25.0


def test_the_map_speed_check_measures_puts_the_view_back_and_saves_its_report(page, qtbot, world, monkeypatch):
    from tpt_qt.trackmap import speedcheck
    monkeypatch.setattr(speedcheck, "SECONDS", 0.4)
    opened = []
    monkeypatch.setattr(page.window_, "open_outputs", lambda paths, **k: opened.extend(paths))
    page.window_.resize(1000, 740)       # (a small screen: the saved line must not wrap and move the map)
    page.speed_check()                                               # (nothing shown yet: said what to do)
    assert "first" in _told(page) and page._speed is None and not page.said
    _shown(page, qtbot, world)
    view = (page.map.scale_, page.map.dx, page.map.dy)
    page.speed_check()
    assert page._speed is not None
    qtbot.waitUntil(lambda: page._speed is None, timeout=20000)
    assert (page.map.scale_, page.map.dx, page.map.dy) == view and not page.playing
    assert len(opened) == 1 and opened[0].endswith("Map speed check.txt")
    with open(opened[0], encoding="utf-8") as fh:
        text = fh.read()
    for part in ("Playing (", "Dragged (", "Zoomed (", "Drawn by:", "Screen:", "Brighton"):
        assert part in text, part


def test_moving_labels_are_laid_out_once_then_only_moved(page, qtbot, world, monkeypatch):
    """Live's headcodes move every frame: each keeps its text node, only moved; the dots and words under them are
    not made again, and a label no longer shown is freed."""
    import shiboken6

    from tpt_qt.trackmap import scene
    _shown(page, qtbot, world)
    overlay = page.map.overlay
    station = [(50.0, 50.0, "Brighton", 9, (0, 0, 0), False)]
    under = [(40.0, 40.0, 3.0, (0, 0, 0), None)]

    def frame(moving, tags):
        overlay.set_items([], [], under, station, moving=moving, tags=tags)
        with qtbot.waitSignal(page.quick.frameSwapped, timeout=5000):
            page.quick.update()
        qtbot.waitUntil(lambda: not overlay._changed, timeout=5000)
    train = (20.0, 20.0, 5.0, (0, 120, 0), (255, 255, 255), 0.5, (0, 0, 0))
    frame([train], [(30.0, 15.0, "1A01", 9, (0, 0, 0), True), (60.0, 15.0, "1A01", 9, (0, 0, 0), True)])
    first = {k: v for k, v in overlay._tags.items()}
    assert len(first) == 2                                          # (two trains of one headcode: a node each)
    laid = []
    real = overlay._layout
    monkeypatch.setattr(overlay, "_layout", lambda *a: (laid.append(a), real(*a))[1])
    keys = []
    monkeypatch.setattr(scene, "sprite_keys", lambda dots: (keys.append(len(dots)), [
        (round(d[2] * 4) / 4, d[3], d[4], d[6] if len(d) > 6 else None, len(d) > 5 and d[5] is not None)
        for d in dots])[1])
    frame([train[:1] + (22.0,) + train[2:]], [(32.0, 15.0, "1A01", 9, (0, 0, 0), True)])
    assert not laid and keys == [1]                                 # moved: nothing laid out, the dots under kept
    holder, _node = overlay._tags[("1A01", (0, 0, 0), True, 9, overlay.family, 0)]
    assert holder is first[("1A01", (0, 0, 0), True, 9, overlay.family, 0)][0]
    assert holder.matrix().map(QPointF(0, 0)).x() == 32.0
    gone = first[("1A01", (0, 0, 0), True, 9, overlay.family, 1)][1]
    assert not shiboken6.isValid(gone)                              # (the second label's text node freed)


def test_nothing_is_kept_of_the_text_nodes_once_the_maps_scene_has_ended(qtbot):
    """Qt deletes the text nodes its window made when the scene ends, and does not tell PySide: while a layer still
    held them, the next object made at the same address was taken for the old node, which ended a test run now and
    then (seen in 5.0.32 and 5.0.33)."""
    import shiboken6
    from PySide6.QtQuick import QQuickView

    from tpt_qt.trackmap.scene import OverlayLayer, TextLayer

    qt_app.make_app()
    view = QQuickView()
    view.resize(200, 100)
    names, overlay = TextLayer(view.contentItem()), OverlayLayer(view.contentItem())
    names.set_labels([(10.0, 10.0, "Brighton", 9.0, (0, 0, 0))])
    overlay.set_items([], [], [], [(50.0, 50.0, "Hove", 9, (0, 0, 0), False)],
                      tags=[(30.0, 15.0, "1A01", 9, (0, 0, 0), True)])
    view.show()
    qtbot.waitUntil(lambda: bool(names._layouts and overlay._tags and overlay._texts), timeout=10000)
    shiboken6.delete(view)
    assert not names._layouts and not names._holders
    assert not overlay._tags and not overlay._texts and not overlay._groups and not any(overlay._shown)


def test_a_picture_under_the_map_replaced_is_freed_with_its_texture(page, qtbot, world):
    """The node and texture Qt's window makes for the picture under the map (the network's background, the original
    drawing) are not Python's, so Python never frees them: each one replaced was left in memory, a whole picture at
    every repaint of the background. Once off the scene graph they are deleted; hiding and showing the map (Qt
    drops its nodes) leaves nothing freed twice."""
    import shiboken6
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage
    _shown(page, qtbot, world)
    layer = page.map.backdrop

    def picture(colour: str) -> None:
        image = QImage(64, 64, QImage.Format.Format_RGB32)
        image.fill(QColor(colour))
        layer.set_image(image, QRectF(0, 0, 200, 200))
        page.quick.update()
        qtbot.waitUntil(lambda: not layer._dirty, timeout=5000)

    picture("red")
    first = [n for n in layer._keep if n.__class__.__name__.endswith("Node")]
    assert first and shiboken6.isValid(first[0])
    picture("green")
    picture("blue")                                                 # (one change later, off the graph: freed)
    assert not shiboken6.isValid(first[0])
    for _ in range(2):
        page.quick.hide()
        qtbot.wait(50)  # (fixed wait: the hidden map's scene graph lets go of its nodes)
        page.quick.show()
        picture("yellow")
    layer.set_image(None, QRectF())
    page.quick.update()
    qtbot.wait(50)                                              # (fixed wait: the scene graph drops the picture)


def test_a_map_in_its_own_window_moves_back_to_the_main_window(page, qtbot, world):
    from tpt_qt.trackmap import window as W
    win = W.open_window(page.window_, str(world / "plan.xml"), "Brighton")
    qtbot.addWidget(win)
    qtbot.waitExposed(win)
    other = win.page
    assert other.in_window and other.new_window.text() == "Move to the main window"
    assert not page.in_window and page.new_window.text() == "New window"
    qtbot.waitUntil(lambda: other.place.count() > 0, timeout=30000)
    other.show_place()
    qtbot.waitUntil(lambda: other.view is not None, timeout=30000)
    other.set_time(10 * 3600)
    other.map.animations = False
    other._zoom_key(2.0)
    want = other.state()
    other.move_to_main()
    assert win not in W._OPEN
    qtbot.waitUntil(lambda: page.view is not None and page.t == want["t"]
                    and (page.view.map_name, page.view.page.index) == want["page"], timeout=30000)
    assert page.place.currentText() == "Brighton" and page.xml.text() == want["xml"]
    assert page.day.currentIndex() == want["day"] and page.slider.value() == want["t"]
    assert (page.map.scale_, page.map.dx, page.map.dy) == pytest.approx(want["view"])


def test_maps_an_older_version_read_are_offered_to_be_read_again(page, qtbot, world, monkeypatch):
    from rstools.trackmap import engine, pdfmap
    from tpt_qt import workers
    qtbot.wait(400)                       # (the page's own check, 200 ms after it opens, done first: not counted)
    workers.wait()
    qtbot.wait(50)                                              # (fixed wait: the helpers' results reach the page)
    asked, read = [], []
    monkeypatch.setattr(pdfmap, "outdated_maps", lambda: [("map", str(world / "map.pdf")), ("gone", "")])
    monkeypatch.setattr(engine, "can_refresh", lambda: [("map", str(world / "map.pdf"))])
    monkeypatch.setattr(engine, "refresh_outdated", lambda names, progress=None, stop=None: read.append(list(names))
                        or (["map"], ["gone"]))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2])
                                                              or QMessageBox.StandardButton.Yes))
    page._check_outdated()
    qtbot.waitUntil(lambda: bool(read) and "track map read again" in page.status.text(), timeout=10000)
    assert read == [["map"]] and asked and asked[0].endswith("\n\nmap")
    assert page._outdated == ["gone"] and not page.old_note.isHidden()
    assert "Drop these PDFs again: gone" in page.old_note.text()


def test_a_closed_map_asks_nothing(page, qtbot, monkeypatch):
    """A check that ends after the window has closed keeps its result and shows no message box (5.0.88: one opened
    on a closed window)."""
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2])
                                                              or QMessageBox.StandardButton.No))
    page._outdated_ask((["map"], ["gone"]), "")
    assert len(asked) == 1
    page.window().close()
    page._outdated_ask((["map"], ["gone"]), "")
    assert len(asked) == 1 and page._outdated == ["gone"]


def test_maps_open_side_by_side_in_windows_of_their_own(page, qtbot, world):
    from tpt_qt.trackmap import window as W
    win = W.open_window(page.window_, str(world / "plan.xml"), "Brighton")
    qtbot.addWidget(win)
    qtbot.waitExposed(win)
    assert win.page.xml.text() == str(world / "plan.xml") and win in W._OPEN
    win.close()
    assert win not in W._OPEN


def test_files_given_to_the_map_go_where_they_belong(page, qtbot, world):
    page.take_files([str(world / "plan.xml"), str(world / "notes.docx")])
    assert page.xml.text() == str(world / "plan.xml")
    assert "not: notes.docx" in _told(page) and not page.said


def test_the_live_view_methods_are_there():
    from tpt_qt.trackmap.window import MapPage
    for name in ("show_train", "follow_train", "compare_train", "compare_versions", "play_real_time", "take_files",
                 "stop_following"):
        assert callable(getattr(MapPage, name)), name


def test_a_closed_window_leaves_nothing_connected(world, qtbot):
    """A main window closed with its map built: a later change of Windows' colours reaches nothing that is gone."""
    from PySide6.QtCore import QEvent, SIGNAL
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from tpt_qt import theme
    qt_app.make_app()
    hints = QGuiApplication.styleHints()
    signal = SIGNAL("colorSchemeChanged(Qt::ColorScheme)")
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)      # (an earlier test's windows gone first)
    before = hints.receivers(signal)
    w = shell.MainWindow(Options(), save_settings=False)
    w.show()
    w.show_tool("trackmap")
    assert hints.receivers(signal) > before                     # (the window follows Windows' colours)
    w.close()
    w.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    assert hints.receivers(signal) == before                    # nothing gone is still connected
    theme.set_scheme("dark")
    theme.set_scheme("system")
    QApplication.processEvents()


def test_a_graphics_failure_switches_to_software_drawing_once(page, monkeypatch):
    from rstools import errorlog
    from tpt_qt.trackmap import window as W
    assert not W.software_renderer()
    page._graphics_failed(None, "device lost")
    assert W.software_renderer() and "graphics card" in _told(page) and not page.said
    page.status.setText("")
    page._graphics_failed(None, "device lost")
    assert not _told(page)                                     # said once
    assert "device lost" in errorlog.read()


def test_files_dropped_on_the_map_and_its_boxes_reach_the_page(page, qtbot, world):
    """Owner's finding on 0.6: the map is a window of its own inside the page, which took no drops (a file dropped
    on the map was refused). A file dropped on the XML box is handed on to the page by Qt."""
    from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt
    from PySide6.QtGui import QDropEvent
    got = []
    page.take_files = lambda paths, target=None: got.append(list(paths))
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(world / "plan.xml"))])
    page.map.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                                  Qt.KeyboardModifier.NoModifier))
    assert got == [[os.path.normpath(str(world / "plan.xml"))]]
    from PySide6.QtGui import QDragEnterEvent
    from PySide6.QtWidgets import QApplication
    enter = QDragEnterEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
    enter.ignore()
    QApplication.sendEvent(page.xml, enter)                 # on the XML box (as a real drag: enter, then drop)
    assert enter.isAccepted()
    drop = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier)
    drop.ignore()
    QApplication.sendEvent(page.xml, drop)
    assert drop.isAccepted() and len(got) == 2              # handed on to the page by Qt


def test_audit_one_track_map_upkeep_job_at_a_time(page):
    """Audit: Regenerate, Trim and the rest could be started while one was running, from any map."""
    from tpt_qt.trackmap import window as W
    started = []
    W._UPKEEP["busy"] = True
    try:
        page._maps_work("regenerated", "Reading...", lambda p: started.append(1))
        assert "still running" in page.status.text() and not started
        page._fill_maps_menu()
        regen = next(a for a in page.maps_menu.actions() if a.text() == "Read maps again...")
        assert not regen.isEnabled()
    finally:
        W._UPKEEP["busy"] = False


def test_a_track_map_upkeep_job_fills_a_progress_bar_and_stops_between_maps(page, qtbot):
    """Regenerate, Trim and Include all pages again fill a bar beside the status line as they go. Stop lets the map
    being read finish and starts no more; the status says the rest were kept as they were."""
    import threading
    from tpt_qt.trackmap import window as W
    go = threading.Event()
    read: list = []

    def job(progress, stop):
        for name in ("Brighton", "Lewes", "Hastings"):
            if stop():
                break
            progress(0.4 if not read else 0.7, f"Reading {name} again...")
            go.wait(10)
            read.append(name)
        return read, []
    page._maps_work("untrimmed", "Reading the trimmed track maps again...", job)
    try:
        qtbot.waitUntil(lambda: "Brighton" in page.status.text())
        assert page.job.isVisible() and page.job.bar.value() == 400 and page.job.stop.isEnabled()
        page.job.stop.click()
        assert page.maps_q.stopping and not page.q.stopping    # (audit 4: the page's other helpers go on)
        go.set()
        qtbot.waitUntil(lambda: not W._UPKEEP["busy"])
        assert read == ["Brighton"] and not page.job.isVisible()
        assert page.status.text().startswith("Stopped: the maps not yet read are kept as they were.")
        assert not page.maps_q.stopping                    # (the next job starts afresh)
    finally:
        go.set()
        W._UPKEEP["busy"] = False


# ------------------------------------------------------------------------------------------- 4.1: the map upgraded
def test_find_glides_to_a_train_drawn_now_and_picks_it_and_shows_another_place(page, qtbot, world):
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    sc = page.scene
    code = next(s.leaves_as or s.arrived_as for tr in sc.trains for s in tr.stands if s.leaves_as or s.arrived_as)[:4]
    page.map.animations = False
    page._find_suggestions()
    assert code in page._find_words.stringList() and "Brighton" in page._find_words.stringList()
    page.find_on_map(code)
    assert page.picked is not None and code in page.status.text()
    tr = page.scene.trains[page.picked]
    mid = ((tr.a[0] + tr.b[0]) / 2, (tr.a[1] + tr.b[1]) / 2)
    x, y = page.map.to_screen(mid)
    assert abs(x - page.map.width() / 2) < page.map.width() / 4
    assert abs(y - page.map.height() / 2) < page.map.height() / 4
    page.find_on_map("no such place at all")
    assert page.status.text().startswith("No train or location called")


def test_the_side_panel_hides_and_is_remembered_and_full_screen_hides_the_controls(page, qtbot, world, monkeypatch):
    """... and full screen is asked of Qt through its queue, never called from Python: in the app (Qt Quick's
    threaded render loop) a call from Python left the window stopped for good as it left full screen."""
    _shown(page, qtbot, world)
    called = []
    host = page.window()
    for name in ("showFullScreen", "showNormal", "showMaximized"):
        monkeypatch.setattr(host, name, lambda *a, n=name: called.append(n))
    page.side_button.setChecked(False)
    assert not page.side.isVisible() and page.window_.opts.trackmap_side is False
    page.side_button.setChecked(True)
    assert page.side.isVisible() and page.window_.opts.trackmap_side is True
    host = page.window()
    page.fit()
    m = page.map
    before = (m.scale_, m.dx, m.dy)
    page.toggle_full_screen()
    qtbot.waitUntil(lambda: host.isFullScreen(), timeout=5000)
    assert not page.controls.isVisible() and not page.side.isVisible() and not host.rail.isVisible()
    assert not page.header.isVisible()                                          # (the page's title too)
    qtbot.waitUntil(lambda: (m.scale_, m.dx, m.dy) != before, timeout=5000)     # a fitted map is fitted again
    assert m.at_fit()
    assert not host.menuBar().isVisible() and page.slider.isVisible()          # the time bar stays
    page._escape()                                                              # Esc: back as it was
    qtbot.waitUntil(lambda: not host.isFullScreen(), timeout=5000)
    assert page.controls.isVisible() and page.side.isVisible() and host.rail.isVisible() and page.header.isVisible()
    assert called == []                                                         # (never from Python)


def test_the_overview_and_zoom_buttons_move_the_map_and_the_files_fold_away(page, qtbot, world):
    from PySide6.QtCore import QPointF
    _shown(page, qtbot, world)
    m, corner = page.map, page.minimap
    m.animations = False
    assert corner.isVisible() and not page.files_row.isVisible()            # an XML chosen: the files folded away
    page.files_button.setChecked(True)
    assert page.files_row.isVisible()
    k = m.scale_
    corner.zoomIn.emit()
    assert m.scale_ == pytest.approx(k * 1.25)
    corner.zoomOut.emit()
    assert m.scale_ == pytest.approx(k)
    w, h = page._page_size()
    corner.centreOn.emit(w / 4, h / 4)
    assert m.to_screen((w / 4, h / 4)) == pytest.approx((m.width() / 2, m.height() / 2), abs=1.0)
    name, rect = corner._buttons()[0]
    assert name == "zoom_in" and corner._button_at(rect.center()) == "zoom_in"
    assert corner._button_at(QPointF(-5, -5)) == ""
    page.show_ticks["overview"].setChecked(False)                             # Show > Overview off: buttons only
    assert corner.width() < 3 * 32 + 60


def test_the_card_over_a_train_says_what_it_is_and_goes_when_the_pointer_leaves(page, qtbot, world):
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    assert page._hit
    i, pts = page._hit[0]
    x, y = pts[0]
    page._hovered(x, y)
    assert page.card.isVisible() and page.card.rows[0][1] == "title"
    assert any(t.startswith("At ") for t, _k in page.card.rows) and any(t.endswith(" cars") for t, _k in page.card.rows)
    page.map.left.emit()
    assert not page.card.isVisible()


def test_a_label_with_a_coloured_edge_keeps_its_fill_over_the_edge():
    """Box edges are drawn before any fill: a train label with a 2-pixel coloured edge, after another label that
    already used white, drew as a solid block of its edge colour (its headcode hidden) at Victoria in 4.1.0."""
    from tpt_qt.trackmap.scene import _box_points
    white, grey, green = (255, 255, 255), (160, 160, 160), (58, 138, 46)
    keys = list(_box_points([(0, 0, 10, 10, white, grey, 1), (20, 0, 30, 10, white, green, 2)]))
    assert keys == [(0, grey), (0, green), (1, white)]


def test_the_network_shows_the_days_trains_and_opens_a_places_track_diagram(page, qtbot, world):
    """Network (N): the day's trains on a map of the network at the time shown, in place of the track diagram;
    Find and the time work on it; a place double-clicked opens its track diagram, and the side panel comes back."""
    page.network_button.setChecked(True)                      # no XML yet: the railway alone
    assert page.network_shown() and "Attune XML" in page.status.text()
    assert page.network.net.routes == [] and len(page.network.net.places) > 2000
    page.network_button.setChecked(False)
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    assert page.network_shown() and not page.container.isVisible() and not page.side.isVisible()
    assert "BRGHTN" in net.net.places and page.status.text().startswith("Network:")
    page.set_time(3 * 3600)
    assert page.status.text().startswith("Network:") and net.t == pytest.approx(3 * 3600)
    page.step(1)
    assert page.t == 3 * 3600 + 60                             # a minute at a time on the network
    page.find_on_map("Brighton")
    assert page.status.text().startswith("Brighton")
    page._open_from_network("Brighton")
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)
    assert not page.network_shown() and page.container.isVisible() and page.side.isVisible()
    assert not page.network_button.isChecked() and page.page_box.isEnabled()


def test_the_networks_names_move_with_it_when_it_is_drawn_while_moving(page, qtbot, world, monkeypatch):
    """The names are written afresh only once the map stops, but a Live train's glide draws while it moves: the
    names written for the view before are moved with the map (they stood still on the screen while it zoomed)."""
    from tpt_qt.trackmap import scene
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    from rstools.network import model
    m = net.map
    x, y = net.net.places["BRGHTN"]
    k = model.PLACE_ZOOM
    m.set_view(k, m.width() / 2 - x * k, m.height() / 2 - y * k)
    m.settle()
    net._names()
    name = net.net.names.get("BRGHTN", "BRGHTN")

    def brighton():
        return next(w for w in m.overlay._source[3] if w[2] == name and len(w) > 7)
    assert brighton()[6:8] == pytest.approx(m.to_screen(net.net.places["BRGHTN"]))
    monkeypatch.setattr(scene.MapView, "moving", property(lambda self: True))     # (zooming: not written afresh)
    m.set_view(m.scale_ * 1.6, m.dx - 80.0, m.dy + 40.0)
    net._draw()                                                                    # (a glide's frame)
    assert brighton()[6:8] == pytest.approx(m.to_screen(net.net.places["BRGHTN"]))
    assert scene.words_moved([(10.0, 20.0, "A", 9, (0, 0, 0), False)], 2.0, 5.0, 0.0) == [
        (25.0, 40.0, "A", 9, (0, 0, 0), False)]


def test_more_plans_are_shown_on_the_network_with_each_train_once(page, qtbot, world):
    """Plans (with the network): more Attune XMLs of GTR on the network with the one shown; a train in two of them
    is shown once; the plans are remembered, and Remove all takes them off."""
    import shutil as sh
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    assert page.plans_button.isVisible()
    qtbot.waitUntil(lambda: bool(page._plan_routes), timeout=30000)   # (the day before's trains past midnight)
    alone = len(page.network.net.routes)
    copy = world / "other half.xml"
    sh.copy(world / "plan.xml", copy)
    page._set_plans([str(copy)])
    qtbot.waitUntil(lambda: bool(page._plan_routes), timeout=30000)
    assert page.window_.opts.network_plans == [str(copy)]
    assert len(page.network.net.routes) == alone                     # the same trains: each once
    page._fill_plans_menu()
    texts = [a.text() for a in page.plans_menu.actions()]
    assert "Remove other half.xml" in texts and "Add an Attune XML..." in texts
    page._set_plans([])
    assert page.window_.opts.network_plans == []
    qtbot.waitUntil(lambda: len(page.network.net.routes) == alone, timeout=30000)  # (the shown XML's own stay)
    page.network_button.setChecked(False)
    assert not page.plans_button.isVisible()


def test_the_time_keys_export_play_and_side_panel_work_on_the_network(page, qtbot, world, tmp_path, monkeypatch):
    """Found in the 4.2 audit: the slider moves the network's trains and its time; the zoom, pan and Home keys act on
    the network, not the hidden page; Export works with no place shown; play stops when the network is left with
    nothing to play on; F9 with the network remembers the panel for when it is left; the view is kept when the
    trains change; a place with no track diagram page stays on the network."""
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: bool(page._routes), timeout=30000)
    assert page.view is None
    page.network_button.setChecked(True)
    net = page.network
    page._slid(10 * 3600)
    assert net.t == pytest.approx(10 * 3600) and page.time_label.text() == "10:00"
    page_scale, net_scale = page.map.scale_, net.map.scale_
    page._zoom_key(2.0)
    qtbot.waitUntil(lambda: net.map.scale_ > net_scale * 1.5, timeout=5000)
    assert page.map.scale_ == page_scale                        # the hidden page did not move
    zoomed = net.map.scale_
    page._refresh_network()
    net.set_routes(list(net.net.routes)[:-1] or list(net.net.routes), page.colours(), {})
    assert net.map.scale_ == pytest.approx(zoomed)              # trains changed: the view stays
    page._home()
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "net.png"), ""))
    monkeypatch.setattr(page.window_, "open_outputs", lambda paths: None)
    saved = page.export()
    assert saved is not None and saved.endswith(".png")
    page.side_button.setChecked(False)
    page.side_button.setChecked(True)                           # F9 with the network: kept for later
    assert not page.side.isVisible()
    page.toggle_play()
    assert page.playing
    page._open_from_network("Nowhere at all")                        # no track diagram page: stays on the network
    assert page.network_shown() and "No track diagram kept" in page.status.text()
    page.network_button.setChecked(False)
    assert not page.playing and not page.play_timer.isActive()   # nothing left to play on
    assert page.side.isVisible() and not page.slider.isEnabled()  # (no place shown: no time to move)


def test_the_networks_right_click_menus_and_zooming_into_a_place_and_back(page, qtbot, world):
    """Right-click on the network: a train's menu shows or hides its route; a place's opens its track diagram or
    zooms in. Zooming right in (or double-clicking) stays on the network; a page opened from the menu, zoomed well
    out of, comes back to the network."""
    from rstools.network.model import MOST_ZOOM
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    route = net.net.routes[0]
    page.set_time(int(route.start) + 60)
    running = next(s.index for s in net.spots)
    menu = page.network_menu_for(("train", running))
    texts = [a.text() for a in menu.actions()]
    assert texts[0].startswith(net.net.routes[running].headcode) and "Copy its train ID" in texts
    next(a for a in menu.actions() if a.text() == "Show its route").trigger()
    assert net.route_shown == running and net.picked == running
    assert "Hide its route" in [a.text() for a in page.network_menu_for(("train", running)).actions()]
    place_menu = [a.text() for a in page.network_menu_for(("place", "BRGHTN")).actions()]
    assert {"Open its track diagram", "Details...", "Zoom in here", "Copy its name", "Hide the route shown",
            "Show the whole network", "Export...", "Back to the track diagram"} <= set(place_menu)
    details = page.place_details("BRGHTN")                     # Details...: the place's rows in a window
    assert details.isVisible() and details.table.rowCount() >= 4 and details.title_label.text() == "Brighton"
    details.close()
    x, y = net.net.places["BRGHTN"]
    m = net.map
    for scale in (20.0, 60.0, MOST_ZOOM * 2):
        m.set_view(scale, m.width() / 2 - x * scale, m.height() / 2 - y * scale)
        m.settle()
        assert page.network_shown()
    assert m.scale_ == MOST_ZOOM                                # (as far in as the network goes)
    net._double_clicked(m.width() / 2, m.height() / 2)
    assert page.network_shown()
    next(a for a in page.network_menu_for(("place", "BRGHTN")).actions()
         if a.text() == "Open its track diagram").trigger()
    qtbot.waitUntil(lambda: not page.network_shown() and page.view is not None, timeout=30000)
    assert page._from_network == net.net.names["BRGHTN"]
    page.map.set_view(page.map.scale_ * 0.05, page.map.dx, page.map.dy)
    page._settled()
    assert page.network_shown() and page._from_network is None
    page.network_button.setChecked(False)


def test_sectional_appendix_details_and_its_table_a_page(page, qtbot, world, monkeypatch, tmp_path):
    """Maps offers to add Sectional Appendix PDFs (read with progress, then the place details use them) and to
    forget them; a place found in one gets Table A rows in its Details window and Show Table A page..., which shows
    the page itself."""
    from reportlab.pdfgen import canvas

    from rstools.network import appendix
    from tests.test_appendix import _book
    where = str(tmp_path / appendix.FILE)
    monkeypatch.setattr("rstools.network.appendix.path", lambda: where)
    pdf = str(tmp_path / "Test Sectional Appendix.pdf")
    c = canvas.Canvas(pdf, pagesize=(842, 595))
    for n in range(5):
        c.drawString(100, 300, f"Table A page {n + 1}")
        c.showPage()
    c.save()
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    page._fill_maps_menu()
    texts = {a.text(): a for a in page.maps_menu.actions()}
    assert texts["Add Sectional Appendix PDFs..."].isEnabled()
    assert not texts["Forget the Sectional Appendix..."].isEnabled()       # nothing read yet
    details = page.place_details("BRGHTN")
    assert not details.page_button.isVisible()
    details.close()
    book = _book(pdf)
    book["tables"][0]["rows"][0]["name"] = "BRIGHTON"
    monkeypatch.setattr("rstools.network.appendix.add_books",
                        lambda pdfs, progress, stop: (appendix.save([book], where), (["Test.pdf"], []))[1])
    page.add_appendix([pdf])
    qtbot.waitUntil(lambda: page.status.text().startswith("Read: Test.pdf"), timeout=10000)
    page._fill_maps_menu()
    assert {a.text(): a for a in page.maps_menu.actions()}["Forget the Sectional Appendix..."].isEnabled()
    details = page.place_details("BRGHTN")
    rows = dict(details.rows)
    assert rows["Table A"].startswith("BRIGHTON: SO999 Test Line") and "Signal box" in rows
    assert details.page_button.isVisible()
    details.page_button.click()
    qtbot.waitUntil(lambda: getattr(page, "table_a_win", None) is not None and page.table_a_win.isVisible(),
                    timeout=30000)
    shown = page.table_a_win
    assert shown.title_label.text() == "BRIGHTON: Test Sectional Appendix.pdf page 5"
    assert not shown.picture.pixmap().isNull()
    shown.close()
    details.close()
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    page._forget_appendix()
    assert page._appendix() is None and "forgotten" in page.status.text()
    page.network_button.setChecked(False)


def test_right_click_a_place_on_the_track_map_and_the_page_as_drawn(page, qtbot, world, monkeypatch):
    """A place named on the page has its own menu (the page as drawn, the network, live trains on the web, its name
    and TIPLOC); the page as drawn opens in colour in its own window; signals are drawn when zoomed in."""
    from rstools.trackmap.placemenu import place_at, tiploc_of
    _shown(page, qtbot, world)
    labels = page.view.page.labels
    places = page._places()
    named = next(lb for lb in labels if lb.text.casefold() in {p.casefold() for p in places})
    name = place_at(labels, (named.x + 3, named.y), places)
    assert name is not None
    menu = page.place_menu_for(name)
    texts = [a.text() for a in menu.actions()]
    assert texts[0].startswith(name) and "Show the page as drawn..." in texts and "Copy its name" in texts
    details = next(a for a in menu.actions() if a.text() == "Details...")
    assert details.isEnabled() == bool(page._routes and tiploc_of(page._routes, name))   # (network not opened yet)
    live = next(a.menu() for a in menu.actions() if a.text() == "Live trains here")
    assert [a.text() for a in live.actions()] == ["On Realtime Trains", "On OpenTrainTimes", "On Traksy"]
    opened = []
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda url: opened.append(url.toString()))
    live.actions()[0].trigger()
    assert opened and opened[0].startswith("https://www.realtimetrains.co.uk/")
    page.show_original()
    qtbot.waitUntil(lambda: getattr(page, "table_a_win", None) is not None and page.table_a_win.isVisible(),
                    timeout=30000)
    win = page.table_a_win
    assert "Track diagram as drawn" in win.windowTitle() and not win.picture.pixmap().isNull()
    win.close()
    page.show_ticks["signs"].setChecked(True)
    m = page.map
    m.set_view(6.0, m.dx, m.dy)
    page._draw_units()                                          # (signals, points and crossings drawn: no error)


def test_the_page_as_drawn_under_the_map(page, qtbot, world):
    """Show > The page as drawn lays the PDF page under the map (one texture), the map's own lines faded over it;
    unticked it goes."""
    from rstools.trackmap import style
    _shown(page, qtbot, world)
    page.show_ticks["original"].setChecked(True)
    qtbot.waitUntil(lambda: page.map.backdrop.image is not None, timeout=30000)
    assert page.map.backdrop.image.width() == style.ORIGINAL_PX and page.map.lines.opacity() < 1.0
    page.show_ticks["original"].setChecked(False)
    assert page.map.backdrop.image is None and page.map.lines.opacity() == 1.0
    page.show_ticks["original"].setChecked(True)                # (kept: back at once)
    assert page.map.backdrop.image is not None
    page.show_ticks["original"].setChecked(False)


def test_the_plans_trains_are_coloured_by_how_full_they_are(page, qtbot, world, tmp_path, monkeypatch):
    """UXM-1: Show > How full the plan's trains are raised an error every time (a train's time is a value, and
    was called). Ticked, each train takes its band's colour from the last crowding check, a train the check did
    not count is grey, and unticked the operators' colours come back."""
    from types import SimpleNamespace as NS

    from rstools import crowding
    from tpt_qt.trackmap.network import _rgb
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    routes = net.net.routes
    by_train: dict = {}
    for i, r in enumerate(routes):                             # (the check's key: headcode and departure minute)
        by_train.setdefault((r.train[:4].upper(), (r.start // 60) % 1440), []).append(i)
    assert len(by_train) >= 3, "the made-up plan needs three trains apart by headcode or departure"
    (full, full_at), (busy, busy_at), (quiet, quiet_at) = list(by_train.items())[:3]
    used = {full: crowding.CROWDED + 5.0, busy: 60.0, quiet: 10.0}
    kept = crowding.save_expected([NS(train=NS(headcode=k[0], dep=k[1] * 60), fig=NS(used=v))
                                   for k, v in used.items()], str(tmp_path))
    assert kept == 3
    real = crowding.expected_loads
    monkeypatch.setattr(crowding, "expected_loads", lambda where=None: real(str(tmp_path)))
    before = list(net._train_colours)
    page.show_ticks["crowding"].setChecked(True)               # (no error: pytest-qt fails the test on one)
    assert net.crowding and len(net._train_colours) == len(routes)
    bands = dict((least, _rgb(colour)) for least, colour in crowding.LOAD_BANDS)
    assert {net._train_colours[i] for i in full_at} == {bands[crowding.CROWDED]}
    assert {net._train_colours[i] for i in busy_at} == {bands[50.0]}
    assert {net._train_colours[i] for i in quiet_at} == {bands[0.0]}
    counted = set(full_at + busy_at + quiet_at)
    assert {c for i, c in enumerate(net._train_colours) if i not in counted} <= {_rgb("#9AA5B8")}
    assert len({bands[crowding.CROWDED], bands[50.0], bands[0.0], _rgb("#9AA5B8")}) == 4
    net._draw()                                                # (drawn in them)
    page.show_ticks["crowding"].setChecked(False)
    assert not net.crowding and net._train_colours == before


def test_the_show_ticks_for_every_map_reach_the_network(page, qtbot, world):
    """Show's ticks for every map (headcodes, operators' colours, moving trains, tails, overview) are followed on the
    network as on the track diagrams, and Show lists its ticks under headings."""
    from rstools.trackmap import style
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    sections = [a.text() for a in page.show_menu.actions() if a.property("heading")]
    assert sections == [name for name, _keys in style.SHOW_SECTIONS]
    pairs = (("headcodes", "show_headcodes"), ("operators", "operator_colours"), ("moving", "show_moving"),
             ("tails", "tails"))
    for key, attr in pairs:
        page.show_ticks[key].setChecked(False)
        assert getattr(net, attr) is False, key
        page.show_ticks[key].setChecked(True)
        assert getattr(net, attr) is True, key
    page.show_ticks["operators"].setChecked(False)
    assert len(set(net._train_colours)) <= 1                   # (one colour for every train)
    page.show_ticks["operators"].setChecked(True)
    page.show_ticks["overview"].setChecked(False)
    assert not net.corner.isVisible()
    page.show_ticks["overview"].setChecked(True)
    assert net.corner.isVisible()
    page.network_button.setChecked(False)


def test_line_speeds_and_gradients_over_the_network_one_at_a_time(page, qtbot, world):
    """Show's line speeds (for most trains, EMUs or tilting trains) and gradients colour TPS's tracks over the
    network, one at a time, with a hover card on a track and the colours said in the status line."""
    from rstools.network import linespeed
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    before = len(net.map.lines._lines)
    page.show_ticks["speedps"].setChecked(True)
    assert net.speed_overlay == "speedps" and "line speed" in page.status.text()
    qtbot.waitUntil(lambda: net._speeds is not None, timeout=60000)     # (laid on the tracks in a helper thread)
    assert len(net.map.lines._lines) > before                             # (the tracks round the view)
    page.show_ticks["gradients"].setChecked(True)
    assert not page.show_ticks["speedps"].isChecked() and net.speed_overlay == "gradients"
    assert "gradient" in page.status.text()
    piece = net._speeds.pieces[len(net._speeds.pieces) // 2]
    k = 20.0
    m = net.map
    m.set_view(k, m.width() / 2 - piece.x0 * k, m.height() / 2 - piece.y0 * k)
    m.settle()
    net._rescaled()
    assert net.speed_at((piece.x0, piece.y0)) is not None
    rows = linespeed.card_rows(net.speed_at((piece.x0, piece.y0)))
    assert rows[0][0].startswith("Line speed: ") and any(r[0].startswith("Gradient: ") for r in rows)
    page.show_ticks["gradients"].setChecked(False)
    assert net.speed_overlay == "" and net.speed_at((piece.x0, piece.y0)) is None
    page.network_button.setChecked(False)


def test_the_other_overlays_over_the_network(page, qtbot, world):
    """Show's electrified lines, signalling, signal spacing and curves each draw over the network, one at a time,
    with their own card and words in the status line."""
    from rstools.network import overlays
    from rstools.trackmap import style
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    words = {"electric": "Electrified", "signalling": "signalled", "spacing": "Signals", "curves": "Curves"}
    for kind, said in words.items():
        page.show_ticks[kind].setChecked(True)
        assert net.speed_overlay == kind and said in page.status.text(), kind
        assert [k for k in style.OVERLAYS if page.show_ticks[k].isChecked()] == [kind]
        source = overlays.SOURCE[kind]
        def read(source=source):
            return net._speeds if source == "tps" else net._layers.get((source, net.net.north))
        qtbot.waitUntil(lambda: read() is not None, timeout=60000)
        look = read()
        piece = look.pieces[len(look.pieces) // 2]
        m = net.map
        m.set_view(20.0, m.width() / 2 - piece.x0 * 20.0, m.height() / 2 - piece.y0 * 20.0)
        m.settle()
        net._rescaled()
        found = net.speed_at((piece.x0, piece.y0))
        assert found is not None and overlays.card(kind, found)[0][0], kind
    page.show_ticks["curves"].setChecked(False)
    assert net.speed_overlay == ""
    page.network_button.setChecked(False)


def test_the_networks_key_stays_and_goes_into_an_export(page, qtbot, world, monkeypatch):
    """The key says what a layer's colours mean for as long as it is shown (UXM-9), Show takes it away, and an
    exported map has the title over it and the key under it, not on it."""
    from PySide6.QtGui import QImage

    from tpt_qt.trackmap import scene
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    key = page.network.key
    page.show_ticks["netdetail"].setChecked(False)                # (the layer alone, at any zoom)
    page.show_ticks["speedps"].setChecked(True)
    qtbot.waitUntil(key.isVisible, timeout=10000)
    assert [s.title for s in key.sections] == ["Line speed"]
    page.set_time(9 * 3600)
    assert key.isVisible()                                         # (a step through the day once took the words away)
    seen, real = [], scene.grab_scene
    monkeypatch.setattr(scene, "grab_scene", lambda quick: (seen.append(key.isVisible()), real(quick))[1])
    image = page.picture()
    assert seen == [False] and key.isVisible()
    saved = page.save_picture(str(world / "network with key.png"))
    assert QImage(saved).height() > image.height() + 100
    titles = [s.title for s in page.key_sections()]
    assert titles[0] == "Line speed" and titles[-1] == "Trains"
    page.show_ticks["mapkey"].setChecked(False)
    assert not key.isVisible()
    page.show_ticks["mapkey"].setChecked(True)
    page.show_ticks["speedps"].setChecked(False)
    assert not key.sections and not key.isVisible()                # (nothing to explain)
    page.network_button.setChecked(False)
    assert [s.title for s in page.key_sections()][0] == "Track"


def test_the_network_in_detail_when_zoomed_in(page, qtbot, world):
    """Zoomed in, the network draws every track, the railway's points, ends and mileposts (and OpenStreetMap's
    details); lines can be coloured by their busiest hour."""
    from rstools.network import model
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    assert net.detail
    tip = next(iter(net.net.places))
    x, y = net.net.places[tip]
    m = net.map
    k = model.PLACE_ZOOM + 15
    m.set_view(k, m.width() / 2 - x * k, m.height() / 2 - y * k)
    m.settle()
    assert page.network_shown() and net._tracks_on
    page.show_ticks["seats"].setChecked(True)
    assert net.seats
    page.show_ticks["seats"].setChecked(False)
    page.show_ticks["tph"].setChecked(True)
    assert net.tph
    qtbot.waitUntil(lambda: net.map.width() > 0, timeout=10000)
    qtbot.waitUntil(lambda: not net._detail_making, timeout=60000)  # (the details sorted in a helper thread first:
    net._settled()                                                   # both at once share Python's lock, and a
    qtbot.waitUntil(lambda: net.map.backdrop.image is not None, timeout=60000)   # build machine is slow)
    assert net.background_on
    page.show_ticks["background"].setChecked(False)
    assert not net.background_on and net.map.backdrop.image is None
    page.show_ticks["background"].setChecked(True)
    page.show_ticks["planlines"].setChecked(False)              # the plan's lines off: every track, plainly
    assert not net.plan_lines and net._tracks_on
    m.set_view(0.5, m.dx, m.dy)
    m.settle()
    assert net._tracks_on                                      # (at any zoom)
    page.show_ticks["planlines"].setChecked(True)
    m.set_view(k, m.width() / 2 - x * k, m.height() / 2 - y * k)
    m.settle()
    page.show_ticks["netdetail"].setChecked(False)
    assert not net._tracks_on
    page.show_ticks["tph"].setChecked(False)
    page.show_ticks["netdetail"].setChecked(True)
    page.network_button.setChecked(False)


def test_seats_on_a_stretch_picked_on_the_network(page, qtbot, world, monkeypatch, tmp_path):
    """Right-click a place for Seats from here to..., another for the seats between the two: each hour each way,
    changed by the times, saved to Excel."""
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    route = next(r for r in net.net.routes if len({p.loc for p in r.points if p.loc in net.net.places}) >= 2)
    tips = [p.loc for p in route.points if p.loc in net.net.places]
    a, b = tips[0], next(t for t in tips if t != tips[0])
    menu = page.network_menu_for(("place", a))
    next(x for x in menu.actions() if x.text() == "Seats from here to...").trigger()
    texts = [x.text() for x in page.network_menu_for(("place", b)).actions()]
    item = next(t for t in texts if t.startswith("Seats between"))
    next(x for x in page.network_menu_for(("place", b)).actions() if x.text() == item).trigger()
    win = page._stretch_win
    assert win.isVisible() and win.rows and win.table.rowCount() >= 1
    monkeypatch.setattr(page.window_, "open_outputs", lambda paths: None)
    page.window_.opts.output_root = str(tmp_path)
    path = win.save(".xlsx")
    assert path and os.path.isfile(path)
    from rstools.mapdata import seats

    def refused(*_a, **_k):
        raise PermissionError(13, "Access is denied", str(tmp_path / "x.xlsx"))
    with monkeypatch.context() as m:
        m.setattr(seats, "write", refused)
        assert win.save(".xlsx") is None and win.note.text().startswith("A file could not be opened or saved.")
    from PySide6.QtCore import QTime
    win.start.setTime(QTime(23, 58))
    win.end.setTime(QTime(23, 59))
    assert "No train runs" in win.note.text() and not win.save_buttons[0].isEnabled()
    win.close()
    page.network_button.setChecked(False)


def test_section4_possessions_shown_on_the_network(page, qtbot, world):
    """Show > Network: Section 4 possessions checks the plan against the rule set in use and draws it; unticked,
    it goes."""
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    page.show_ticks["possessions"].setChecked(True)
    qtbot.waitUntil(lambda: page.status.text().startswith(("Section 4:", "Section 4 could not")), timeout=60000)
    assert page.status.text().startswith("Section 4:")
    page.network.set_time(3 * 3600)
    page.show_ticks["possessions"].setChecked(False)
    assert page.network.bands == []
    page.network_button.setChecked(False)


def test_section4_possessions_for_today_without_a_plan(page, qtbot, monkeypatch):
    """With no Attune XML (as in Live), Show > Section 4 possessions draws the rule set's possessions for today
    alone; when none applies today it says when the rule set's periods start."""
    _not_near_midnight()
    from datetime import date, timedelta
    from types import SimpleNamespace as NS
    from rstools import rules
    today = date.today()

    def statement(start, end):
        return NS(possessions=[NS(number="520.1", section="Brighton and Preston Park",
                                  ends=("Brighton", "Preston Park"), windows=[NS(start=60, end=300, text="")],
                                  periods=[NS(start=start, end=end)])])
    monkeypatch.setattr(rules, "load_set", lambda name="": statement(today - timedelta(days=1), today))
    page.show_network(True)
    page.show_ticks["possessions"].setChecked(True)
    qtbot.waitUntil(lambda: page.status.text().startswith(("Section 4", "Section 4 could not")), timeout=60000)
    assert page.status.text().startswith("Section 4 today: 1 possession on the network")
    assert [b.label for b in page.network.bands] == ["520.1 Brighton and Preston Park"]
    assert page.network.day == today.weekday()
    page.show_ticks["possessions"].setChecked(False)
    assert page.network.bands == []
    later = today + timedelta(days=2)
    monkeypatch.setattr(rules, "load_set", lambda name="": statement(later, later + timedelta(days=30)))
    page.show_ticks["possessions"].setChecked(True)
    qtbot.waitUntil(lambda: page.status.text().startswith("Section 4"), timeout=60000)
    assert page.status.text() == ("Section 4: no possession of the rule set in use applies today. Its periods start "
                                  f"on {later:%A} {later:%d/%m/%Y}.")
    page.show_ticks["possessions"].setChecked(False)


def test_delays_from_network_rails_files_on_the_network(page, qtbot, tmp_path):
    """Show > Data on the network > Show delays from Network Rail's delay files... reads the file in a helper thread
    and colours the network's stretches; hovering one shows its card; Delays shown there picks the hours and
    operator, and takes them off."""
    import test_delays as td
    from PySide6.QtWidgets import QMenu
    page.show_delays([td.write(tmp_path / "p01.csv")])
    qtbot.waitUntil(lambda: page.status.text().startswith(("Delays from", "The delays could not")), timeout=60000)
    assert page.status.text().startswith("Delays from 01/04/2025 to 03/04/2025: 24 minutes in the file; 2 stretches")
    net = page.network
    worst = net.extra["delays"][-1]
    a, b = worst.way[0], worst.way[-1]
    k = 4.0
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    net.map.set_view(k, net.map.width() / 2 - mid[0] * k, net.map.height() / 2 - mid[1] * k)
    net._draw()
    x, y = net.map.to_screen(min(worst.way, key=lambda p: (p[0] - mid[0]) ** 2 + (p[1] - mid[1]) ** 2))
    what = net.what_at(x, y)
    assert what is not None and what[0] == "stretch" and what[1].key == "delay"
    net._hovered(x, y)
    assert net.card.isVisible() and net.card.rows[0][0].startswith("Delays: ")
    menu = QMenu()
    page._delays_menu(menu)
    names = [act.text() for act in menu.actions()]
    assert names[:4] == ["All day", "Morning peak (07:00 to 10:00)", "Evening peak (16:00 to 19:00)",
                         "Night (22:00 to 06:00)"]
    assert "Operator ET: 19 minutes" in names and "Take the delays off" in names
    next(act for act in menu.actions() if act.text() == "Operator HU: 5 minutes").trigger()
    qtbot.waitUntil(lambda: "operator HU" in page.status.text(), timeout=30000)
    assert len(net.extra["delays"]) == 1
    page.clear_delays()
    assert "delays" not in net.extra and page._delays is None
    page.network_button.setChecked(False)


def test_engineering_works_from_a_saved_incidents_file(page, qtbot, tmp_path):
    """Show > Data on the network > Show engineering works from a saved file... reads National Rail's incidents and
    draws each 'between X and Y' along the rails; the same menu then offers to take them off."""
    import datetime as dt

    import test_works as tw
    soon = dt.datetime.now() + dt.timedelta(days=1)
    later = soon + dt.timedelta(hours=5)
    path = tmp_path / "incidents.xml"
    path.write_bytes(tw.feed(tw.incident("A1", "true", "Engineering works between Brighton and Haywards Heath",
                                         "between Brighton and Haywards Heath",
                                         [(f"{soon:%Y-%m-%dT%H:%M}:00.000Z", f"{later:%Y-%m-%dT%H:%M}:00.000Z")])))
    page.show_works(str(path))
    qtbot.waitUntil(lambda: page.status.text().startswith(("Engineering works and", "The engineering")),
                    timeout=60000)
    assert page.status.text().startswith("Engineering works and disruption for the next 7 days: 1 engineering "
                                         "works notice and 0 disruptions, 1 stretch shown")
    shown = page.network.extra["works"]
    assert len(shown) == 1 and shown[0].card[0][0] == "Engineering works between Brighton and Haywards Heath"
    from PySide6.QtWidgets import QMenu
    assert "Data on the network" in [a.text() for a in page.show_menu.actions()]
    page._fill_data_menu()
    names = [a.text() for a in page.data_menu.actions()]
    assert names == [a.text() for a in page._data_menu(QMenu(page)).actions()]
    assert "Show engineering works and disruption" in names and "Take the engineering works off" in names
    page.clear_works()
    assert "works" not in page.network.extra and page._works is None
    page.network_button.setChecked(False)


def test_flood_warnings_near_the_railway(page, qtbot, tmp_path, monkeypatch):
    """Show > Data on the network > Show flood warnings near the railway fetches the Environment Agency's warnings
    (a stand-in here) and draws those near a station as discs, crediting the Agency."""
    import test_floods as tf

    from rstools.mapdata import floods
    monkeypatch.setattr(floods, "cache_path", lambda: str(tmp_path / "flood_areas.json"))
    page.show_floods(tf.stand_in([]))
    qtbot.waitUntil(lambda: page.status.text().startswith(("Flood warnings:", "The flood")), timeout=60000)
    assert page.status.text().startswith("Flood warnings: 1 warning near the railway shown")
    assert page.status.text().endswith(floods.CREDIT)
    assert [d.card[0][0] for d in page.network.extra["floods"]] == ["Flood warning: River Ouse at Lewes Road"]
    from PySide6.QtWidgets import QMenu
    assert "Take the flood warnings off" in [a.text() for a in page._data_menu(QMenu(page)).actions()]
    page.clear_floods()
    assert "floods" not in page.network.extra
    page.network_button.setChecked(False)


def test_weather_warnings_open_the_met_offices_page(page, qtbot, monkeypatch):
    """Show > Data on the network > Show Met Office weather warnings draws a disc for each region with warnings;
    its right-click menu opens the Met Office's own page, as the feeds' terms ask."""
    import test_mapdata_more as tm
    from PySide6.QtWidgets import QMenu
    page.show_weather(tm.stand_in([]))
    qtbot.waitUntil(lambda: page.status.text().startswith(("Weather warnings:", "The weather")), timeout=60000)
    assert page.status.text().startswith("Weather warnings: 2 warnings in 1 region.")
    disc = page.network.extra["weather"][0]
    opened = []
    monkeypatch.setattr(page, "_open_link", opened.append)
    menu = page.network_menu_for(("stretch", disc))
    first = menu.actions()[0]
    assert first.text() == "Open on the Met Office website"
    first.trigger()
    assert opened == ["https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings"]
    assert "Take the weather warnings off" in [a.text() for a in page._data_menu(QMenu(page)).actions()]
    page.clear_layer("weather")
    assert "weather" not in page.network.extra
    page.network_button.setChecked(False)


def test_station_details_usage_and_daylight_on_a_place(page, qtbot, tmp_path, monkeypatch):
    """National Rail's station details (fetched) and the Office of Rail and Road's usage (a chosen table) are kept
    on this PC and shown on a station's card and in its Details, with today's sunrise and sunset there."""
    import csv

    import test_mapdata_more as tm

    from rstools.mapdata import kb, usage
    monkeypatch.setattr(kb, "stations_path", lambda: str(tmp_path / "kb_stations.json"))
    monkeypatch.setattr(usage, "path", lambda: str(tmp_path / "station_usage.json"))
    from rstools.livefeed import account
    monkeypatch.setattr(account, "kb_url", lambda product, where=None: "https://example.test/" + product)
    monkeypatch.setattr(account, "kb_key", lambda product, where=None: "k")
    page.show_network(True)
    net = page.network
    qtbot.waitUntil(lambda: bool(net.net.places), timeout=60000)
    tip = next(t for t in net.net.places if net.net.stations.get(t))
    body = tm.STATIONS.replace(b"<Tiploc>BRGHTN</Tiploc>", f"<Tiploc>{tip}</Tiploc>".encode())
    page.fetch_station_details(lambda req, timeout=0: tm.Answer(body))
    qtbot.waitUntil(lambda: page.status.text().startswith(("Station details:", "The station")), timeout=30000)
    assert page.status.text().startswith("Station details: 2 stations from National Rail")
    from rstools.statspack import loadings
    monkeypatch.setattr(loadings, "crs_table", lambda path=None: {"BTN": [tip]})
    table = tmp_path / "1410.csv"
    with open(table, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([tm.HEADER] + tm.ROWS)
    page.add_usage(str(table))
    qtbot.waitUntil(lambda: page.status.text().startswith(("Station usage", "The station usage")), timeout=30000)
    assert page.status.text().startswith("Station usage 2024-25: 2 stations read, 1 timing point")
    short = [t for t, _k in net.place_extra_rows(tip, short=True)]
    assert short[0] == "Entries and exits 2024-25: 17.5 million"
    assert short[1].startswith("Staffed full time; Step-free: the whole station")
    assert short[2].startswith("Sunrise ")
    heads = [h for h, _t in net.place_extra_rows(tip)]
    assert heads == ["Station usage", "Staffing", "Step-free access", "Station operator", "Daylight today"]
    page.network_button.setChecked(False)


def test_operators_service_status_and_lateness_with_nothing_kept(page, qtbot, monkeypatch):
    import test_mapdata_more as tm

    from rstools.livefeed import account
    monkeypatch.setattr(account, "kb_url", lambda product, where=None: "https://example.test/" + product)
    monkeypatch.setattr(account, "kb_key", lambda product, where=None: "k")
    shown = []
    monkeypatch.setattr(page, "_kb_status_in", lambda rows, error: shown.append((rows, error)))
    page.dispatcher.handlers["kb_status"] = page._kb_status_in
    page.service_status(lambda req, timeout=0: tm.Answer(tm.NSI))
    qtbot.waitUntil(lambda: bool(shown), timeout=30000)
    rows, error = shown[0]
    assert error == "" and [r[0] for r in rows] == ["Southern", "Great Western Railway", "CrossCountry"]
    page.show_lateness()
    qtbot.waitUntil(lambda: "kept" in page.status.text(), timeout=60000)
    assert page.status.text().startswith("No live times are kept yet")
    page.network_button.setChecked(False)


def test_a_card_row_wider_than_the_card_goes_on_to_more_lines(page):
    """A long row of a hover card is broken between words onto more lines, every word of it shown, and the card is
    as tall as its lines (it was cut short with '...'); a very long one ends '...' after the most lines."""
    from tpt_qt.trackmap import hud
    assert hud.wrapped("one two three", 7, len, 6) == ["one two", "three"]
    assert hud.wrapped("one two three four five", 3, len, 2) == ["one", "..."]
    assert hud.wrapped("one two three four", 9, len, 2) == ["one two", "three..."]
    assert hud.wrapped("", 5, len, 2) == [""]
    card, colours = page.card, {"label": "#FFFFFF", "label_text": "#202020"}
    long = "Drawn between the locations named: its exact place is not held, as this made-up row says at length."
    card.show_at("short", [("A title", "title"), ("A row", "")], 10, 10, colours)
    short = card.height()
    assert card.lines == card.rows
    card.show_at("long", [("A title", "title"), (long, "")], 10, 10, colours)
    assert card.rows[1][0] == long and len(card.lines) > 2 and card.width() <= card.WIDTH_MAX
    assert " ".join(t for t, _k in card.lines[1:]) == long               # (every word, in order)
    room = card.width() - 2 * card.PAD - 2
    assert all(card._metrics(k).horizontalAdvance(t) <= room for t, k in card.lines)
    assert card.height() > short
    card.show_at("longest", [(" ".join(["word"] * 400), "")], 10, 10, colours)
    assert len(card.lines) == card.MOST_LINES and card.lines[-1][0].endswith("...")
    # the same thing under the pointer again only moves the card: its rows are not made again
    at = card.position()
    assert card.still("longest", 40, 30, colours) and card.position() != at
    assert not card.still("another", 40, 30, colours) and not card.still("longest", 40, 30, {"label": "#000000"})
    card.hide_card()
    assert not card.still("longest", 40, 30, colours)


def test_speed_restrictions_none_received_says_when_they_come(page, qtbot):
    """Show > Temporary speed restrictions with none received yet says Network Rail sends them on Friday morning,
    not '0 restrictions'."""
    from types import SimpleNamespace as NS
    from rstools.livefeed.tsr import Restrictions
    page.show_network(True)
    page.feed = NS(on=True, tsr=Restrictions())
    try:
        page._live_restrictions()
        assert page.status.text().startswith("Speed restrictions: none received yet. Network Rail sends them once "
                                             "a week, on Friday at 06:00; Live trains fetches the week's when it "
                                             "starts")
    finally:
        page.feed = None


def test_the_plans_stations_are_named_from_the_same_zoom_as_the_rest(page, qtbot, world):
    """Zoomed out, the network names none of the stations, the plan's busiest included; zoomed in to
    NAMES_FROM, the plan's stations are named with the rest."""
    from tpt_qt.trackmap.network import NAMES_FROM
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    qtbot.waitUntil(lambda: bool(net.net.places) and "BRGHTN" in net.net.places, timeout=30000)
    px, py = net.net.places["BRGHTN"]

    def named(k):
        net.map.set_view(k, net.map.width() / 2 - px * k, net.map.height() / 2 - py * k)
        net._names()
        return {w[2] for w in net._words if len(w) > 7}
    assert "Brighton" not in named(NAMES_FROM / 3)
    assert "Brighton" in named(NAMES_FROM * 2)
    page.network_button.setChecked(False)


def test_tpr_breaches_marked_on_the_network(page, qtbot, world):
    """Reports > Check the trains against the Timetable Planning Rules... runs the check in a helper thread and
    marks the places."""
    import test_timetable as tt
    _shown(page, qtbot, world)
    tt.write_rule_docs(str(world))
    page._fill_reports_menu()
    texts = [a.text() for a in page.reports_menu.actions()]
    assert "Check the trains against the Timetable Planning Rules..." in texts
    page.check_tpr(page.xml.text(), [str(world / "tpr_new.pdf")])
    qtbot.waitUntil(lambda: page.status.text().startswith(("Timetable Planning Rules:", "The TPR check failed")),
                    timeout=60000)
    assert page.status.text().startswith("Timetable Planning Rules:") and page.network_shown()
    page.network_button.setChecked(False)


def test_live_trains_from_a_fake_feed_on_the_network(page, qtbot, world, monkeypatch):
    """Live: without the XML or an account it says what to do; with both it connects (a fake feed on this PC),
    keeping the track diagram shown (its other pages still to hand), puts the real trains on the network at
    today's time, in their lateness colours, with a card and menu of their own; Find finds one by its headcode and
    follows it; switched off, they go and the connection closes."""
    _not_near_midnight()
    import json
    import time as clock_time

    import test_livefeed as tl

    from rstools.livefeed import account, stomp
    _shown(page, qtbot, world)
    page.live_button.setChecked(True)
    assert not page.live_button.isChecked() and "Settings > Accounts and keys" in page.status.text()
    now = int(clock_time.time() * 1000)
    td = json.dumps([{"CC_MSG": {"time": str(now), "area_id": "ZZ", "to": "0001", "descr": "1A23"}}]).encode()
    trust = json.dumps([{"header": {"msg_type": "0001"},                 # activated: its timetable's UID
                         "body": {"train_id": "872C99MZ07", "train_uid": "TT001", "creation_timestamp": str(now)}},
                        {"header": {"msg_type": "0003"},
                         "body": {"train_id": "872C99MZ07", "loc_stanox": "99001", "actual_timestamp": str(now),
                                  "planned_timestamp": str(now - 420000), "timetable_variation": "7",
                                  "variation_status": "LATE", "event_type": "DEPARTURE"}}]).encode()
    from rstools.livefeed import schedule                    # today's timetable kept already (nothing fetched)
    t0 = clock_time.localtime().tm_hour * 3600 + clock_time.localtime().tm_min * 60
    schedule.save_day([schedule.Plan("TT001", "2C99", "SN", "OO", "EMU", [
        schedule.Call("BRGHTN", None, t0 - 900, None, "4", "", True),
        schedule.Call("HOVE", t0 + 1200, None, None, "1", "", True)])], schedule.today())
    (world / "smart.json").write_text(json.dumps({"BERTHDATA": [{"TD": "ZZ", "FROMBERTH": "", "TOBERTH": "0001",
                                                                 "STANOX": "99001"}]}))
    (world / "corpus.json").write_text(json.dumps({"TIPLOCDATA": [{"STANOX": "99001", "TIPLOC": "BRGHTN"}]}))
    tsr_body = json.dumps({"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup": "Sussex", "tsr": [
        {"TSRID": "9", "FromLocation": "Brighton", "ToLocation": "Brighton", "PassengerSpeed": "20",
         "ValidFromDate": str(now - 86400000), "ValidToDate": str(now + 86400000), "Reason": "Track"}]}}}).encode()
    feed = tl.FakeFeed(frames=[("TD_ALL_SIG_AREA", td), ("TRAIN_MVT_ALL_TOC", trust), ("TSR_ALL_ROUTE", tsr_body),
                               ("RTPPM_ALL", tl.RTPPM.encode())])
    monkeypatch.setattr(stomp, "HOST", "127.0.0.1")
    monkeypatch.setattr(stomp, "PORT", feed.port)
    account.save("me@example.com", "right", 30)
    account.set_files(str(world / "smart.json"), str(world / "corpus.json"))
    other = (clock_time.localtime().tm_wday + 3) % 7         # the planner's own day and time (M2: put back after)
    page.day.setCurrentIndex(other)
    page.set_time(5 * 3600)
    try:
        page.live_button.setChecked(True)
        assert page.live_button.isChecked() and not page.network_shown() and page.view is not None   # (the page
        assert not page.page_box.isHidden() and not page.loading.isHidden()      # stays; Connecting... is shown)
        assert page.slider.isHidden() and page.play_button.isHidden() and page.day.isHidden()   # (plan only)
        assert page.time_label.text().startswith("Now ")         # (Live trains: the real time)
        page.network_button.setChecked(True)
        assert page.network_shown()
        qtbot.waitUntil(lambda: len(page.network.live) == 2 and any(        # (the timetable is read in a helper
            s.plan is not None for s in page.network.live), timeout=20000)  # thread: matched once it is in)
        net = page.network
        assert {s.train.headcode for s in net.live} == {"1A23", "2C99"}
        two = next(s for s in net.live if s.train.headcode == "2C99")
        assert two.train.late == 7 and two.plan is not None and two.plan.uid == "TT001"
        qtbot.waitUntil(lambda: "Timetable read" in page.status.text() or bool(page.feed.plans), timeout=10000)
        x2, y2 = net.map.to_screen((two.x, two.y))              # clicked: its journey in the panel
        net._clicked(x2, y2, Qt.MouseButton.LeftButton)
        assert not net.panel.isHidden() and net.panel.title.text().startswith("2C99")
        assert net.panel.table.rowCount() == 2 and net.panel.table.item(0, 1).text() == "4"
        net.panel.follow.setChecked(True)
        net.close_panel()
        assert net.panel.isHidden() and net.live_picked is None
        qtbot.waitUntil(lambda: bool(net.restrictions) and page.feed.ppm is not None, timeout=10000)
        assert net.restrictions[0].restriction.passenger == 20                # a speed restriction, on the map
        menu = [a for a in page.network_menu_for(None).actions() if a.text() == "Punctuality today"]
        assert menu and menu[0].isEnabled()
        menu[0].trigger()                                                    # punctuality in the panel
        assert not net.panel.isHidden() and net.panel.title.text() == "Punctuality today"
        assert net.panel.table.columnCount() == 5 and net.panel.table.item(0, 1).text() == "90%"
        page.show_ticks["livetsr"].setChecked(False)
        assert net.restrictions == []
        assert not page.feed.smooth and not net.live_glide                 # (by default: only where reported)
        page.show_ticks["livesmooth"].setChecked(True)                     # Show > Move smoothly between reports
        assert page.feed.smooth
        qtbot.waitUntil(lambda: net.live_glide, timeout=10000)
        page.show_ticks["livesmooth"].setChecked(False)
        assert not page.feed.smooth
        net.close_panel()
        assert abs(page.t - (clock_time.localtime().tm_hour * 3600 + clock_time.localtime().tm_min * 60)) < 120
        spot = net.live[0]
        x, y = net.map.to_screen((spot.x, spot.y))
        what = net.what_at(x, y)
        assert what is not None and what[0] == "live"
        texts = [a.text() for a in page.network_menu_for(what).actions()]
        assert texts[0].endswith("(live)") and "Copy its headcode" in texts
        assert "Keep it in view" in texts and "Show it on its track diagram" in texts
        net._hovered(x, y)
        page.find_on_map("2c99")                                   # Find: a real train by its headcode, its
        assert net.live_picked is not None and net.panel_follow    # journey beside the map, kept in view
        assert page.status.text().startswith("2C99 (live)")
        assert net.panel.title.text().startswith("2C99")
        texts = [a.text() for a in page.network_menu_for(("live", two)).actions()]
        assert "Stop keeping it in view" in texts
        net.close_panel()
        page._find_suggestions()
        assert page._find_words.stringList()[:2] == ["1A23", "2C99"]
        page.show_network(False)
        assert page.live_on_page() == []                           # (the synthetic page draws no signals)
        page.live_button.setChecked(False)
        assert not page.feed.on and page.status.text().startswith("Live trains is off")
        assert not page.slider.isHidden() and not page.play_button.isHidden()
        assert page.day.currentIndex() == other and page.t == 5 * 3600
        assert not page.time_label.text().startswith("Now")
        page._live_state("Connection lost; trying again")         # (a late message from the feed switched off)
        assert page.status.text().startswith("Live trains is off")
        opened: list = []
        monkeypatch.setattr(page.window_, "open_outputs", opened.extend)
        qtbot.waitUntil(lambda: bool(__import__("rstools.livefeed.model", fromlist=["kept"]).kept()), timeout=10000)
        page.late_running()                                        # (the real times kept while Live was on, read
        qtbot.waitUntil(lambda: bool(opened), timeout=20000)       # and saved in a helper thread)
        path = opened[0]
        assert path.endswith(".xlsx") and os.path.isfile(path) and opened == [path]
    finally:
        if page.feed is not None:
            page.feed.stop()
        feed.close()


def test_learned_signals_on_the_network_with_their_card(page, qtbot, world):
    """Live: the signals whose meaning is learned (made-up S-class messages) are drawn red or green at their berths'
    place on the network, with a card saying how sure the meaning is; occupied track circuits only when ticked."""
    import test_sclass as ts

    from rstools.livefeed import model
    from tpt_qt.trackmap.live import LiveFeed
    _shown(page, qtbot, world)
    page.show_network(True)
    net = page.network
    tip = sorted(net.net.places)[0]
    ref = model.Reference()
    ref.berths = {(ts.AREA, b): "99001" for b in ts.BERTHS}
    ref.tiplocs = {"99001": tip}
    live = ts._fed(ts._line())
    live.ref = ref
    feed = LiveFeed(page)
    feed.live, feed.client = live, object()                  # (on, without a connection)
    page.feed = feed
    try:
        page._network_signalling()
        assert [m.kind for m in net.signalling] == ["signal"] * 5 and not any(m.off for m in net.signalling)
        live.take("TD_ALL_SIG_AREA", ts._msg("SF", 1_900_000_000, address="01", data="01"))   # 0101 occupied
        live.take("TD_ALL_SIG_AREA", ts._msg("SF", 1_900_000_000, address="00", data="02"))   # 0103's signal off
        page.show_ticks["livetrack"].setChecked(True)
        assert sorted(m.kind for m in net.signalling) == ["signal"] * 5 + ["track"]
        assert [m.berth for m in net.signalling if m.off and m.kind == "signal"] == ["0103"]
        from rstools.network.model import POINTS_FROM
        px, py = net.net.places[tip]                         # (zoomed out, the signals are not drawn ...
        m = next(m for m in net.signalling if m.berth == "0103")
        far = POINTS_FROM / 2
        net.map.set_view(far, net.map.width() / 2 - px * far, net.map.height() / 2 - py * far)
        net._draw()
        x, y = net.map.to_screen((m.x, m.y))
        assert (net.what_at(x, y) or ("",))[0] != "livesignal"
        k = POINTS_FROM                                      # ... close in on the place, they show)
        net.map.set_view(k, net.map.width() / 2 - px * k, net.map.height() / 2 - py * k)
        net._draw()
        x, y = net.map.to_screen((m.x, m.y))
        what = net.what_at(x, y)
        assert what is not None and what[0] == "livesignal" and what[1].berth == "0103"
        net._hovered(x, y)
        assert net.card.isVisible() and net.card.rows[0] == ("Signal 0103 (ZZ)", "title")
        assert net.card.rows[1][0] == "Off (cleared)" and net.card.rows[3][0].startswith("Meaning learned here: ")
        page.network_menu_for(what)                          # (the whole network's menu)
        page.show_ticks["livesignals"].setChecked(False)
        assert [m.kind for m in net.signalling] == ["track"]
        page.show_ticks["livetrack"].setChecked(False)
        assert net.signalling == []
        page.show_ticks["livesignals"].setChecked(True)
    finally:
        feed.client = None
        page.feed = None


def test_live_trains_at_a_pages_signals_leave_the_plans_labels_alone(page, qtbot, world, monkeypatch):
    """Two real trains queued at one signal on a page: the plan's own train labels are still drawn as the plan's (the
    count of them was overwritten by the queue's, and a later label looked past the plan's trains: an error box
    when Show was changed with Live on)."""
    from types import SimpleNamespace

    from rstools.livefeed.model import LiveTrain
    _shown(page, qtbot, world)
    sc = page.scene
    assert sc is not None and len(sc.trains) >= 2
    sign = SimpleNamespace(on=sc.trains[0].a)
    real = [LiveTrain("1A01", 0.0), LiveTrain("1A02", 0.0)]
    monkeypatch.setattr(page, "live_on_page", lambda: [(sign, tr) for tr in real])
    monkeypatch.setattr(page, "live_signalling_on_page", lambda: [])
    page.feed = SimpleNamespace(on=True, trains=lambda: real, signalling=lambda: [], plates=lambda: None)
    try:
        page._draw_units()                                          # (no error)
        page.show_ticks["livetsr"].setChecked(not page.show_ticks["livetsr"].isChecked())   # (as when it came)
    finally:
        page.feed = None


def test_stabling_a_units_day_and_live_view_marks_on_the_network(page, qtbot, world):
    """Show > Network: units stabled overnight counts each place's units; a train's menu shows one unit's whole
    day, its train picked as the time moves; Side by side's items are marked at their places (the XML read first when
    the map has none), with a card, and taken off again."""
    from rstools.sidebyside.model import CHANGED, ISSUE, SideItem
    items = [SideItem("a", "Brighton", "1A01", ISSUE, "Too long for the platform", where=("Brighton",)),
             SideItem("b", "Brighton", "1A02", CHANGED, "Platform changed", where=("BRGHTN",)),
             SideItem("c", "Nowhere", "1A03", CHANGED, "Moved", where=("Not a place",))]
    page.show_marks(items)                                     # no XML yet: it says what to do
    assert "Attune XML" in page.status.text()
    page.show_marks(items, str(world / "plan.xml"))           # the task's XML: read, then marked
    qtbot.waitUntil(lambda: page.network is not None and bool(page.network.marks), timeout=30000)
    net = page.network
    assert page.network_shown() and [(m.tip, m.state, m.count) for m in net.marks] == [("BRGHTN", ISSUE, 2)]
    assert "could not be placed" in page.status.text()
    x, y = net.map.to_screen(net.net.places["BRGHTN"])
    what = net.what_at(x, y)
    assert what is not None and what[0] == "mark"
    net._hovered(x, y)
    assert "Open its track diagram" in [a.text() for a in page.network_menu_for(what).actions()]
    off = next(a for a in page.network_menu_for(None).actions() if a.text() == "Take off the Side by side marks")
    off.trigger()
    assert net.marks == [] and page.status.text().startswith("The Side by side marks are off")
    page.show_ticks["stabling"].setChecked(True)
    assert net.stabled and page.status.text().startswith("Overnight:")
    page.show_ticks["stabling"].setChecked(False)
    assert net.stabled == []
    r = next(r for r in net.net.routes if r.units)
    index = net.net.routes.index(r)
    menu = [a for a in page.network_menu_for(("train", index)).actions() if a.text().startswith("Show diagram")]
    assert menu and menu[0].text().startswith(f"Show diagram {r.units[0]}'s day")
    menu[0].trigger()
    assert net.unit_shown == r.units[0] and index in net.unit_routes and "Play to watch" in page.status.text()
    page.set_time(int(r.start) + 30)
    assert net.picked in net.unit_routes
    stop = next(a for a in page.network_menu_for(None).actions() if a.text().startswith("Stop showing diagram"))
    stop.trigger()
    assert net.unit_shown == "" and net.unit_routes == []
    page.network_button.setChecked(False)


def test_every_route_from_network_rails_timetable_on_the_network(page, qtbot, world):
    """With today's national timetable kept (Live fetched it), the network shows every station, colours each
    route's stretches by their busiest hour, and a station off the plan has its trains in its card and Details."""
    from rstools.livefeed import schedule
    h = 3600
    plans = [schedule.Plan(f"N{i}", f"2N{i:02d}", "SE", "OO", "EMU", [
        schedule.Call("LEWES", None, 8 * h + i * 600, None, "1", "", True),
        schedule.Call("SEAFORD", 8 * h + i * 600 + 1200, None, None, "1", "", True)]) for i in range(4)]
    schedule.save_day(plans, schedule.today())
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    qtbot.waitUntil(lambda: net.national is not None, timeout=10000)      # (read in a helper thread)
    assert len(net.national.plans) == 4
    assert net.net.extra and "SEAFORD" in net.net.places                 # (every station, the plan's or not)
    x0, y0, x1, y1 = net.net.box
    assert all(x0 <= p[0] <= x1 for t, p in net.net.places.items() if t not in net.net.extra)
    assert net.national.busiest() == {("LEWES", "SEAFORD"): 4}             # (4 trains in the 08:00 hour)
    tip = "SEAFORD"
    x, y = net.map.to_screen(net.net.places[tip])
    net._hovered(x, y)
    details = page.place_details(tip)
    rows = [details.table.item(r, 0).text() for r in range(details.table.rowCount())]
    assert "Network Rail's timetable" in rows
    details.close()
    page.show_ticks["nationallines"].setChecked(False)
    assert not net.national_on
    page.show_ticks["nationallines"].setChecked(True)
    net.show_plan(plans[0])
    assert len(net.plan_shown) >= 2
    net.show_plan(None)
    assert net.plan_shown == []
    page.network_button.setChecked(False)


def test_live_keys_unit_day_live_off_and_plain_errors_on_the_network(page, qtbot, world, monkeypatch):
    """Audit fixes: a unit's day follows its trains when the network's trains change (and goes when they do);
    while Live is on the time keys, Play and Real time leave the clock alone; Live off takes its speed restrictions
    and panel away; a repeating placing error is logged once; saving errors and a PDF page fault read plainly."""
    import errno

    from rstools import errorlog
    _shown(page, qtbot, world)
    page.network_button.setChecked(True)
    net = page.network
    routes = list(net.net.routes)
    keep = routes[-1]
    net.show_unit("U1", [len(routes) - 1], follow=False)
    net.set_routes([keep] + routes[:-1], page.colours())         # the same train at another place in the list
    assert [net.net.routes[i] for i in net.unit_routes] == [keep] and net.unit_shown == "U1"
    net.set_routes(routes[:-1], page.colours())                   # its train gone: the unit's day goes too
    assert net.unit_routes == [] and net.unit_shown == ""
    net.set_time(net.t + 60)                                      # (no IndexError)
    page._refresh_network()

    class Feed:
        on = True

        def stop(self) -> None:
            self.on = False
    page.feed = Feed()
    t = page.t
    page.step(1)
    page.toggle_play()
    page.play_real_time()
    assert page.t == t and not page.playing and not page.play_timer.isActive()
    net.restrictions = [object()]                                 # (drawn, it would fail: taken off first)
    net.panel.show_train(("ppm",), "Punctuality today", [], [])
    net.panel.show()
    page.show_live(False)
    assert net.restrictions == [] and net.panel.isHidden() and not page.feed.on
    page.feed = None

    wrote: list = []
    monkeypatch.setattr(errorlog, "write", lambda text: wrote.append(text) or "")
    monkeypatch.setattr(errorlog, "_NOTED", set())
    for _ in range(3):
        page._live_spots_in(None, None, RuntimeError("placing failed"))
    assert len(wrote) == 1

    page._table_a_in(None, "failed")
    assert _told(page).startswith("The page could not be shown:") and "failed" not in _told(page)

    from rstools.livefeed import model, report
    one = model.Movement("871A01MB01", "1A01", "TESTA", "1", "arrival", 1765100000, 1765100000, 0)
    monkeypatch.setattr(model, "kept_by_day", lambda *a, **k: iter([[one]]))

    def full(*_a, **_k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(report, "write", full)
    page.late_running()
    qtbot.waitUntil(lambda: page.status.text().startswith("The disk is full"), timeout=10000)
    page.network_button.setChecked(False)


def test_train_markers_are_pointers_with_a_ring_and_can_be_larger():
    """A live train's marker: a round body with a nose the way it goes, a ring of the map text's colour inside the
    map-coloured edge, edge then ring then fill; each kind of marker is drawn once into the dots' picture (the atlas)
    and every train is one square of it, turned the way it heads."""
    import math

    from PySide6.QtGui import QColor

    from tpt_qt.trackmap import scene
    edge, ring, fill = (255, 255, 255), (20, 20, 20), (200, 0, 0)
    pointer = (0.0, 0.0, 5.0, fill, edge, 0.0, ring)
    assert scene.dot_discs(pointer) == [(edge, 8.0), (ring, 6.2), (fill, 5.0)]
    assert scene.dot_discs((30.0, 0.0, 4.0, fill, edge)) == [(edge, 6.0), (fill, 4.0)]
    box = scene.dot_outline(5.0, True).boundingRect()
    assert box.right() == pytest.approx(5.0 * scene.NOSE, abs=0.01) and box.left() == pytest.approx(-5.0, abs=0.01)
    sprites = scene.Sprites()
    sprites.reset(1.0)
    turned = (100.0, 50.0, 5.0, fill, edge, math.pi / 2, ring)
    pts = scene.sprite_points([pointer, (30.0, 0.0, 4.0, fill, edge), turned], sprites)
    assert len(pts) == 3 * 24 and len(sprites.cells) == 2              # (the same kind of marker drawn once)
    u0, v0, u1, v1, half = sprites.cells[(5.0, fill, edge, ring, True)]
    assert half >= 8.0 * scene.NOSE                                     # (room for the edge's nose)
    first = pts[0:24]
    assert (first[0], first[1], first[2], first[3]) == pytest.approx((-half, -half, u0, v0))
    third = pts[48:72]                                                  # turned a quarter: its first corner (the
    assert (third[0], third[1]) == pytest.approx((100.0 + half, 50.0 - half))   # picture's top left) is top right
    image = sprites.image
    n = scene.Sprites.SIZE
    centre = image.pixelColor(int((u0 + u1) / 2 * n), int((v0 + v1) / 2 * n))
    assert (centre.red(), centre.green(), centre.blue()) == fill
    nose = image.pixelColor(int((u0 + u1) / 2 * n + 7.5), int((v0 + v1) / 2 * n))   # (ahead: the fill's nose)
    assert nose.alpha() == 255 and nose != QColor(*edge)


def test_overnight_greys_play_and_a_place_not_found_leaves_nothing_of_the_last(page, qtbot, world):
    """M9: overnight left Play and Speed on, doing nothing. M6: a place that could not be shown kept the last
    place's pages, overview and heading."""
    from rstools.trackmap import style
    _shown(page, qtbot, world)
    assert page.page_box.count() > 0 and page.side_head.text().startswith("At ")
    page.mode.setCurrentText(style.NIGHT_MODE)
    page._mode_changed()
    assert not page.play_button.isEnabled() and not page.speed.isEnabled()
    page.mode.setCurrentText(style.DAY_MODE)
    page._mode_changed()
    assert page.play_button.isEnabled()
    page._view_in((page._req, None, None, None), "Nowhere Town is not in the XML.")
    assert page.page_box.count() == 0 and page.side_head.text() == "" and page.minimap.image is None


def test_the_map_page_fits_a_small_screen_with_a_train_followed(page, qtbot, world):
    """M4: the page could not go narrower than about 1,430 px once an XML was read, and grew to 2,145 px while a
    train was followed (its long journey line, and the follow box as wide as its longest train)."""
    _shown(page, qtbot, world)
    base = page.minimumSizeHint().width()
    assert base < 1300                                 # (fits a 1,366 px screen, and 1080p at 150%)
    page.follow_label.setText("Following 1A23 Brighton to London Victoria: " + "between two places " * 20)
    page.follow_box.addItem("9Z99 " + "a very long train label " * 10)
    page.page_box.addItem("Sussex 25 - BRIGHTON: a very long page name " * 4)
    assert page.minimumSizeHint().width() <= base


def test_a_maps_jobs_result_stays_in_front_when_its_page_is_shown_again(page, qtbot, world):
    _shown(page, qtbot, world)
    page._added_in((["Book X"], [], []), "")
    qtbot.waitUntil(lambda: page.status.text().startswith("Added: Book X. ") and len(page.status.text()) > 20,
                    timeout=30000)


def test_other_operators_from_network_rails_timetable_are_an_option(page, qtbot, world):
    """With no other operators' files, the Other operators' files menu can take them from the timetable Live keeps
    (on the same weekday only); the choice is remembered."""
    _not_near_midnight()
    from rstools.livefeed import schedule
    _shown(page, qtbot, world)
    today = schedule.today()
    assert page.day.currentIndex() == today.weekday()             # (the map opens on today)
    here = page._routes[0].points[0].loc
    schedule.save_day([schedule.Plan("Y1", "6M23", "DB", calls=[
        schedule.Call(here, None, 3 * 3600, None), schedule.Call("ZZZZZZ", 3 * 3600 + 600, None, None)])], today)
    said, set_text = [], page.status.setText                  # (every status line: a later one may follow at once)
    page.status.setText = lambda text: (said.append(text), set_text(text))
    page._fill_others_menu()
    tick = next(a for a in page.others_menu.actions() if a.text().startswith("Use Network Rail's timetable"))
    assert tick.isCheckable() and not tick.isChecked() and not page._other_routes
    tick.setChecked(True)
    qtbot.waitUntil(lambda: bool(page._other_routes), timeout=30000)
    assert [(r.headcode, r.operator) for r in page._other_routes] == [("6M23", "DB")]
    assert page.window_.opts.trackmap_others_national and any("Network Rail's timetable: 1 train" in t for t in said)
    page.day.setCurrentIndex((today.weekday() + 1) % 7)       # another weekday: said, and nothing drawn
    page._day_picked()
    qtbot.waitUntil(lambda: not page._other_routes and any("kept for" in t for t in said), timeout=30000)
    page._fill_others_menu()
    tick = next(a for a in page.others_menu.actions() if a.text().startswith("Use Network Rail's timetable"))
    assert tick.isChecked()
    tick.setChecked(False)
    assert not page.window_.opts.trackmap_others_national


def test_the_kept_maps_are_read_ahead_when_the_page_is_first_shown(world, qtbot, monkeypatch):
    from rstools.trackmap import engine
    began = []
    monkeypatch.setattr(engine, "warm_up", lambda stop=None: began.append(stop) or 0)
    qt_app.make_app()
    w = shell.MainWindow(Options(output_root=str(world)), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    assert not began                                       # not while another tool is shown
    w.show_tool("trackmap")
    qtbot.waitUntil(lambda: len(began) == 1, timeout=10000)
    w.page("trackmap").close_page()
    assert began[0].is_set()                               # (closing the page ends it)


def test_a_big_day_s_network_is_made_in_a_helper_thread(page, qtbot, world, monkeypatch):
    from tpt_qt.trackmap import network as N
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: bool(page._routes), timeout=30000)
    page.network_button.setChecked(True)
    qtbot.waitUntil(lambda: bool(page._plan_routes), timeout=30000)   # (the day before's trains past midnight)
    net = page.network
    routes = list(net.net.routes)
    assert len(routes) > 1
    monkeypatch.setattr(N, "MADE_HERE", 0)
    made = []
    net.networkMade.connect(lambda: made.append(1))
    before = net.net
    net.set_routes(routes[:-1], page.colours())
    assert net.net is before                                  # the shown network stays until the new one is made
    seen = []
    net.when_made(lambda: seen.append(len(net.net.routes)))   # (Show it on the network, Details... wait for it)
    assert not seen
    qtbot.waitUntil(lambda: bool(made), timeout=10000)
    assert seen == [len(routes) - 1]
    net.when_made(lambda: seen.append(0))
    assert seen[-1] == 0                                      # nothing being made: at once
    assert net.net is not before and len(net.net.routes) == len(routes) - 1
    net.set_routes(routes, page.colours())   # asked twice: only the last shown
    net.set_routes(routes[:-1], page.colours())
    qtbot.waitUntil(lambda: len(made) == 2, timeout=10000)
    assert len(net.net.routes) == len(routes) - 1
    import threading                                          # (found in the audit) a big day, a small one made at
    from tpt_qt import workers                                # once, another big one: the first big one finishing
    first, last = threading.Event(), threading.Event()        # first is never shown over the last
    real_build = N.model.build
    hold = {len(routes): first, 2: last}
    monkeypatch.setattr(N.model, "build", lambda r, *a, **k: (len(r) not in hold or hold[len(r)].wait(10))
                        and real_build(r))
    net.set_routes(routes, page.colours())                    # A: big, held
    monkeypatch.setattr(N, "MADE_HERE", 10_000)
    net.set_routes(routes[:1], page.colours())                # B: small, shown at once
    assert len(net.net.routes) == 1
    monkeypatch.setattr(N, "MADE_HERE", 0)
    net.set_routes(routes[:2], page.colours())                # C: big, held
    first.set()                                               # A done first: not shown
    qtbot.wait(300)  # (fixed wait: A's late result must not show, so no condition to wait for)
    assert len(net.net.routes) == 1
    last.set()
    qtbot.waitUntil(lambda: len(net.net.routes) == 2, timeout=10000)
    workers.wait()


def test_the_network_s_data_is_let_go_while_no_map_is_shown(page, qtbot, world, monkeypatch):
    import rstools.network as network_data
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: bool(page._routes), timeout=30000)
    page.network_button.setChecked(True)
    net = page.network
    let_go, woke = [], []
    monkeypatch.setattr(network_data, "release", lambda: let_go.append(1) or 0)
    monkeypatch.setattr(net, "wake", lambda: woke.append(1))
    page._rest_timer.setInterval(10)
    from tpt_qt import workers
    qtbot.waitUntil(lambda: not workers.busy(), timeout=60000)  # (the background map painted: no resting before)
    page.window_.show_tool("stock")                           # another tool shown: after a while, let go
    qtbot.waitUntil(lambda: bool(let_go), timeout=30000)
    assert net._background is None and page._rested
    page.window_.show_tool("trackmap")                        # back: made ready again
    assert woke == [1] and not page._rested


def test_a_national_stretch_zoomed_in_is_drawn_only_along_the_rails(qtbot):
    from tpt_qt.trackmap.network import NetworkView
    qt_app.make_app()
    view = NetworkView()
    qtbot.addWidget(view)
    spots = {"A": (0.0, 0.0), "B": (10.0, 0.0), "C": (0.0, 10.0), "D": (5.0, 5.0)}
    ways = {("A", "B"): [(0.0, 0.0), (5.0, 1.0), (10.0, 0.0)],          # along the rails
            ("A", "C"): None,                                          # no way along the rails
            ("A", "D"): [(0.0, 0.0), (300.0, 0.0), (5.0, 5.0)]}        # only a long way round
    by_place = {v: k for k, v in spots.items()}
    view._finders = lambda: (spots.get, lambda pa, pb: ways.get((by_place[pa], by_place[pb])))
    assert view.national_leg("A", "B") == []                           # not looked for yet: nothing, not straight
    assert ("A", "B") in view._nat_wanted
    assert view.national_leg("B", "A", find=True) == [(10.0, 0.0), (5.0, 1.0), (0.0, 0.0)]
    assert view.national_leg("A", "C", find=True) == []
    assert view.national_leg("A", "D", find=True) == []


def test_audit4_the_network_view_credits_the_map_data_it_draws(qtbot):
    """Audit 4: OpenStreetMap's and Ordnance Survey's terms ask for a credit where their data is shown; the network
    view had none. It is small, in the bottom left corner, and names only what is drawn now."""
    from rstools.network import credits
    from tpt_qt.trackmap.network import NetworkView
    qt_app.make_app()
    view = NetworkView()
    qtbot.addWidget(view)
    view.resize(800, 600)
    view.show()
    qtbot.waitExposed(view)
    qtbot.waitUntil(lambda: view.map.width() > 400)
    view._credit()
    assert view.credit.lines == [] and not view.credit.isVisible()      # (nothing drawn from either)
    view._track_mode = "tracks"                                         # zoomed in: every track round the view
    view._credit()
    assert view.credit.lines == [credits.OSM] and view.credit.isVisible()
    top = view.quick.contentItem().height() - view.credit.height()
    assert view.credit.x() == 0 and view.credit.y() == pytest.approx(top)
    assert view.credit.width() < view.map.width() / 2                   # (small)
    view._track_mode, view.speed_overlay = "", "electric"               # an overlay made from OpenStreetMap
    view.background_on, view.net.north = True, 1.0                      # and the background map under it
    view._credit()
    assert view.credit.lines == [credits.OSM, credits.OS]
    view.speed_overlay = "gradients"
    view._credit()
    assert view.credit.lines == [credits.OS]


def test_live_trains_glide_to_their_new_places_instead_of_jumping(qtbot, monkeypatch):
    from types import SimpleNamespace

    from tpt_qt.trackmap import network as N
    qt_app.make_app()
    view = N.NetworkView()
    qtbot.addWidget(view)
    view.resize(800, 600)
    view.show()
    qtbot.waitExposed(view)
    qtbot.waitUntil(lambda: view.map.width() > 400)
    view.map.set_view(10.0, 100.0, 100.0)                            # (10 px a network unit: (0, 0) in view)
    clock = [100.0]
    monkeypatch.setattr(N.time, "monotonic", lambda: clock[0])

    def spot(key, x, y):
        return SimpleNamespace(x=x, y=y, train=SimpleNamespace(key=key, headcode=key, late=0), heading=None,
                               plan=None, planned=None, speed=0.0)
    view.set_live([spot("1A01", 0.0, 0.0), spot("2B02", 50.0, 0.0)])
    assert view.live_xy(0, clock[0]) == (0.0, 0.0)                   # the first placing: put there
    clock[0] = 101.0
    view.set_live([spot("2B02", 90.0, 0.0), spot("1A01", 2.0, 0.0), spot("3C03", 7.0, 7.0)])
    assert view._glide_timer.isActive()
    assert view.live_xy(1, 101.0) == (0.0, 0.0)                      # from where it was drawn ...
    span = N.GLIDE_SLACK * 1.0                                       # (a little longer than placings come)
    assert view.live_xy(1, 101.0 + span / 2) == pytest.approx((1.0, 0.0))   # ... half way after half of it
    assert view.live_xy(1, 101.0 + span) == pytest.approx((2.0, 0.0))   # ... and there
    assert view.live_xy(0, 101.2) == (90.0, 0.0)                     # moved too far (a new report): put there at once
    assert view.live_xy(2, 101.2) == (7.0, 7.0)                      # new: put there
    full = []
    real_draw = view._draw
    monkeypatch.setattr(view, "_draw", lambda: (full.append(1), real_draw())[1])
    clock[0] = 101.5
    view._glide_step()                                               # a glide's frame: the real trains alone
    assert not full and view._glide_timer.isActive()
    view._base_view = (10.0, 101.0, 100.0, 800.0, 600.0)             # drawn for another view: all of it again
    view._glide_step()
    assert full and view._base_view == view._view_now()
    clock[0] = 102.5
    view._glide_step()
    assert not view._glide_timer.isActive()
    view.map.set_view(0.1, 100.0, 100.0)                             # zoomed out: a move under a pixel ...
    clock[0] = 103.5
    view.set_live([spot("1A01", 4.0, 0.0)])
    assert view.live_xy(0, 103.5) == (4.0, 0.0) and not view._glide_timer.isActive()   # ... not glided
    view.map.set_view(10.0, 5000.0, 5000.0)                          # out of view at both ends: not glided
    clock[0] = 104.5
    view.set_live([spot("1A01", 6.0, 0.0)])
    assert not view._glide_timer.isActive()
    view.map.set_view(10.0, 100.0, 100.0)
    view.live_glide = False                                          # (Show: not moved smoothly): put there at once
    view.set_live([spot("1A01", 6.0, 0.0)])
    clock[0] = 105.5
    view.set_live([spot("1A01", 8.0, 0.0)])
    assert view.live_xy(0, 105.5) == (8.0, 0.0) and not view._glide_timer.isActive()
    view.set_live([])
    assert view.live == [] and not view._glide_timer.isActive()


def test_the_networks_details_are_sorted_in_a_helper_thread_the_first_time(qtbot, monkeypatch):
    import threading

    from rstools.network import model
    from tpt_qt.trackmap import network as N
    made, asked, drawn, go = [False], [], [], threading.Event()

    def make(net, apart=False):
        asked.append(threading.current_thread() is threading.main_thread())
        go.wait(5)
        made[0] = True
    monkeypatch.setattr(model, "detail_made", lambda net: made[0])
    monkeypatch.setattr(model, "make_detail", make)
    monkeypatch.setattr(model, "detail_in", lambda *a, **k: (drawn.append(1), model.Detail())[1])
    qt_app.make_app()
    view = N.NetworkView()
    qtbot.addWidget(view)
    view.net.places["A"] = (0.0, 0.0)
    view.map.set_view(model.POINTS_FROM * 2, 0.0, 0.0)                # zoomed in far enough for points and signals
    view._draw()
    view._draw()                                                       # (asked for once, however often drawn)
    qtbot.waitUntil(lambda: bool(asked))
    assert asked == [False] and not drawn                              # sorting in a helper, not drawn yet
    go.set()
    qtbot.waitUntil(lambda: bool(drawn), timeout=5000)                 # sorted: drawn then
    assert asked == [False] and not view._detail_making


def test_labels_keep_their_size_and_place_while_the_map_zooms():
    """Zooming, the overlay's words, dots and boxes stay their own size, each at its point on the map (a name stays
    beside its station's dot); lines follow the map. Only moved, nothing is placed again."""
    from tpt_qt.trackmap import scene
    items = ([([(10.0, 10.0), (20.0, 10.0)], 3.0, (1, 2, 3))],
             [(0.0, 0.0, 10.0, 4.0, (1, 1, 1), None, 1)],
             [(50.0, 50.0, 6.0, (9, 9, 9), None)],
             [(120.0, 100.0, "Brighton", 11, (0, 0, 0), True, 100.0, 100.0), (30.0, 30.0, "7", 9, (0, 0, 0), False)],
             [], [(60.0, 40.0, "1A23", 9, (0, 0, 0), True, 50.0, 50.0)])
    polys, boxes, dots, words, _moving, tags = scene._placed_for(items, 2.0, 5.0, -5.0)
    assert polys[0][0] == [(25.0, 15.0), (45.0, 15.0)] and polys[0][1] == 3.0
    x0, y0, x1, y1 = boxes[0][:4]
    assert (x1 - x0, y1 - y0) == (10.0, 4.0) and ((x0 + x1) / 2, (y0 + y1) / 2) == (15.0, -1.0)
    assert dots[0][:3] == (105.0, 95.0, 6.0)
    assert words[0] == (225.0, 195.0, "Brighton", 11, (0, 0, 0), True)          # (20 px right of its dot, still)
    assert words[1] == (65.0, 55.0, "7", 9, (0, 0, 0), False)
    assert tags[0][:2] == (115.0, 85.0) and len(tags[0]) == 6


def test_the_overlay_follows_a_pan_by_the_gpu_and_a_zoom_item_by_item(qtbot):
    from PySide6.QtGui import QMatrix4x4

    from tpt_qt.trackmap import scene
    layer = scene.OverlayLayer()
    layer.set_items([], [], [(50.0, 50.0, 6.0, (9, 9, 9), None)], [(80.0, 50.0, "X", 9, (0, 0, 0), True, 50.0, 50.0)],
                    view=(1.0, 0.0, 0.0))
    layer.follow(1.0, 30.0, 0.0)                                       # (a pan: a transform, the items as given)
    assert layer._items[2][0][:2] == (50.0, 50.0) and layer.matrix != QMatrix4x4()
    layer.follow(2.0, 0.0, 0.0)                                        # (a zoom: each item where its point is)
    assert layer.matrix == QMatrix4x4() and layer._items[2][0][:3] == (100.0, 100.0, 6.0)
    assert layer._items[3][0][:2] == (130.0, 100.0)
    layer.follow(1.0, 0.0, 0.0)                                        # (back where drawn: as given again)
    assert layer._items[2][0][:2] == (50.0, 50.0) and layer._items[3][0] == (80.0, 50.0, "X", 9, (0, 0, 0), True)


def test_a_train_labels_box_words_and_leader_stay_by_its_train_while_zooming():
    from tpt_qt.trackmap import scene
    box = (90.0, 40.0, 130.0, 60.0, (1, 1, 1), (2, 2, 2), 1, 100.0, 100.0)          # (held at its train, 100, 100)
    leader = ([(100.0, 100.0), (110.0, 50.0, 100.0, 100.0)], 1, (3, 3, 3), True)
    items = ([leader], [box], [], [(110.0, 50.0, "1A23", 11, (0, 0, 0), True, 100.0, 100.0)], [], [])
    polys, boxes, _dots, words, _m, _t = scene._placed_for(items, 2.0, 0.0, 0.0)
    assert boxes[0][:4] == (190.0, 140.0, 230.0, 160.0)                             # (50 px above it, still)
    assert polys[0][0] == [(200.0, 200.0), (210.0, 150.0)] and words[0][:2] == (210.0, 150.0)
    assert scene._plain_polys([leader])[0][0] == [(100.0, 100.0), (110.0, 50.0)]
    assert scene._box_points([box])                                                 # (drawn with its anchor)


def test_the_page_names_keep_their_place_and_settled_size_while_zooming(qtbot):
    from PySide6.QtQuick import QQuickView

    from rstools.trackmap import style
    from tpt_qt.trackmap import scene
    view = QQuickView()
    view.resize(300, 200)
    layer = scene.TextLayer(view.contentItem())
    layer.sizer = style.map_font_size
    px = style.map_font_px(4.5, 2.0)
    layer.set_labels([(40.0, 45.0, "Brighton", px * 0.75 / 2.0, (0, 0, 0), 50.0, 50.0, 4.5)], 2.0)
    layer.set_view(2.0, 0.0, 0.0)
    view.show()
    qtbot.waitUntil(lambda: bool(layer._holders), timeout=10000)
    holder = layer._holders[0][0]
    layer._place(4.0)                                         # (zoomed twice as far: at its point, its size there)
    m = holder.matrix()
    assert (m.column(3).x(), m.column(3).y()) == pytest.approx((200.0, 200.0))
    assert m.column(0).x() == pytest.approx(style.map_font_size(4.5, 4.0) / px)
    view.close()
    view.deleteLater()

def test_the_train_panels_times_are_never_cut_short(qtbot):
    from tpt_qt.trackmap.trainpanel import TrainPanel
    panel = TrainPanel()
    qtbot.addWidget(panel)
    rows = [("Clacton-on-Sea", "2", "18:05", "", ""), ("Thorpe-le-Soken", "1", "18:13 - 18:14", "18:16", "3 min late")]
    panel.show_train(("live", "x"), "1N55", ["Greater Anglia"], rows, 1)
    head, metrics = panel.table.horizontalHeader(), panel.table.fontMetrics()
    for j, text in ((2, "18:13 - 18:14"), (4, "3 min late")):
        assert head.sectionSize(j) >= metrics.horizontalAdvance(text) + 16
    assert panel.minimumWidth() >= 430


def test_a_track_diagram_opens_without_a_plan_and_a_real_trains_menu(page, qtbot, world, monkeypatch):
    """With no Attune XML (Live's usual case for a planner without one to hand), a place's track diagram still
    opens, found among every station's names, without the plan's units; opened from the network it is that place's
    page too. A real train drawn on a page has a menu of its own: on the network, and its headcode copied."""
    from rstools.livefeed.model import LiveTrain
    assert page.xml.text() == ""
    page.place.setCurrentText("Brighton")
    page.show_place()
    qtbot.waitUntil(lambda: page.view is not None or "No page" in page.status.text(), timeout=30000)
    assert page.view is not None and page.page_box.count() >= 1, page.status.text()
    assert page.window_.opts.trackmap_xml == "" and page.loading.isHidden()
    assert page.scene is None or not page.scene.trains          # (no plan: no units)
    assert page._has_page("Brighton")
    page.network_button.setChecked(True)
    assert page.network_shown()
    page._open_from_network("Brighton")
    qtbot.waitUntil(lambda: not page.network_shown() and page.view is not None, timeout=30000)
    assert page.place.currentText() == "Brighton" and page._from_network == "Brighton"
    tr = LiveTrain("2C08", 100.0, area="TB", berth="0273")
    texts = [a.text() for a in page.live_menu_for(tr).actions()]
    assert texts == ["2C08 (live)", "Show it on the network", "Copy its headcode"]
    page._live_boxes = [(10.0, 10.0, 60.0, 30.0, tr)]               # (as drawn at its signal)
    assert page._live_train_under(30.0, 20.0) is tr and page._live_train_under(200.0, 20.0) is None
    page.live_on_network(tr)
    assert page.network_shown() and page.network._live_wanted == "2C08"   # (shown once it is placed)
    assert page.status.text().startswith("2C08 (live) on the network")
    page.live_on_diagram(tr)                                         # (Live off: its berths are not known yet)
    assert "not known yet" in page.status.text()


def test_the_loading_bar_says_what_is_still_being_got_ready(page, qtbot, world, monkeypatch):
    """Reading the XML fills the loading bar as the file is read; opening the network shows each piece still being
    made (the railway, the background map, the trains' booked tracks) as a share of the whole, and goes when all
    are done."""
    from tpt_qt.trackmap import window as W
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: not page.loading.isHidden() or page.place.count() > 0, timeout=30000)
    qtbot.waitUntil(lambda: page.place.count() > 0, timeout=30000)
    assert page.loading.isHidden()
    page._places_req += 1                                            # (a read under way: its progress shown)
    page._loading_set("xml", "Reading plan.xml", 0.0)
    page._xml_loading(page._places_req, 0.4)
    assert page.loading.words.text() == "Reading plan.xml" and page.loading.bar.value() == 400
    page._xml_loading(page._places_req - 1, 0.9)                     # (an older read's: not shown)
    assert page.loading.bar.value() == 400
    page._loading_end("xml")
    assert page.loading.isHidden()
    page.network_button.setChecked(True)
    net = page.network
    qtbot.waitUntil(lambda: not net.busy(), timeout=30000)
    busy = ["background", "booked"]
    monkeypatch.setattr(net, "busy", lambda: list(busy))
    page._net_seen = set()                                           # (the real opening's pieces forgotten)
    page._network_loading()
    assert not page.loading.isHidden() and page.loading.words.text() == "Drawing the background map"
    assert page.loading.bar.maximum() == 1000 and page.loading.bar.value() == 0
    busy[:] = ["booked"]
    page._network_loading()
    assert page.loading.words.text() == "Putting the trains on their booked tracks"
    assert page.loading.bar.value() == 333 and page._load_timer.isActive()
    busy[:] = []
    for _ in range(W.LOAD_GRACE):
        page._network_loading()
    assert page.loading.isHidden() and not page._load_timer.isActive()


def test_the_key_has_a_tick_box_for_each_operator_that_shows_or_hides_its_trains(page, qtbot, world):
    """The key under the map: a tick box for each operator with trains on the map (the plan's GTR brands first, then the
    other operators, a freight company named from its service code); unticking one hides its trains on the page and
    the network, and is remembered; right-click for only one; Show all brings every one back."""
    _not_near_midnight()
    from types import SimpleNamespace as NS

    from rstools import trackmap
    from rstools.livefeed import schedule
    from rstools.trackmap import operators as ops
    _shown(page, qtbot, world)
    key = page.key
    assert [b.text() for b in key.ticks.values()] == ["Southern", "Gatwick Express"]    # (only the plan's brands)
    assert all(not b.icon().isNull() for b in key.ticks.values())            # (in the trains' colours)
    today = schedule.today()
    here = page._routes[0].points[0].loc
    schedule.save_day([schedule.Plan("Y1", "6M23", "ZZ", calls=[
        schedule.Call(here, None, 3 * 3600, None), schedule.Call("ZZZZZZ", 3 * 3600 + 600, None, None)],
        service="51464580")], today)                                       # (GB Railfreight's service code)
    page._fill_others_menu()
    next(a for a in page.others_menu.actions() if a.text().startswith("Use Network Rail's timetable")).trigger()
    qtbot.waitUntil(lambda: "GB Railfreight" in key.ticks, timeout=30000)
    assert key.ticks["GB Railfreight"].text() == "GB Railfreight"
    page._draw_units()
    brands = {ops.brand_key(trackmap.style.operator_of(tr.stands[0], page._ops)) for tr in page.scene.trains}
    gone = sorted(brands)[0]
    key.ticks[gone].setChecked(False)
    assert page.window_.opts.trackmap_hidden_operators == [gone] and key.all_button.isVisibleTo(page)
    assert all(ops.brand_key(trackmap.style.operator_of(tr.stands[0], page._ops)) != gone
               for tr in page.scene.trains)
    page.network_button.setChecked(True)
    net = page.network
    assert net.hidden_ops == {gone} and net.spots is not None
    assert all(ops.route_key(net.net.routes[s.index]) != gone for s in net.spots)
    spots = [NS(plan=NS(operator="SN", service="")), NS(plan=NS(operator="ZZ", service="51464580")), NS(plan=None)]
    page._ops_hidden({"GB Railfreight"})
    assert [s.plan and s.plan.operator for s in page._without_hidden(spots)] == ["SN", None]
    menu = key.menu_for("GB Railfreight")
    assert [a.text() for a in menu.actions()] == ["Show only GB Railfreight", "Show all"]
    menu.actions()[0].trigger()
    assert set(page._hidden_ops) == set(key.ticks) - {"GB Railfreight"}
    assert not any(b.isChecked() for k, b in key.ticks.items() if k != "GB Railfreight")
    key.all_button.click()
    assert not page._hidden_ops and not page.window_.opts.trackmap_hidden_operators and not net.hidden_ops
    assert all(b.isChecked() for b in key.ticks.values()) and not key.all_button.isVisibleTo(page)
    page.network_button.setChecked(False)


def test_the_loading_bar_names_everything_still_loading_after_what_it_shows(page, qtbot, world, monkeypatch):
    """Several things loading at once: the bar shows the first and names the rest; each goes from the list as it
    is done. Other operators' trains, the page as drawn, Section 4, today's timetable and the network's details
    each have their place on it."""
    page._loading_set("xml", "Reading plan", 0.5)
    page._loading_set("others", "Reading other operators' trains")
    page._loading_set("timetable", "Reading today's timetable")
    assert page.loading.words.text() == ("Reading plan. Still loading: other operators' trains, today's timetable")
    page._loading_end("xml")
    assert page.loading.words.text() == "Reading other operators' trains. Still loading: today's timetable"
    page._loading_end("others")
    page.feed = type("Feed", (), {"on": True})()
    page._live_state("Timetable read: 3 trains today across Great Britain.")
    assert page.loading.isHidden()
    page.feed = None
    page._live_state("Reading today's timetable...")                    # (Live off: nothing)
    assert page.loading.isHidden()
    page.network_button.setChecked(True)
    net = page.network
    qtbot.waitUntil(lambda: not net.busy(), timeout=30000)
    net._detail_making = True
    assert "detail" in net.busy()
    page._net_seen = set()
    page._network_loading()
    assert page.loading.words.text().startswith("Sorting the signals, points and platforms")
    net._detail_making = False
    page.network_button.setChecked(False)


def test_the_key_keeps_to_two_lines_and_puts_the_other_operators_in_its_menu(qtbot):
    """Every operator in Great Britain in the key: two lines of tick boxes, the rest under 'N more', in groups,
    ticked or unticked there; Show all comes when any is hidden."""
    from rstools.trackmap import operators as ops
    from tpt_qt.trackmap.opkey import OperatorKey
    qt_app.make_app()
    key = OperatorKey()
    qtbot.addWidget(key)
    key.resize(900, 200)
    key.show()
    said = []
    key.changed.connect(said.append)
    keys = ops.key_order(list(ops.NATIONAL))
    key.set_items([(k, ops.key_name(k), ops.NATIONAL[k][1]) for k in keys], [])
    shown = [k for k, b in key.ticks.items() if not b.isHidden()]
    assert shown and key.overflow and set(shown) | set(key.overflow) == set(keys)
    assert key.more_button.isVisibleTo(key) and key.more_button.text() == f"{len(key.overflow)} more"
    assert not key.all_button.isVisibleTo(key)
    assert key.heightForWidth(900) <= 3 * key.ticks[shown[0]].sizeHint().height()
    key._fill_more()
    acts = [a for a in key.more_menu.actions() if a.isCheckable()]
    assert [a.text() for a in acts] == [ops.key_name(k) for k in key.overflow] and all(a.isChecked() for a in acts)
    sections = [a.text() for a in key.more_menu.actions() if a.isSeparator() and a.text()]
    assert "Freight" in sections and "Charter and heritage" in sections
    acts[-1].setChecked(False)
    assert said[-1] == {key.overflow[-1]} and key.all_button.isVisibleTo(key)
    key.show_all()
    assert said[-1] == frozenset() and not key.all_button.isVisibleTo(key)
    key.set_items([(k, ops.key_name(k), ops.NATIONAL[k][1]) for k in keys[:4]], [])     # (a few: all shown)
    assert not key.overflow and not key.more_button.isVisibleTo(key)
    assert all(not b.isHidden() for b in key.ticks.values())


# ------------------------------------------------------------------------------------------- audit 4
def test_audit4_map_windows_close_with_the_main_window(page, qtbot):
    """Audit 4: a map in a window of its own kept the app running (and a downloaded update waiting) after the main
    window closed."""
    from tpt_qt.trackmap import window as W
    from tpt_qt.widgets import alive
    win = W.open_window(page.window_)
    qtbot.addWidget(win)
    qtbot.waitExposed(win)
    page.window_.close()
    qtbot.waitUntil(lambda: not alive(win) or not win.isVisible(), timeout=5000)
    assert win not in W._OPEN


def test_audit4_closing_a_map_window_mid_job_stops_it_and_frees_the_other_maps(page, qtbot):
    """Audit 4: a Maps job running in a window that was closed greyed the Maps jobs on every map until restart,
    and ran on to its end."""
    import threading
    import time
    from tpt_qt.trackmap import window as W
    win = W.open_window(page.window_)
    qtbot.addWidget(win)
    qtbot.waitExposed(win)
    began, saw_stop = threading.Event(), []

    def job(progress, stop):
        began.set()
        for _ in range(1000):
            if stop():
                saw_stop.append(1)
                break
            time.sleep(0.01)                                    # (the fake helper's own work, off the window's thread)
        return [], []
    try:
        win.page._maps_work("untrimmed", "Reading the trimmed track maps again...", job)
        assert began.wait(5) and W._UPKEEP["busy"]
        win.close()
        qtbot.waitUntil(lambda: not W._UPKEEP["busy"], timeout=10000)
        assert saw_stop
        page._maps_work("untrimmed", "Reading...", lambda progress, stop: ([], []))
        assert "still running" not in page.status.text()
        qtbot.waitUntil(lambda: not page.job.isVisible(), timeout=10000)
    finally:
        W._UPKEEP["busy"] = False


def test_audit4_a_maps_job_stopped_as_it_saves_ends_with_its_bar(page, qtbot):
    """A Maps job stopped just as a map takes its name (fsutil's before_save) ends there; its bar and Stop went
    with no word, as ('stopped',) had no handler."""
    import threading
    from rstools import cancel
    from tpt_qt.trackmap import window as W
    go = threading.Event()

    def job(progress, stop):
        progress(0.5, "Reading Brighton again...")
        go.wait(10)
        cancel.before_save()                               # (a stopped run ends here, as a map would be saved)
        return [], []
    try:
        page._maps_work("untrimmed", "Reading the trimmed track maps again...", job)
        qtbot.waitUntil(lambda: "Brighton" in page.status.text(), timeout=10000)
        page.job.stop.click()
        go.set()
        qtbot.waitUntil(lambda: not page.job.isVisible(), timeout=10000)
        assert page.status.text().startswith("Stopped: the maps not yet read are kept as they were")
        qtbot.waitUntil(lambda: not W._UPKEEP["busy"], timeout=5000)
    finally:
        go.set()
        W._UPKEEP["busy"] = False


def test_audit4_space_and_up_down_go_to_a_focused_control_not_the_map(page, qtbot, world, monkeypatch):
    """Audit 4: on the track map page Space toggled Play over a focused button or tick box, and Up and Down panned
    the map over a focused box or the side table. Left and Right still step the time."""
    from PySide6.QtGui import QShortcut
    from PySide6.QtWidgets import QApplication
    _shown(page, qtbot, world)                                  # (the play controls are greyed until a place shows)
    assert page.speed.isEnabled()
    keys = {sc.key().toString(): sc for sc in page.findChildren(QShortcut)}
    focus = {"on": page.side_button}
    monkeypatch.setattr(QApplication, "focusWidget", staticmethod(lambda: focus["on"]))
    before, playing = page.side_button.isChecked(), page.playing
    keys["Space"].activated.emit()
    assert page.side_button.isChecked() != before and page.playing == playing
    page.side_button.setChecked(before)
    panned: list = []
    monkeypatch.setattr(page, "_pan", lambda dx, dy: panned.append((dx, dy)))
    keys["Up"].activated.emit()                                 # (a button does not use Up: the map pans)
    assert panned == [(0, 60)]
    page.speed.setCurrentIndex(0)
    focus["on"] = page.speed
    keys["Down"].activated.emit()
    assert page.speed.currentIndex() == 1
    keys["Up"].activated.emit()
    assert page.speed.currentIndex() == 0 and panned == [(0, 60)]


def test_audit4_files_dropped_on_either_map_are_kept_and_used(page, qtbot, world, monkeypatch):
    """Audit 4: a drop on the network view was accepted and then ignored; a drop on the track map skipped the
    Imported files copy."""
    from tpt_qt import widgets
    kept: list = []
    monkeypatch.setattr(widgets, "keep", lambda paths: kept.append(list(paths)))
    notes = str(world / "notes.docx")
    page.map.filesDropped.emit([notes])
    assert kept == [[notes]] and "not: notes.docx" in _told(page)
    page.show_network(True)
    page.status.setText("")
    page.network.map.filesDropped.emit([notes])
    assert kept[-1] == [notes] and "not: notes.docx" in _told(page) and not page.said
    page.network_button.setChecked(False)


def test_audit4_delay_files_can_be_stopped_show_their_progress_and_plain_errors(page, qtbot, tmp_path, monkeypatch):
    """Network 7 and window 7: a large delay file could not be stopped (nor its progress seen), and a file that
    could not be opened showed '[Errno 2] ...'."""
    import threading
    from rstools.mapdata import delays
    page.show_delays([str(tmp_path / "gone.csv")])
    qtbot.waitUntil(lambda: _told(page).startswith("The delays could not be shown."), timeout=30000)
    assert "The delay file could not be read: " in _told(page) and "Errno" not in _told(page) and not page.said
    released = threading.Event()

    def slow(paths, stop=lambda: False, progress=lambda n: None):
        progress(50000)
        for _ in range(500):
            if stop():
                raise delays.DelayFileError("Stopped.")
            released.wait(0.02)
        return delays.Delays()
    monkeypatch.setattr(delays, "read", slow)
    page.show_delays([str(tmp_path / "big.csv")])
    qtbot.waitUntil(lambda: "50,000 rows" in page.status.text(), timeout=10000)
    assert page.delays_job.isVisible() and page.delays_job.stop.isEnabled() and not page.q.stopping
    page.delays_job.stop.click()
    qtbot.waitUntil(lambda: page.status.text() == "Stopped: no delays were shown.", timeout=10000)
    assert not page.delays_job.isVisible() and not page.said and not _told(page)
    page.network_button.setChecked(False)


def test_audit4_the_late_running_report_reads_each_kept_day_once(page, qtbot, monkeypatch, tmp_path):
    from rstools.livefeed import model, report
    read: list = []

    def kept_by_day(folder=None, *, stop=lambda: False):
        for day in "abc":
            read.append(day)
            yield [model.Movement(f"871A0{day}MB01", "1A01", "TESTA", "1", "arrival", 1765100000, 1765100000, 0)]
    monkeypatch.setattr(model, "kept_by_day", kept_by_day)
    monkeypatch.setattr(report, "write", lambda path, secs: path)
    monkeypatch.setattr(page.window_, "open_outputs", lambda *a, **k: None)
    page.late_running()
    qtbot.waitUntil(lambda: page.status.text().startswith("Saved to"), timeout=10000)
    assert read == ["a", "b", "c"]


def test_audit4_a_printed_map_is_headed_with_the_time_as_a_clock_shows_it(page, qtbot, world):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QFont, QImage
    _shown(page, qtbot, world)
    page.set_time(8 * 3600 + 30 * 60)
    assert "0830" in page.default_stem() and ":" not in page.default_stem()

    class Painter:
        def __init__(self):
            self.texts, self._font = [], QFont()

        def viewport(self):
            return QRect(0, 0, 800, 600)

        def font(self):
            return self._font

        def setFont(self, font):
            self._font = font

        def __getattr__(self, _name):                    # (whatever else is drawn: not looked at here)
            return lambda *a, **k: None

        def fontMetrics(self):
            from PySide6.QtGui import QFontMetrics
            return QFontMetrics(self._font)

        def drawText(self, rect, flags, text):
            self.texts.append(text)

        def drawImage(self, *a):
            pass
    painter = Painter()
    page._paint_page(painter, QImage(40, 30, QImage.Format.Format_RGB32))
    assert painter.texts and "08:30" in painter.texts[0] and "Brighton" in painter.texts[0]


def test_audit4_a_speed_check_leaves_nothing_behind(page, qtbot):
    from PySide6.QtCore import QCoreApplication, QEvent
    from tpt_qt.trackmap import speedcheck
    from tpt_qt.widgets import alive
    check = speedcheck.SpeedCheck(page, lambda phases, graphics: None)
    check.stop()
    QCoreApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
    assert not alive(check) and not page.findChildren(speedcheck.SpeedCheck)


def test_audit4_a_reference_file_not_fetched_is_said_in_plain_words():
    """Live's SMART or CORPUS fetch failing said nothing (an HTTPException never reached the window); the download
    now raises OSError, said here in its own words, or plainly when the network could not be reached."""
    from tpt_qt.trackmap.live import fetch_problem
    said = fetch_problem("SMART", OSError("Network Rail's server did not answer properly. Try again later."))
    assert said.startswith("Network Rail's SMART file could not be fetched: Network Rail's server did not answer")
    said = fetch_problem("CORPUS", ConnectionResetError(10054, "An existing connection was forcibly closed"))
    assert "could not be reached" in said and "10054" not in said
    from types import SimpleNamespace
    from tpt_qt.trackmap.live import LiveFeed
    told: list = []
    live = SimpleNamespace(set_ref=lambda ref: None)
    feed = SimpleNamespace(live=live, stateChanged=SimpleNamespace(emit=told.append))
    LiveFeed._ref_in(feed, SimpleNamespace(tiplocs={}), live, "", said)
    assert told == [said]                                   # (not 'Add the files in Settings', as if none chosen)

# ------------------------------------------------------------------------------------------------- UI overhaul
def test_overhaul_a_planned_trains_menu_is_made_by_a_function(page, qtbot, world):
    """Menus are made by a function that returns the QMenu, so they are tested without being shown."""
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    i = page._hit[0][0]
    texts = [a.text() for a in page.train_menu_for(i).actions()]
    assert any(t.startswith("Follow ") and t.endswith(" through its journey") for t in texts)
    assert page.following is None and page.train_menu_for(None).isEmpty()


def test_overhaul_the_weather_is_fetched_outside_the_placing_and_said_in_its_own_words(page, qtbot):
    """The Met Office's feeds were fetched inside the placing, holding the placer's lock, and a failure showed as
    'Unexpected error'. Now they are fetched first in a helper thread of their own; one region not reached ends the
    rest, and the failure is said in the Met Office's words."""
    import urllib.error
    asked = []

    def offline(req, timeout=0):
        asked.append(req.full_url)
        raise urllib.error.URLError(OSError(11001, "getaddrinfo failed"))
    with page._placer_lock:                                   # (held: a fetch inside the placing would wait)
        page.show_weather(offline)
        qtbot.waitUntil(lambda: bool(asked), timeout=20000)
    qtbot.waitUntil(lambda: page.status.text().startswith("The weather warnings could not be shown"), timeout=20000)
    assert page.status.text() == ("The weather warnings could not be shown: The Met Office could not be reached. "
                                  "Check this PC is online, then try again.")
    assert len(asked) == 1 and "weather" not in page._loads
    page.network_button.setChecked(False)


def test_overhaul_punctuality_reads_the_kept_days_outside_the_placing(page, qtbot, monkeypatch):
    from rstools.mapdata import punctuality
    read = []
    monkeypatch.setattr(punctuality, "tallies", lambda stop=lambda: False: read.append(stop) or ({}, ""))
    with page._placer_lock:
        page.show_lateness()
        qtbot.waitUntil(lambda: bool(read), timeout=20000)
    qtbot.waitUntil(lambda: "kept" in page.status.text(), timeout=60000)
    assert page.status.text().startswith("No live times are kept yet")
    page.network_button.setChecked(False)


def test_overhaul_flood_warnings_stop_when_taken_off(page, qtbot, monkeypatch):
    """The flood areas (up to 150 lookups) were asked with no stop: taking the layer off now stops them."""
    import threading
    import time

    from rstools.mapdata import floods
    began, stopped = threading.Event(), threading.Event()

    def fetch(opener=None, cache="", timeout=30.0, stop=lambda: False):
        began.set()
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if stop():
                stopped.set()
                break
            time.sleep(0.02)                                    # (the fake helper's own work, off the window's thread)
        return [], {}
    monkeypatch.setattr(floods, "fetch", fetch)
    page.show_floods()
    qtbot.waitUntil(began.is_set, timeout=20000)
    page.clear_layer("floods")
    qtbot.waitUntil(stopped.is_set, timeout=5000)
    page.network_button.setChecked(False)


def test_overhaul_the_warm_ups_wait_for_the_maps_first_frame(page, qtbot, monkeypatch):
    """Started with the page, the network's and the kept maps' warm-ups held Python from the scene graph (the first
    frame came 942 ms after the click, not 363 ms): they now start just after the map's first frame."""
    from rstools.network import model as network_model
    from rstools.trackmap import engine
    started = []
    monkeypatch.setattr(network_model, "warm", lambda: started.append("network"))
    monkeypatch.setattr(engine, "warm_up", lambda stop: started.append("maps"))
    page._warm_waiting = page._warm_soon = False
    page._start_up()
    assert started == []
    page.quick.update()
    qtbot.waitUntil(lambda: sorted(started) == ["maps", "network"], timeout=10000)


def test_overhaul_the_xml_box_looks_at_the_disk_once_typing_stops(page, qtbot, world, monkeypatch):
    from rstools.trackmap import otherops
    looked = []
    real = otherops.vpt_beside
    monkeypatch.setattr(otherops, "vpt_beside", lambda xml: looked.append(xml) or real(xml))
    xml = str(world / "plan.xml")
    for typed in (xml[:5], xml[:-4], xml):
        page.xml.setText(typed)
    assert looked == []                                       # (nothing looked at for each key)
    qtbot.waitUntil(lambda: page.place.count() > 0, timeout=30000)
    assert looked == [xml]


def test_overhaul_a_report_not_saved_names_the_output_folder_in_settings(page, qtbot, world, monkeypatch):
    """The map's reports go to the output folder in Settings > General (Downloads when blank), said by that name
    when a report cannot be saved there (4.37: it was Stock Tools' Save to folder)."""
    import errno

    from rstools.livefeed import model, report
    one = model.Movement("871A01MB01", "1A01", "TESTA", "1", "arrival", 1765100000, 1765100000, 0)
    monkeypatch.setattr(model, "kept_by_day", lambda *a, **k: iter([[one]]))

    def fail(*a, **k):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(report, "write", fail)
    page.late_running()
    qtbot.waitUntil(lambda: "could not be saved" in page.status.text(), timeout=20000)
    assert page.status.text() == (f"The late running report could not be saved in {world}. Check that folder can be "
                                  "written to, or choose another as the output folder in Settings > General.")


def test_overhaul_lives_files_end_at_the_first_failure_every_fetch_would_meet(monkeypatch):
    """Network Rail not reached for SMART: CORPUS is not asked for too (each waited up to 2 minutes), and both are
    said in plain words, never 'Unexpected error'."""
    import threading
    from types import SimpleNamespace

    from rstools.livefeed import download, model
    from tpt_qt.trackmap.live import LiveFeed
    asked, items = [], []

    def reference(email, password, kind, stop=None):
        asked.append(kind)
        raise download.GiveUp(download.UNREACHABLE)
    monkeypatch.setattr(download, "reference", reference)
    monkeypatch.setattr(model.Reference, "read", staticmethod(lambda smart, corpus: SimpleNamespace()))
    feed = SimpleNamespace(q=SimpleNamespace(put=items.append))
    live = object()
    LiveFeed._read_ref(feed, "me@example.com", "pw", "", "", live, threading.Event())
    assert asked == ["SMART"]
    ref = next(i for i in items if i[0] == "ref")
    assert ref[3] == "" and "could not be reached" in ref[4] and "CORPUS file was not fetched either" in ref[4]


def test_overhaul_lives_timetable_not_fetched_is_said_in_its_own_words(monkeypatch):
    import datetime as dt
    import threading
    from types import SimpleNamespace

    from rstools import errorlog
    from rstools.livefeed import download, schedule
    from tpt_qt.trackmap.live import LiveFeed
    logged, items = [], []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    monkeypatch.setattr(schedule, "load_day", lambda day: None)

    def refused(*a, **k):
        raise download.GiveUp("Network Rail refused the download (401). Check the account in Settings > Accounts "
                              "and keys.")
    monkeypatch.setattr(schedule, "fetch", refused)
    feed = SimpleNamespace(q=SimpleNamespace(put=items.append), _halt=threading.Event())
    LiveFeed._timetable(feed, "me@example.com", "pw", object(), dt.date(2026, 12, 12), threading.Event())
    plans = next(i for i in items if i[0] == "plans")
    assert plans[3] == "Network Rail refused the download (401). Check the account in Settings > Accounts and keys."
    assert logged == []


def test_live_off_while_the_helper_places_is_not_logged_as_an_error(monkeypatch):
    """Switching Live off (or closing the window) while Live's helper process was placing the trains went in
    error.log as 'Live trains' helper process stopped' every time (six times in a planner's own log, 4.35-4.37):
    the helper closed on purpose is not a failure. The trains are placed in the app, as before; a real failure is
    still logged."""
    from types import SimpleNamespace

    from rstools import errorlog
    from rstools.livefeed import placing
    from tpt_qt.trackmap.live import LiveFeed
    logged: list = []
    monkeypatch.setattr(errorlog, "note_once", lambda *a: logged.append(a))
    here = SimpleNamespace(spots=lambda *a, **k: ["placed here"], marks=lambda *a, **k: None)

    def feed(error):
        def place(job):
            raise error
        apart = SimpleNamespace(gave_up=False, ready=lambda: True, place=place, job=lambda *a: None)
        return SimpleNamespace(trains=lambda: [], plans={}, bad=set(), live=None, signalling=lambda: [],
                               steps=lambda: None, apart=apart, smooth=False, placing=here)
    assert LiveFeed.spots_and_marks(feed(placing.HelperClosed("ended")), None, 0.0) == (["placed here"], None)
    assert logged == []
    LiveFeed.spots_and_marks(feed(OSError("crashed")), None, 0.0)
    assert len(logged) == 1


def test_closing_the_map_stops_the_networks_background_work(qtbot):
    """4.37.22: when its page closes, the network view's helper threads stop where they are (the background's shapes,
    the trains' booked tracks and the wait between them), not up to 11 s after the window has gone."""
    from tpt_qt.trackmap import basemap
    from tpt_qt.trackmap.network import NetworkView
    data = {layer: [[[(1.0, 2.0), (3.0, 4.0), (5.0, 1.0)]]] for layer in basemap.AREAS}
    assert basemap.Background(data, 1000.0).chunks                  # made in full when nothing says stop
    with pytest.raises(basemap.Stopped):
        basemap.Background(data, 1000.0, stop=lambda: True)
    from rstools.network import model
    net = model.Network(routes=[object()], north=1.0)
    assert model._booked_timelines(net.routes, net, None, stop=lambda: True) is None
    view = NetworkView.__new__(NetworkView)                          # (the method alone: no window needed)
    import threading
    view._gone = threading.Event()
    NetworkView.closing(view)
    assert view._gone.is_set()

def test_audit5_the_print_dialog_is_freed_after_use(page, monkeypatch):
    """UI-5: each print leaves no hidden print dialog behind on the page."""
    from PySide6 import QtPrintSupport
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    made = []

    class Dialog(QtPrintSupport.QPrintDialog):
        def exec(self) -> int:
            made.append(self)
            return 0
    monkeypatch.setattr(QtPrintSupport, "QPrintDialog", Dialog)
    monkeypatch.setattr(page, "network_shown", lambda: True)
    page.print_map()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    from tpt_qt.widgets import alive
    assert len(made) == 1 and not alive(made[0])


def _feed(monkeypatch, tmp_path):
    """Live switched on with no connection: its state, its timetable's reads noted, not made."""
    from types import SimpleNamespace

    from rstools.livefeed import model, schedule
    from tpt_qt.trackmap.live import LiveFeed
    feed = LiveFeed(None)
    feed.live = model.LiveState()
    feed.client = SimpleNamespace(stop=lambda wait: None)
    feed.plans_day = schedule.today()
    reads: list = []
    monkeypatch.setattr(feed, "_timetable", lambda e, p, live, day, halt, fresh=False: reads.append((day, fresh)))
    return feed, reads


def _one_train(uid):
    from rstools.livefeed import schedule
    return schedule.Plan(uid, "1A01", "", "", "", [schedule.Call("A", None, 36000, None),
                                                   schedule.Call("B", 40000, None, None)])


def test_audit5_a_timetable_that_could_not_be_fetched_is_asked_for_again(qtbot, tmp_path, monkeypatch):
    """LIV-5: a fetch that failed at the day change (a laptop waking before its Wi-Fi) was never tried again; and
    LIV-3: one made before that morning's file is out is fetched again once it is."""
    import time

    from rstools.livefeed import schedule
    from tpt_qt import workers
    feed, reads = _feed(monkeypatch, tmp_path)
    monkeypatch.setattr(schedule, "early", lambda day, folder=None: False)
    feed._plans_in({}, feed.live, "Network Rail could not be reached.", set(), feed.plans_day)
    assert 290 < feed._again_at - time.time() <= 300
    feed._tick()
    assert reads == []
    feed._again_at = time.time() - 1
    feed._tick()
    workers.wait()
    assert reads == [(feed.plans_day, True)] and feed._again_at == 0.0
    feed._plans_in({"A": _one_train("A")}, feed.live, "", set(), feed.plans_day)
    assert feed._again_at == 0.0 and set(feed.plans) == {"A"}
    monkeypatch.setattr(schedule, "early", lambda day, folder=None: True)
    feed._plans_in({"A": _one_train("A"), "B": _one_train("B")}, feed.live, "", set(), feed.plans_day)
    assert feed._again_at == schedule.published(feed.plans_day).timestamp()
    feed._plans_in({"B": _one_train("B")}, feed.live, "", set(), feed.plans_day, {}, True)
    assert set(feed.plans) == {"B"}                                 # (the new file's, in place of the old one's)
    feed._plans_in({}, feed.live, "Network Rail could not be reached.", set(), feed.plans_day, {}, True)
    assert set(feed.plans) == {"B"}                                 # (a failed refetch leaves what was read)


def test_audit5_short_notice_trains_for_tomorrow_are_kept_until_then(qtbot, tmp_path, monkeypatch):
    """LIV-4: a short-notice train heard the day before it runs was thrown away."""
    import datetime as dt

    from rstools.livefeed import schedule
    from tpt_qt import workers
    feed, reads = _feed(monkeypatch, tmp_path)
    today = feed.plans_day
    tomorrow = today + dt.timedelta(days=1)
    loc = [{"location": {"tiploc": {"tiploc_id": t}}, k: at} for t, k, at in (
        ("BRGHTN", "scheduled_departure_time", "100000"), ("VICTRIC", "scheduled_arrival_time", "110000"))]
    body = {"VSTPCIFMsgV1": {"schedule": {
        "transaction_type": "Create", "CIF_train_uid": " 12345", "CIF_stp_indicator": "N",
        "schedule_start_date": tomorrow.isoformat(), "schedule_end_date": tomorrow.isoformat(),
        "schedule_days_runs": "1111111", "schedule_segment": [{"signalling_id": "1Z99", "schedule_location": loc}]}}}
    feed._message("VSTP_ALL", json.dumps(body).encode(), feed.live)
    qtbot.waitUntil(lambda: bool(feed._vstp))
    assert feed.plans == {}
    monkeypatch.setattr(schedule, "today", lambda at=None: tomorrow)
    feed._tick()
    workers.wait()
    assert reads == [(tomorrow, False)]
    feed._plans_in({"A": _one_train("A")}, feed.live, "", set(), tomorrow)
    assert sorted(p.headcode for p in feed.plans.values()) == ["1A01", "1Z99"]


def test_audit5_the_last_minutes_records_are_kept_as_the_app_closes(qtbot, tmp_path, monkeypatch):
    """LIV-11: they were kept on a thread that ended with the app; LIV-12: a minute that cannot be written is
    tried again."""
    import time

    from rstools.livefeed import model, runrecord
    feed, _reads = _feed(monkeypatch, tmp_path)
    monkeypatch.setattr(runrecord, "add_cancels", lambda c: None)
    monkeypatch.setattr(runrecord, "add_ended_days", lambda: None)
    kept: list = []

    def slow(rows, days=90):
        time.sleep(0.3)                  # (the fake disk's own slowness)
        kept.extend(rows)

    def full(rows, days=90):
        raise OSError(28, "No space left on device")
    m = model.Movement("871A23MZ07", "1A23", "BRGHTN", "87001", "arrival", 1765100000, None, 0, "1")
    feed.live.movements = [m]
    monkeypatch.setattr(model, "keep", full)
    feed._keep().join()
    assert feed.live.movements == [m]
    monkeypatch.setattr(model, "keep", slow)
    feed.stop(closing=True)
    assert kept == [m]


def test_a_train_is_followed_stepped_and_let_go(page, qtbot, world):
    """(Audit 5, CI-7: following and comparing were hardly tested.)"""
    _shown(page, qtbot, world)
    route = page._routes[0]
    page.follow_box.setCurrentText("no headcode here!")
    page._follow_picked()
    assert "Type a headcode" in page.follow_label.text() and page.following is None
    page.follow_box.setCurrentText(route.headcode)               # by its headcode: looked for in the XML
    page._follow_picked()
    qtbot.waitUntil(lambda: page.following is not None or bool(_told(page)), timeout=30000)
    assert not _told(page), _told(page)
    assert page.following.headcode == route.headcode and page.stop_button.isEnabled()
    assert page.follow_label.text().startswith("Following ") or route.headcode in page.follow_label.text()
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)
    page.set_time(page.following.start + 60)
    page._follow_check()
    before = page.t
    page.step(1)
    assert page.t >= before
    page.stop_following()
    assert page.following is None and not page.stop_button.isEnabled() and page.follow_label.text() == ""
    page.show_train(str(world / "plan.xml"), "9Z99", follow=True)            # a train the plan has not
    qtbot.waitUntil(lambda: bool(_told(page)), timeout=30000)
    assert "9Z99" in _told(page) and page.following is None


def test_a_train_is_compared_between_two_plans_on_the_map(page, qtbot, world):
    _shown(page, qtbot, world)
    route = page._routes[0]
    xml = str(world / "plan.xml")
    page.compare_train(xml, str(world / "gone.xml"), route.headcode)
    assert "could not be found" in _told(page) and page.compare is None
    page.compare_train(xml, xml, route.headcode)
    qtbot.waitUntil(lambda: page.compare is not None, timeout=30000)
    assert page.stop_button.text() == "Stop comparing" and page.following is not None
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)
    page.set_time(page.compare.start + 60)
    assert isinstance(page._ghost_trains(), list) and "Original as a pale ghost" in page.follow_label.text()
    page.stop_following()
    assert page.compare is None and page.stop_button.text() == "Stop following"


# ------------------------------------------------------------------------------------- the interface review (5.0.33)
def _type_time(page, text):
    from PySide6.QtTest import QTest
    page.time_label.setFocus()
    page.time_label.selectAll()
    QTest.keyClicks(page.time_label, text)
    QTest.keyClick(page.time_label, Qt.Key.Key_Return)


def _network_on(page, qtbot, world):
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: bool(page._routes), timeout=30000)
    page.network_button.setChecked(True)
    qtbot.waitUntil(lambda: bool(page._plan_routes) and bool(page.network.net.routes), timeout=30000)
    return page.network


def test_a_time_is_typed_on_the_map(page, qtbot, world):
    """UXM-15: the time shown is a box to type in; a slip is said and changes nothing; Esc puts the time back; in
    Live the time is now, and the box is only read."""
    from PySide6.QtTest import QTest
    net = _network_on(page, qtbot, world)
    _type_time(page, "10:15")
    assert page.t == 10 * 3600 + 900 == net.t and page.time_label.text() == "10:15"
    assert page.window().focusWidget() is not page.time_label          # (Space plays again)
    _type_time(page, "0110 +1")
    assert page.t == 25 * 3600 + 600 and page.time_label.text() == "01:10 +1"
    _type_time(page, "teatime")
    assert _told(page).startswith("teatime is not a time on this map.")
    assert page.t == 25 * 3600 + 600 and page.time_label.text() == "01:10 +1"
    page.time_label.setFocus()
    page.time_label.selectAll()
    QTest.keyClicks(page.time_label, "09")
    page.set_time(9 * 3600 + 60)                                         # (what plays on does not write over it)
    assert page.time_label.text() == "09"
    QTest.keyClick(page.time_label, Qt.Key.Key_Escape)
    assert page.time_label.text() == "09:01" and page.t == 9 * 3600 + 60


def test_play_says_when_the_day_has_ended(page, qtbot, world):
    """UXM-16: Play at 06:00 +1 did nothing and said nothing. With no other day to go on to it stops there, and Play
    starts the day again."""
    from rstools.trackmap import playclock
    _network_on(page, qtbot, world)
    page._run_days = [page.day.currentIndex()]                          # (a plan of one day)
    page.set_time(playclock.DAY_END - 60)
    page.toggle_play()
    qtbot.waitUntil(lambda: not page.playing, timeout=5000)
    assert page.status.text() == playclock.END_TEXT and page.time_label.text() == "06:00 +1"
    page.toggle_play()
    assert page.playing and page.t < 3600
    page.toggle_play()


def test_play_goes_on_into_the_next_day_on_the_network(page, qtbot, world):
    """UXM-16: play stopped at the end of the day, though the plan has the next one. The day before's last train is
    followed over midnight."""
    net = _network_on(page, qtbot, world)
    page.speed.setCurrentText("5 min / s")
    page.day.setCurrentIndex(6)                                          # Sunday runs on to Monday
    page._day_picked()
    qtbot.waitUntil(lambda: "xml" not in page._loads and page._plans_day == 6 and not net.busy(), timeout=30000)
    page.follow(next(r for r in page._routes if r.train == "1U73BS"), 86400 - 60)
    assert page.t == 86400 - 60
    page.toggle_play()
    qtbot.waitUntil(lambda: page.day.currentIndex() == 0 and page._turning is None, timeout=30000)
    assert page.playing and 0 <= page.t < 3600 and page._plans_day == 0
    assert page.following is not None and page.following.train == "1U73BS" and page.following.start == -3600
    page.toggle_play()
    page.set_time(600)
    assert net.net.routes[net.followed].start == -3600 and net.t == 600


def test_play_goes_on_into_the_next_day_on_a_page(page, qtbot, world):
    """(24 Dec 2026) the page stays as it is zoomed, the train still running is drawn on its way and its unit only
    once it has arrived."""
    _shown(page, qtbot, world)
    page.day.setCurrentIndex(0)
    page._day_picked()
    qtbot.waitUntil(lambda: page.view.day == 0 and not page._loads, timeout=30000)
    page.map.animations = False
    page._zoom_key(1.25)
    shown, zoom = (page.view.map_name, page.view.page.index), page.map.scale_
    page.set_time(86400 - 60)
    page.toggle_play()
    qtbot.waitUntil(lambda: page.day.currentIndex() == 1 and page._turning is None, timeout=30000)
    assert page.playing and page.t < 3600 and page.view.day == 1
    page.toggle_play()
    assert (page.view.map_name, page.view.page.index) == shown and page.map.scale_ == pytest.approx(zoom)

    def standing():
        return [s.unit for tr in page.scene.trains for s in tr.stands]
    page.set_time(29 * 60)
    assert "1U73BS" in [r.train for r in page._page_trains()] and "BI40" not in standing()
    page.set_time(31 * 60)
    assert "1U73BS" not in [r.train for r in page._page_trains()] and standing().count("BI40") == 1


def test_a_time_typed_while_the_next_day_is_read_is_kept(page, qtbot, world):
    _network_on(page, qtbot, world)
    page.day.setCurrentIndex(0)
    page.set_time(86400 - 60)
    page.toggle_play()
    page._turn_day(1, 0)                                                # (as a frame past midnight does: waiting to see
    assert page._turning is not None                                    # the day being read missed it on a busy PC)
    page.toggle_play()                                                   # (paused meanwhile: it stays paused)
    _type_time(page, "07:30")
    qtbot.waitUntil(lambda: page._turning is None, timeout=30000)
    assert page.day.currentIndex() == 1 and page.t == 27000 and not page.playing


def test_an_xml_that_cannot_be_read_does_not_leave_the_last_ones_trains(page, qtbot, world):
    """UXM-11: the box named the new file while the last one's trains, units and follow list stayed."""
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    assert page.scene.trains and page._routes
    bad = world / "cut short.xml"
    bad.write_text((world / "plan.xml").read_text()[:900])
    page.xml.setText(str(bad))
    qtbot.waitUntil(lambda: bool(_told(page)) and not page._loads, timeout=30000)
    qtbot.waitUntil(lambda: page.view is not None and not page.view.stands, timeout=30000)
    said = _told(page)
    assert "cut short.xml" in said and not page._routes and page.follow_box.count() == 0
    assert not page.scene.trains
    page.xml_box.choose = lambda _parent: str(bad)                       # NEW-7: the same file, put right
    bad.write_text((world / "plan.xml").read_text())
    page.xml_box._browse()
    qtbot.waitUntil(lambda: bool(page._routes), timeout=30000)


def test_show_greys_what_it_cannot_draw_and_says_why(page, qtbot, world, monkeypatch):
    """UXM-24: ticks that did nothing looked as if they worked."""
    monkeypatch.setattr("rstools.crowding.expected_loads", lambda *a: {})
    ticks = page.show_ticks
    page._show_can()
    first = "Choose the Attune XML first."
    assert {k: t.toolTip() for k, t in ticks.items() if not t.isEnabled()} == \
        {"tph": first, "seats": first, "crowding": first, "stabling": first}
    _network_on(page, qtbot, world)
    page._show_can()
    assert [k for k, t in ticks.items() if not t.isEnabled()] == ["crowding"]
    assert ticks["crowding"].toolTip() == "Run Check crowding and performance first."
    ticks["tph"].setChecked(True)
    assert page.status.text() == "Lines coloured by trains in their busiest hour."
    ticks["planlines"].setChecked(False)
    page.status.setText("")
    ticks["seats"].setChecked(True)
    assert not page.status.text().startswith("Lines coloured")           # (nothing is coloured)
    ticks["seats"].setChecked(False)
    page._show_can()
    assert not ticks["seats"].isEnabled() and ticks["seats"].toolTip() == "Tick The plan's lines first."
    assert ticks["tph"].isEnabled()                                      # (ticked already: it can be unticked)
    monkeypatch.setattr(page, "_contrast", {"map_text": "#FFFFFF"})
    ticks["background"].setChecked(False)
    page._show_can()
    assert not ticks["background"].isEnabled() and ticks["background"].toolTip() == "Not drawn in high contrast."


def test_the_first_map_shown_says_how_to_move_it(page, qtbot, world, monkeypatch):
    """UXM-25: nothing said that the map drags and zooms with the wheel."""
    from tpt_qt.trackmap.common import MOVE_TEXT, MOVE_TOLD
    monkeypatch.setitem(MOVE_TOLD, "yes", False)
    _shown(page, qtbot, world)
    assert page.status.text().endswith(MOVE_TEXT)
    page.page_box.setCurrentIndex(1)
    page._page_picked()
    qtbot.waitUntil(lambda: not page._loads, timeout=30000)
    assert MOVE_TEXT not in page.status.text()
    monkeypatch.setitem(MOVE_TOLD, "yes", False)
    net = _network_on(page, qtbot, world)
    qtbot.waitUntil(lambda: not net.busy(), timeout=30000)
    assert page.status.text().endswith(MOVE_TEXT)
    page.set_time(8 * 3600)
    assert MOVE_TEXT not in page.status.text()


def test_find_on_the_network_moves_to_the_train_and_offers_stations(page, qtbot, world):
    """UXM-17: stations and unit diagrams are offered, and a train not running now is moved to."""
    net = _network_on(page, qtbot, world)
    page._find_suggestions()
    assert "Brighton" in page._find_words.stringList() and "London Victoria" in page._find_words.stringList()
    i = next(i for i, r in enumerate(net.net.routes) if r.start > 3600 and net.net.timelines[i][0])
    route = net.net.routes[i]
    page.set_time(route.start - 1800)
    page.find_on_map(route.label())
    assert net.picked == i and page.t == route.start and "The map has moved to" in page.status.text()
    unit = next(u for r in net.net.routes for u in r.units if u)
    page.find_on_map(unit)
    assert net.unit_shown == unit and unit in page.status.text()
    page.find_on_map("no such thing at all")
    assert page.status.text() == "No train, location or diagram called no such thing at all is on the network."


def test_a_train_is_followed_on_the_network(page, qtbot, world):
    """UXM-18: Follow on the network moved the time only, and the right-click one left for an empty page."""
    net = _network_on(page, qtbot, world)
    i = next(i for i, r in enumerate(net.net.routes) if r.start > 3600 and net.net.timelines[i][0])
    route = net.net.routes[i]
    page.set_time(route.start + 60)
    menu = page.network_menu_for(("train", i))
    next(a for a in menu.actions() if a.text().startswith("Follow ")).trigger()
    assert page.network_shown() and page.following is route and net.followed == net.picked == i
    assert page.follow_label.text().startswith("Following " + route.headcode) and page.stop_button.isEnabled()
    net.pick(None)
    page.set_time(route.start + 120)                                     # it stays marked as the time moves
    assert net.picked == i
    page._refresh_network()                                              # ... and when the trains are read again
    assert net.followed is not None and net.net.routes[net.followed].train == route.train
    texts = [a.text() for a in page.network_menu_for(("place", "BRGHTN")).actions()]
    assert "Stop following " + route.headcode in texts
    page.stop_following()
    assert net.followed is None and net.picked is None and page.network_shown()
    page.follow(route)
    page.network_button.setChecked(False)                                # left: its place's page, as before
    page.set_time(route.start + 60)
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)
    assert page.following is route


def test_an_xml_that_is_not_there_is_said_and_its_trains_go(page, qtbot, world):
    """UXM-19: a mistyped path said nothing and left the last plan's trains, as if they were the new one's."""
    page.xml.setText(str(world / "gone.xml"))
    qtbot.waitUntil(lambda: page.empty_hint.title == "Attune XML not found", timeout=5000)
    assert page.empty_hint.text.startswith("gone.xml could not be found.")
    net = _network_on(page, qtbot, world)
    page.xml.setText(str(world / "gone.xml"))
    qtbot.waitUntil(lambda: _told(page).startswith("gone.xml could not be found."), timeout=5000)
    assert page._routes == [] and net.net.routes == [] and page.follow_box.count() == 0
    page.network_button.setChecked(False)
    _shown(page, qtbot, world)
    page.xml.setText(str(world / "gone.xml"))                            # a page shown: its units go, the page stays
    qtbot.waitUntil(lambda: _told(page).startswith("gone.xml could not be found."), timeout=30000)
    qtbot.waitUntil(lambda: page.view is None or not page.scene or not page.scene.trains, timeout=30000)


def test_the_networks_status_is_about_the_network(page, qtbot, world):
    """UXM-8 and UXM-14: reading an XML on the network spoke of the Place box, and trains of operators unticked in
    the key were still counted."""
    page.network_button.setChecked(True)
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: bool(page._routes) and not page._loads, timeout=30000)
    assert page.status.text().startswith("Network: ") and "type or pick one" not in page.status.text()
    net = page.network
    qtbot.waitUntil(lambda: bool(net.net.routes), timeout=30000)
    route = next(r for i, r in enumerate(net.net.routes) if r.start > 3600 and net.net.timelines[i][0])
    page.set_time(route.start + 30)
    assert net.spots and f"{len(net.spots)} train" in page.status.text()
    from rstools.trackmap.operators import route_key
    page._ops_hidden({route_key(r) for r in net.net.routes})
    assert not net.spots and "Tick an operator under the map" in page.status.text()


def test_the_first_visit_and_the_sample_plan_show_the_network(qtbot, tmp_path, monkeypatch, record_property):
    """UXM-6: the first hint spoke only of PDFs, and the sample plan's trains (at night) were not there at 08:00.
    The waits are for work in helper threads (the sample plan read, its network made, each train put on its booked
    tracks): 9 s here, and over a minute on a busy GitHub runner, where the last wait's 60 s failed a build
    (5.0.81). They are long, and the time taken is reported, not checked."""
    import time

    from tpt_qt import workers
    began = time.monotonic()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(output_root=str(tmp_path)), save_settings=False)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    w.show_tool("trackmap")
    page = w.page("trackmap")
    qtbot.waitUntil(lambda: page.empty_hint.title == "No track maps yet", timeout=5000)
    assert page.empty_hint.text.startswith("Press Network") and "it needs no PDFs" in page.empty_hint.text
    assert page.timetable_line.try_samples()
    qtbot.waitUntil(lambda: bool(page._routes), timeout=200000)
    page.network_button.setChecked(True)
    qtbot.waitUntil(lambda: bool(page.network.net.routes) and not page._loads, timeout=200000)
    assert page.network.spots and "0 trains" not in page.status.text()
    page.set_time(8 * 3600)                                              # moved once only: the time is yours after
    page._read_places()
    qtbot.waitUntil(lambda: not page._loads and not workers.busy(), timeout=200000)
    assert page.t == 8 * 3600
    record_property("timing", f"the sample plan on the network: {time.monotonic() - began:.1f} s")


def test_the_map_page_remembers_on_close_and_clears_when_told(page, qtbot, world):
    """PG-10 and remember on close: an XML seen only on the network, the speed and the view were forgotten; Clear
    remembered inputs left the plan drawn."""
    net = _network_on(page, qtbot, world)
    opts = page.window_.opts
    assert opts.trackmap_xml == ""
    page.speed.setCurrentIndex(page.speed.count() - 1)
    page.speed.activated.emit(page.speed.count() - 1)
    page.mode.setCurrentIndex(1)
    page.mode.activated.emit(1)
    assert opts.trackmap_speed == page.speed.currentText() and opts.trackmap_night is True
    page._remember_plan()
    assert opts.trackmap_xml == str(world / "plan.xml")
    page.find_box.setText("2C08")
    page.clear_inputs()
    assert page._routes == [] and net.net.routes == [] and page.find_box.text() == "" == page.xml.text()
    assert page.follow_box.count() == 0 and _told(page) == ""
    page._remember_plan()
    assert opts.trackmap_xml == ""
    odd = Options(trackmap_speed=5, trackmap_night="x")                  # (a damaged settings file)
    odd.clean()
    assert odd.trackmap_speed == "" and odd.trackmap_night is False


def test_the_time_box_does_not_widen_the_page(page, qtbot, world):
    """The bar is full at 1,024 wide: the box is as wide as the time shown was."""
    assert page.time_label.minimumWidth() == page.time_label.maximumWidth() == 110
    page.window_.resize(1024, 768)
    qtbot.waitUntil(lambda: page.window_.width() == 1024, timeout=5000)
    qtbot.waitUntil(lambda: page.minimumSizeHint().width() <= page.width(), timeout=5000)      # (the bars folded)


def _layout_faults(page):
    """The page's controls cut, squeezed, lying over each other or off the page, and a map not wholly shown."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit, QSlider, QTabBar, QWidget
    net = page.network if page.network_shown() else None
    view, corner = (net.container, net.corner) if net else (page.container, page.minimap)
    shown = [w for w in page.findChildren(QWidget) if isinstance(w, (QAbstractButton, QComboBox, QLineEdit, QSlider))
             and w.isVisible() and not isinstance(w.parentWidget(), (QComboBox, QLineEdit, QTabBar))
             and not (net and net.panel.isAncestorOf(w))]                     # (the train panel scrolls)
    at = {w: QRect(w.mapTo(page, QPoint(0, 0)), w.size()) for w in shown}
    out = []
    for i, w in enumerate(shown):
        name = w.accessibleName() or getattr(w, "text", str)()
        least = w.minimumSizeHint()
        wide = min(max(least.width(), w.minimumWidth()) if isinstance(w, QAbstractButton) else w.minimumWidth(),
                   w.maximumWidth())
        if w.width() < wide or w.height() < min(least.height(), w.maximumHeight()) or not page.rect().contains(at[w]):
            out.append(f"{name} is cut: {w.size().toTuple()}")
        out += [f"{name} is over {x.accessibleName()}" for x in shown[i + 1:]
                if not w.isAncestorOf(x) and not x.isAncestorOf(w) and at[w].intersects(at[x])]
    room = view.parentWidget().rect()
    if not room.contains(view.geometry()):
        out.append(f"the map is {view.size().toTuple()} in {room.size().toTuple()}")
    if net and not (corner.isVisible() and corner.x() >= 0 and corner.y() >= 0
                    and corner.x() + corner.width() <= view.width() and corner.y() + corner.height() <= view.height()):
        out.append("the zoom buttons are not wholly on the map")
    least = page.minimumSizeHint()
    if least.width() > page.width() or least.height() > page.height():
        out.append(f"the page needs {least.toTuple()} and has {page.size().toTuple()}")
    return out


@pytest.mark.parametrize("text", ["normal", "xlarge"])
def test_the_page_lays_out_in_a_small_window(page, qtbot, world, monkeypatch, text):
    """A small laptop's window (5.0.33): the map was 300 high in a frame of 135 to 241, Browse lay over its box at 880
    wide, and with Extra large text the controls were squeezed."""
    from tpt_qt import theme
    sizes = [(1024, 640), (1093, 534), theme.MIN_WINDOW]
    w = page.window_

    def check(what):
        for size in sizes:
            w.resize(*size)
            qtbot.waitUntil(lambda size=size: (w.width(), w.height()) == size, timeout=5000)
            try:
                qtbot.waitUntil(lambda: not _layout_faults(page), timeout=5000)
            except Exception:
                pytest.fail(f"{what} at {size}, {text} text: {_layout_faults(page)}")
    try:
        w.set_text_size(text)
        page.files_button.setChecked(True)
        check("no plan")
        w.resize(1024, 640)
        qtbot.waitUntil(lambda: page._page_label.isVisible(), timeout=5000)     # (left off only at 880)
        net = _network_on(page, qtbot, world)
        page.files_button.setChecked(True)
        i = next(i for i, r in enumerate(net.net.routes) if r.start > 3600 and net.net.timelines[i][0])
        page.follow(net.net.routes[i])
        check("a train followed on the network")
        said = "Network: 0 trains running at 01:49. " + "The last one finished at 00:30, the next is at 01:50. " * 4
        with monkeypatch.context() as m:                                  # (still loading, with a long line beside it)
            m.setattr(page, "_network_loading", lambda: None)
            page._load_timer.stop()
            page.loading.show_step("Putting the trains on their booked tracks", 0.6)
            page.status.setText(said)
            check("loading, with a long status line")
            assert page.status.text() == said == page.status.toolTip()
            page.loading.end()
            page.status.setText("")
            assert page.status.toolTip() == ""
        net._show_panel()
        assert net.panel.isVisible() and net.panel.visibleRegion().boundingRect().height() > 0
        check("the train's panel")
        assert page.follow_label.text().startswith("Following ") and page.follow_label.toolTip()
        w.resize(1280, 820)                                              # back to a window with room: all as it was
        qtbot.waitUntil(lambda: not page._short and page.key.lines == 2, timeout=5000)
    finally:
        w.set_text_size("normal")


def test_what_waits_for_the_network_waits_for_a_large_plans_trains(qtbot):
    """While the page reads a large plan, nothing asked of the network runs on the empty one shown meanwhile: it
    runs when the trains are given, also when they turn out to be the ones shown already (5.0.74)."""
    from rstools.trackmap import style
    from tpt_qt.trackmap.network import NetworkView
    colours = style.LIGHT
    view = NetworkView()
    qtbot.addWidget(view)
    ran = []
    view.when_made(lambda: ran.append("at once"))
    view.routes_coming()
    assert "railway" in view.busy()
    view.when_made(lambda: ran.append("after"))
    assert ran == ["at once"]
    view.set_routes([], colours)
    assert ran == ["at once", "after"] and "railway" not in view.busy()
    view.routes_coming()
    view.when_made(lambda: ran.append("same trains"))
    view.set_routes([], colours)
    assert ran[-1] == "same trains" and not view._making()


def test_live_trains_are_not_placed_while_the_map_is_out_of_sight(page, monkeypatch):
    """(28 Dec 2026, the owner) With another tool shown, a tick of the feed places and draws nothing; the trains
    are placed again the moment the map is shown."""
    from PySide6.QtGui import QHideEvent, QShowEvent

    from tpt_qt import workers
    from tpt_qt.trackmap import liveview
    started, moved = [], []
    monkeypatch.setattr(workers, "start", lambda fn, name="": started.append(fn))
    monkeypatch.setattr(liveview, "now_on_the_day", lambda: (page.t, page.day.currentIndex()), raising=False)
    import rstools.livefeed.onmap as onmap
    monkeypatch.setattr(onmap, "now_on_the_day", lambda: (page.t, page.day.currentIndex()))
    page.feed = type("Feed", (), {"on": True, "reports_of": staticmethod(lambda _id: [])})()
    page._started, page._out_of_sight = True, False
    page.hideEvent(QHideEvent())
    assert page._out_of_sight
    page._live_moved()
    assert started == [] and not page._spots_asked
    monkeypatch.setattr(type(page), "_live_moved", lambda self: moved.append(1))
    page.showEvent(QShowEvent())
    assert moved == [1] and not page._out_of_sight
    page.showEvent(QShowEvent())                                     # (shown again, nothing missed: not placed twice)
    assert moved == [1]
    page.feed = None
    page._rest_timer.stop()


def test_an_earlier_section_4_check_is_not_drawn_over_a_later_one(page):
    """(5.0.75) Two checks out at once (a second XML read while the first was checked): the one asked for last is
    the one shown, and the earlier one's end leaves the loading bar on. No rule set is said plainly."""
    page._poss_req = 2
    page._loading_set("possessions", "Checking the trains against Section 4")
    page.status.setText("")
    page._possessions_in((1, None), "An older check failed.")
    assert page.status.text() == "" and "possessions" in page._loads
    page._possessions_in((2, None), "No Section 4 rule set could be read. Add one in Settings > Section 4 rules.")
    assert "possessions" not in page._loads
    if page.network is not None:
        assert page.status.warn                                      # (5.0.76: said in the warning colour)
        assert page.status.text() == ("Section 4 could not be checked: No Section 4 rule set could be read. Add one "
                                      "in Settings > Section 4 rules.")


def test_a_towns_name_is_not_written_beside_its_own_stations():
    """The background's town name is left out where a station's name written near it already says it (the same
    name, or one starting with it); a town of another name, or the same name far away, is written (5.0.77)."""
    from tpt_qt.trackmap.network import SAME_NAME_NEAR, NetworkView
    written = {"ashby": [("ashby", 100.0, 100.0), ("ashby road (north)", 900.0, 100.0)]}
    says = NetworkView._station_says
    assert says(written, "Ashby", 130.0, 110.0)
    assert says(written, "Ashby Road", 900.0 + SAME_NAME_NEAR - 1, 100.0)
    assert not says(written, "Ashby", 100.0 + SAME_NAME_NEAR + 1, 100.0)       # (far from its station)
    assert not says(written, "Ash", 100.0, 100.0)                              # (another town)
    assert not says(written, "Ashby Vale", 100.0, 100.0)


def test_a_small_labels_room_is_where_it_is_drawn():
    """A milepost's or signal's label is drawn about its middle, to the right of its dot: the room kept for it
    starts past the dot, so two labels side by side are both written and one on another is not (5.0.77)."""
    from rstools.network import model
    from tpt_qt.trackmap.network import _half
    text = "TST 4m 00ch"
    half = _half(text, 8)
    drawn = [(200.0 + 5 + half, 94.0, text), (200.0 + 5 + 2 * half + 12 + half, 94.0, text),
             (203.0 + 5 + half, 96.0, text)]
    room = [(x - _half(t, 8), y + 0.35 * 8, t, 8.0) for x, y, t in drawn]
    assert room[0][0] > 200.0 + 4                                              # (clear of its own dot)
    assert model.labels_apart(room) == [0, 1]


def test_a_stations_name_is_written_where_no_line_runs_through_it(qtbot):
    """A station on a line running up the map has its name to its right, as ever; on a line running across the
    map, where a name to the right or left would be struck through, above the line; and at a place where lines
    run right, left and above, below it (5.0.79)."""
    from rstools.network import model
    from tpt_qt.trackmap.network import NetworkView
    qt_app.make_app()
    view = NetworkView()
    qtbot.addWidget(view)
    view.resize(800, 600)
    view.show()
    qtbot.waitExposed(view)
    qtbot.waitUntil(lambda: view.map.width() > 400)
    view.background_on = False
    net = model.Network()
    for tip, name, at in (("UPW", "Upway", (10.0, 10.0)), ("LVL", "Levelton", (30.0, 10.0)),
                          ("MID", "Midcross", (30.0, 30.0))):
        net.places[tip], net.names[tip], net.stations[tip] = at, name, True
    view.net = net
    view.map.set_view(12.0, 0.0, 0.0)
    view._ink_lines = [(10.0, 0.0, 10.0, 20.0, 1.4, "x"), (20.0, 10.0, 40.0, 10.0, 1.4, "x"),
                       (20.0, 30.0, 40.0, 30.0, 1.4, "x"), (20.0, 28.5, 40.0, 28.5, 1.4, "x")]
    view._ink, view._ink_sorted, view._room_kept = None, None, (0.0, {})
    view._names()
    at = {w[2]: (w[0] - w[6], w[1] - w[7]) for w in view._words}
    assert at["Upway"][0] > 7 and at["Upway"][1] == 0                  # (right of its ring)
    assert abs(at["Levelton"][0]) < 1 and at["Levelton"][1] < -7       # (above the line)
    assert abs(at["Midcross"][0]) < 1 and at["Midcross"][1] > 7        # (a line just above too: below)


def test_a_signals_number_moves_off_a_line_that_runs_through_it(qtbot):
    """A signal's number is written up and to the right of its dot; where a line runs through it there it goes to
    the left, and a platform's number (written on its platform) is never moved (5.0.80)."""
    from tpt_qt.trackmap.network import LABEL_UP, NetworkView, _half
    qt_app.make_app()
    view = NetworkView()
    qtbot.addWidget(view)
    view.resize(800, 600)
    view.show()
    qtbot.waitExposed(view)
    qtbot.waitUntil(lambda: view.map.width() > 400)
    view.map.set_view(10.0, 0.0, 0.0)
    view._ink_lines = [(20.0, 20.0 - LABEL_UP / 10, 30.0, 20.0 - LABEL_UP / 10, 1.4, "x")]   # (through the usual place)
    view._ink, view._ink_sorted, view._room_kept = None, None, (0.0, {})
    out = 6 + _half("TS12", 8)
    crowd = [(200.0 + out, 200.0 - LABEL_UP, "TS12", 8, (0, 0, 0), False, 200.0, 200.0),
             (500.0 + out, 400.0 - LABEL_UP, "TS14", 8, (0, 0, 0), False, 500.0, 400.0),
             (200.0, 200.0, "3", 9, (0, 0, 0), False, 200.0, 200.0)]
    view._beside_lines(crowd)
    assert crowd[0][:2] == (200.0 - out, 200.0 - LABEL_UP)             # (left of its dot: clear of the line)
    assert crowd[1][:2] == (500.0 + out, 400.0 - LABEL_UP)             # (no line near: where it always was)
    assert crowd[2][:2] == (200.0, 200.0)


def test_a_name_keeps_its_side_and_a_label_clears_a_platform(qtbot):
    """A station's name written above its line stays above it at the next zoom, though the right is now free too;
    and a signal's number moves off a platform's outline as it does off a track (5.0.81)."""
    from rstools.network import model
    from tpt_qt.trackmap.network import LABEL_UP, NetworkView, _half
    qt_app.make_app()
    view = NetworkView()
    qtbot.addWidget(view)
    view.resize(800, 600)
    view.show()
    qtbot.waitExposed(view)
    qtbot.waitUntil(lambda: view.map.width() > 400)
    view.background_on = False
    net = model.Network()
    net.places["LVL"], net.names["LVL"], net.stations["LVL"] = (30.0, 10.0), "Levelton", True
    view.net = net
    view.map.set_view(12.0, 0.0, 0.0)
    view._ink_lines = [(20.0, 10.0, 40.0, 10.0, 1.4, "x")]
    view._ink, view._ink_sorted, view._room_kept = None, None, (0.0, {})
    view._names()
    assert view._name_sides["LVL"] == 2                                # (above the line)
    view._ink_lines = []                                               # (the line gone: the right is free again)
    view._ink, view._ink_sorted, view._room_kept = None, None, (0.0, {})
    view._names()
    assert view._name_sides["LVL"] == 2
    out = 6 + _half("TS12", 8)
    edge = [(20.0, 20.0 - LABEL_UP / 12), (30.0, 20.0 - LABEL_UP / 12)]
    crowd = [(240.0 + out, 240.0 - LABEL_UP, "TS12", 8, (0, 0, 0), False, 240.0, 240.0)]
    view._beside_lines(crowd, [(edge, "1")])
    assert crowd[0][:2] == (240.0 - out, 240.0 - LABEL_UP)
