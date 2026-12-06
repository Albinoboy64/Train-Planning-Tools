"""The Qt window's track map (tpt_qt 0.4): a synthetic track diagram page and plan (tests/test_trackmap.py's world),
shown, played, picked, followed, listed, exported and printed, in the main window and in windows of their own.
Synthetic data only; skipped where PySide6 is not installed."""
import os
import shutil
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402


@pytest.fixture
def world(tmp_path, monkeypatch):
    import test_berthing as tb
    import test_trackmap as tt
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    tt.make_map(str(tmp_path / "map.pdf"))
    from rstools.trackmap.pdfmap import import_map
    shutil.copy(tmp_path / "map.pdf", tmp_path / "second.pdf")
    import_map(str(tmp_path / "map.pdf"))
    import_map(str(tmp_path / "second.pdf"))
    return tmp_path


@pytest.fixture
def page(world, qtbot, monkeypatch):
    said = []
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: said.append(a[2] if len(a) > 2 else "")))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    qt_app.make_app()
    w = shell.MainWindow(Options(output_dir=str(world)), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("trackmap")
    p = w.page("trackmap")
    p.said = said
    qtbot.waitExposed(p.container)
    return p


def _shown(page, qtbot, world):
    page.xml.setText(str(world / "plan.xml"))
    qtbot.waitUntil(lambda: page.place.count() > 0 or bool(page.said), timeout=30000)
    assert not page.said, page.said
    page.place.setCurrentText("Brighton")
    page.show_place()
    qtbot.waitUntil(lambda: page.view is not None, timeout=30000)


def test_a_place_is_found_on_its_best_page_and_its_trains_drawn(page, qtbot, world):
    _shown(page, qtbot, world)
    labels = [page.page_box.itemText(i) for i in range(page.page_box.count())]
    assert any(t.startswith("Test 25 - BRIGHTON: ") and t.endswith("here (map)") for t in labels)
    assert any(t.endswith("(second)") for t in labels)
    assert page.window_.opts.trackmap_place == "Brighton"
    page.set_time(3 * 3600)
    assert page.scene is not None and page.scene.trains
    polys, boxes, _dots, words = page.map.overlay._items
    assert polys and boxes and words                         # bars, label boxes and their text
    assert page.map.lines.triangle_count() > 0               # the track
    assert "At Brighton at" in page.side_head.text()
    assert page.table.rowCount() == len(page.scene.trains)
    assert page.minimap.image is not None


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
    assert page.picked == i and "Selected" in page.info.toPlainText()
    page._table_picked(0)                                     # the same train from the list: let go
    item = page.table.item(0, 0)
    assert item is not None
    page.filter.setText("zzz-no-such")
    assert all(page.table.isRowHidden(r) for r in range(page.table.rowCount()))


def test_zoom_pan_and_fit(page, qtbot, world):
    _shown(page, qtbot, world)
    k = page.map.scale_
    page._zoom_key(1.25)
    assert page.map.scale_ == pytest.approx(k * 1.25)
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


def test_the_map_is_exported_as_a_picture_and_a_pdf_never_over_a_file(page, qtbot, world):
    _shown(page, qtbot, world)
    first = page.save_picture(str(world / "map picture.png"))
    second = page.save_picture(str(world / "map picture.png"))
    assert first and second and first != second and os.path.getsize(first) > 1000
    pdf = page.save_picture(str(world / "map page.pdf"))
    assert pdf and pdf.endswith(".pdf")
    with open(pdf, "rb") as fh:
        assert fh.read(4) == b"%PDF"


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
    assert page.said and "not: notes.docx" in page.said[-1]


def test_the_live_view_methods_are_there():
    from tpt_qt.trackmap.window import MapPage
    for name in ("show_train", "follow_train", "compare_train", "compare_versions", "play_real_time", "take_files",
                 "stop_following"):
        assert callable(getattr(MapPage, name)), name


def test_a_closed_window_leaves_nothing_connected(world, qtbot):
    """A main window closed with its map built: a later change of Windows' colours reaches nothing that is gone."""
    from PySide6.QtWidgets import QApplication

    from tpt_qt import theme
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    w.show()
    w.show_tool("trackmap")
    w.close()
    w.deleteLater()
    QApplication.processEvents()
    theme.set_scheme("dark")
    theme.set_scheme("system")
    QApplication.processEvents()


def test_a_graphics_failure_switches_to_software_drawing_once(page, monkeypatch):
    from rstools import errorlog
    from tpt_qt.trackmap import window as W
    assert not W.software_renderer()
    page._graphics_failed(None, "device lost")
    assert W.software_renderer() and page.said and "graphics card" in page.said[-1]
    page._graphics_failed(None, "device lost")
    assert len(page.said) == 1                                 # said once
    assert "device lost" in errorlog.read()
