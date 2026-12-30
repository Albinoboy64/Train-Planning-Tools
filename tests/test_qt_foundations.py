"""The Qt window's foundations (tpt_qt 0.1): the main window's frame, its look, and the GPU map scene the track map
is drawn with. Synthetic data only; skipped where PySide6 is not installed."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QRectF
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QWidget

from tpt_qt import APP_TITLE, __version__, app as qt_app, shell, theme
from tpt_qt.trackmap import sample, scene


@pytest.fixture
def window(qtbot):
    qt_app.make_app()
    w = shell.MainWindow()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_the_window_has_the_apps_version():
    """Since 4.0 the window is the app: its version is cwn_compare's (the preview's own 0.x number is retired)."""
    import cwn_compare
    assert __version__ == cwn_compare.__version__ and int(__version__.split(".")[0]) >= 4
    assert qt_app.main(["--version"]) == 0


def test_the_window_is_titled_as_the_app_with_windows_11_controls(window):
    from PySide6.QtWidgets import QApplication
    assert window.windowTitle() == APP_TITLE == "Train Planning Tools"
    assert theme.base_style() == theme.STYLE and QApplication.instance().styleSheet()
    assert QApplication.instance().font().family() in theme.FAMILIES or not theme.ui_family()


def test_the_navigation_lists_every_tool_with_its_shortcut(window, qtbot):
    names = [window.buttons[k].text() for k, _n, _r in shell.TOOLS]
    assert names == ["Timetables", "Stock Tools", "Stats Pack", "Timing Tools", "Side by side", "Track map",
                     "Timetable editor"]
    assert [window.buttons[k].toolTip() for k, _n, _r in shell.TOOLS][:2] == ["Timetables (Ctrl+T)",
                                                                              "Stock Tools (Ctrl+1)"]
    assert all(window.buttons[k].isEnabled() for k, _n, _r in shell.TOOLS)
    assert window.settings_button.text() == "Settings" and window.help_button.text() == "User guide"
    assert window.current_tool() == "timetables" and window.buttons["timetables"].isChecked()    # (a new copy)
    window.buttons["trackmap"].click()
    assert window.current_tool() == "trackmap" and not window.buttons["timetables"].isChecked()
    window.show_tool("nothing")                                # an unknown tool is left alone
    assert window.current_tool() == "trackmap"


def test_every_control_has_a_name_for_screen_readers(window):
    """Every button, label and input on every tool page has a name Narrator can read (its own text, or an accessible
    name): text boxes, drop-downs, lists, tables, sliders and text areas too (0.11)."""
    from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider, QComboBox, QLabel, QLineEdit,
                                   QPlainTextEdit)
    for key, _name, ready in shell.TOOLS:
        if ready:
            window.page(key)                                     # every tool built, not only the one shown
    from PySide6.QtWidgets import QAbstractSpinBox, QHeaderView, QScrollBar
    inputs = (QLineEdit, QComboBox, QAbstractItemView, QAbstractSlider, QPlainTextEdit)

    def qt_own_part(w) -> bool:
        """A part Qt makes inside a control and reads out through it: scroll bars, column headings, a drop-down's
        list and text box, a spin box's text box, a table's corner button."""
        if isinstance(w, (QScrollBar, QHeaderView)) or w.objectName() == "qt_tableview_cornerbutton":
            return True
        up = w.parentWidget()
        while up is not None:
            if isinstance(up, (QComboBox, QAbstractSpinBox)):
                return True
            up = up.parentWidget()
        return False
    unnamed = []
    for w in window.findChildren(QWidget):
        if qt_own_part(w):
            continue
        if isinstance(w, (QAbstractButton, QLabel)) and not (w.accessibleName() or w.text()) and not w.isHidden():
            unnamed.append(w)                                    # (a hidden row's label gets its text when shown)
        elif isinstance(w, inputs) and not w.accessibleName():
            unnamed.append(w)
    assert [f"{type(w).__name__} in {type(w.parentWidget()).__name__}" for w in unnamed] == []


def test_light_and_dark_follow_the_setting():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    qt_app.make_app()
    hints = QGuiApplication.styleHints()
    try:
        theme.set_scheme("dark")
        assert hints.colorScheme() == Qt.ColorScheme.Dark and theme.is_dark()
        theme.set_scheme("light")
        assert hints.colorScheme() == Qt.ColorScheme.Light and not theme.is_dark()
    finally:
        theme.set_scheme("system")


# ------------------------------------------------------------------------------------------------- the map scene
def test_a_stroke_becomes_two_triangles_its_width_wide():
    got = scene.quads([(0.0, 0.0, 10.0, 0.0, 2.0, (1, 2, 3))])
    pts = list(got[(1, 2, 3)])
    assert len(pts) == 12                                       # six corners, x and y each
    ys = sorted({round(y, 6) for y in pts[1::2]})
    assert ys == [-1.0, 1.0]
    halved = list(scene.quads([(0.0, 0.0, 10.0, 0.0, 2.0, (1, 2, 3))], scale=2.0)[(1, 2, 3)])
    assert sorted({round(y, 6) for y in halved[1::2]}) == [-0.5, 0.5]     # pixel widths: divided by the zoom
    dot = list(scene.quads([(5.0, 5.0, 5.0, 5.0, 4.0, (0, 0, 0))])[(0, 0, 0)])
    assert min(dot[0::2]) == 3.0 and max(dot[0::2]) == 7.0       # a stroke of no length is a dot


def test_strokes_that_carry_on_share_mitred_corners():
    ink = (1, 2, 3)
    bend = [(0.0, 0.0, 10.0, 0.0, 2.0, ink), (10.0, 0.0, 10.0, 10.0, 2.0, ink)]
    pts = list(scene.quads(bend)[ink])
    corners = lambda i: {(round(pts[j], 6), round(pts[j + 1], 6)) for j in range(i * 12, i * 12 + 12, 2)}
    first, second = corners(0), corners(1)
    assert {(9.0, 1.0), (11.0, -1.0)} <= first and {(9.0, 1.0), (11.0, -1.0)} <= second   # one band round the bend
    assert (10.0, 1.0) not in first and (10.0, -1.0) not in first                       # no square end sticking out
    apart = list(scene.quads([bend[0], (10.0, 0.0, 10.0, 10.0, 3.0, ink)])[ink])        # not as wide: not joined
    assert (round(apart[4], 6), round(apart[5], 6)) == (10.0, 1.0)
    back = list(scene.quads([bend[0], (10.0, 0.0, 0.0, 0.5, 2.0, ink)])[ink])           # doubles back: square ends
    assert (round(back[4], 6), round(back[5], 6)) == (10.0, 1.0)


def test_the_selftest_draws_a_map_scene(qtbot):
    qt_app.make_app()
    assert qt_app.render_check() == ""


def _view(qtbot, w=400, h=300):
    qt_app.make_app()
    view = QQuickView()
    view.resize(w, h)
    item = scene.MapView(view.contentItem())
    item.setSize(view.contentItem().size())
    with qtbot.waitSignal(view.frameSwapped, timeout=10000):   # (a picture taken before the first frame is drawn
        view.show()                                            # with a scene of its own, then let go)
    item.setSize(view.contentItem().size())
    return view, item


def test_zooming_keeps_the_point_under_the_pointer_and_fit_shows_the_page(qtbot):
    view, item = _view(qtbot)
    try:
        item.set_page([(0.0, 0.0, 800.0, 600.0, 1.0, (0, 0, 0))], [], QRectF(0, 0, 800, 600))
        item.fit()
        assert item.scale_ == pytest.approx(0.5)
        before = item.to_page(123, 77)
        item.zoom_at(3.0, 123, 77)
        assert item.scale_ == pytest.approx(1.5)
        assert item.to_page(123, 77) == pytest.approx(before)
        item.zoom_at(1e9, 0, 0)
        assert item.scale_ == item.MAX_SCALE
    finally:
        view.close()


def test_a_page_draws_and_markers_move_without_being_rebuilt(qtbot):
    view, item = _view(qtbot)
    try:
        lines, labels, routes = sample.page(tracks=40, labels=20)
        item.set_page(lines, labels, QRectF(0, 0, sample.WIDTH, sample.HEIGHT))
        markers = sample.trains(routes, count=10)
        assert not hasattr(item, "markers") and not hasattr(scene, "MarkerLayer")   # (no layer the app never used in
        #                                                                             every map: audit 4)
        trains = sample.Trains(item)                            # (the timing script's trains, laid over the map)
        trains.set_markers(markers)
        item.fit()
        trains.move(sample.places(routes, list(markers), 0.0))
        first = view.grabWindow()
        nodes = dict(trains._nodes)
        assert len(nodes) == 10 and item.lines.triangle_count() == 2 * len(lines)
        trains.move(sample.places(routes, list(markers), 30.0))
        second = view.grabWindow()
        assert trains._nodes == nodes                           # the same nodes, moved
        assert first != second
        dark = sum(1 for x in range(0, 400, 3) for y in range(0, 300, 3) if first.pixelColor(x, y).lightness() < 200)
        assert dark > 50                                        # the track was drawn
    finally:
        view.close()


def test_the_scene_survives_pages_replaced_many_times(qtbot):
    """Each new page replaces every node: PySide frees a node Python lets go of, so the layers keep their own
    references (a freed attribute set or node ended the process in the first spike)."""
    view, item = _view(qtbot)
    try:
        trains = sample.Trains(item)
        for seed in range(12):
            lines, labels, routes = sample.page(seed=seed, tracks=20, labels=10)
            item.set_page(lines, labels, QRectF(0, 0, sample.WIDTH, sample.HEIGHT))
            trains.set_markers(sample.trains(routes, count=5, seed=seed))
            item.fit()
            assert not view.grabWindow().isNull()
    finally:
        view.close()


def test_the_packaged_exe_runs_only_the_helper_when_it_starts_one():
    """Owner's finding on 0.6: adding track map PDFs opened more windows over and over. The PDFs are read in a
    helper process that the exe starts by running itself again; freeze_support() must come first in its entry
    point, and the selftest (run on the built exe by the build) starts a helper to prove it."""
    import ast
    import inspect

    import tpt_qt.__main__ as entry
    tree = ast.parse(inspect.getsource(entry))
    guard = next(n for n in tree.body if isinstance(n, ast.If))
    first = guard.body[0]
    assert isinstance(first, ast.Expr) and ast.unparse(first.value) == "multiprocessing.freeze_support()"
    assert "isolate.run(os.getpid" in inspect.getsource(qt_app.selftest)


def test_the_built_app_loads_qt_plugins_only_from_its_own_folder(monkeypatch, tmp_path):
    """In the built app, QT_PLUGIN_PATH and the like are ignored and Qt's plug-in search is the app's own folder
    only, so nothing on the PC can make the window load another plug-in or QML."""
    import os
    import sys
    from PySide6.QtCore import QCoreApplication
    before = QCoreApplication.libraryPaths()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    for name in qt_app.FOREIGN_CODE_PATHS:
        monkeypatch.setenv(name, str(tmp_path / "elsewhere"))
    try:
        qt_app.own_plugins_only()
        assert not any(name in os.environ for name in qt_app.FOREIGN_CODE_PATHS)
        assert [os.path.normcase(p) for p in QCoreApplication.libraryPaths()] == [
            os.path.normcase(str(tmp_path / "PySide6" / "plugins")).replace("\\", "/")] or \
            [os.path.normcase(os.path.normpath(p)) for p in QCoreApplication.libraryPaths()] == [
            os.path.normcase(str(tmp_path / "PySide6" / "plugins"))]
    finally:
        QCoreApplication.setLibraryPaths(before)


def test_a_colour_with_more_strokes_than_one_mesh_holds_is_drawn_in_parts(qtbot):
    """Qt Quick numbers a batch's corners in 16 bits: a colour with more than MESH_MOST corners is split into
    meshes of at most that many (one mesh of them all joined triangles to the wrong corners: grey wedges and long
    straight lines across the network)."""
    from tpt_qt.trackmap.scene import MESH_MOST
    view, item = _view(qtbot)
    try:
        strokes = MESH_MOST // 6 * 2 + 5                       # two meshes full, and five strokes over
        lines = [(i * 0.01, 0.0, i * 0.01, 1.0, 1.0, (0, 0, 0)) for i in range(strokes)]
        item.set_page(lines, [], QRectF(0, 0, 800, 600))
        item.fit()
        view.grabWindow()
        root = item.lines._keep
        geometries = [g for g in root if hasattr(g, "vertexCount")]
        assert len(geometries) == 3 and max(g.vertexCount() for g in geometries) <= MESH_MOST
        assert sum(g.vertexCount() for g in geometries) == strokes * 6
    finally:
        view.close()


def test_a_new_scale_is_built_in_a_helper_thread_keeping_the_lines_shown(qtbot, monkeypatch):
    """A zoom settled on a large railway: its strokes are made again for the new widths in a helper thread; until
    they come, the ones shown stay. A build overtaken by a newer one is dropped."""
    import threading
    qt_app.make_app()
    layer = scene.LineLayer()
    layer.background = True
    layer.set_lines([(0.0, 0.0, 100.0, 0.0, 2.0, (0, 0, 0))], scale=1.0)
    first = layer._meshes
    gate = threading.Event()
    real = scene.quads
    monkeypatch.setattr(scene, "quads", lambda *a, **k: (gate.wait(10), real(*a, **k))[1])
    layer.set_scale(2.0)
    layer.set_scale(4.0)                                              # (asked again while the first is made)
    assert layer._meshes is first and not layer.settled()            # shown as it was meanwhile
    gate.set()
    qtbot.waitUntil(layer.settled, timeout=10000)
    half = abs(layer._meshes[(0, 0, 0)][1])                          # (a corner's y: half the width, in page units)
    assert half == pytest.approx(2.0 / 4.0 / 2.0)                    # built for the last scale asked for
    layer.set_lines([(0.0, 0.0, 10.0, 0.0, 2.0, (9, 9, 9))])         # new strokes: made now, not later
    assert (9, 9, 9) in layer._meshes


# The map's speed, measured in every build (4.37.21) and reported, not checked (4.37.26): a timing limit fails on a
# busy PC, and the full suite shares the PC with other work. On the owner's PC a page of 15,000 strokes builds in
# about 20 ms, and each frame takes 0.1 to 0.3 ms of Python and draws at the screen's rate (WARP, the software
# renderer the tests and GitHub's runners use, keeps up too). The figures are printed at the end of every run and in
# GitHub's run summary (conftest's 'timing' properties); packaging/qt_timing.py map measures the built app.
MAP_FRAMES = 60


def test_the_map_builds_and_draws_a_busy_page(qtbot, record_property):
    """packaging/qt_timing.py map's busy page (600 tracks, 600 names, trains moving), panned, zoomed and played a
    frame at a time: every frame is drawn, and its build, the Python each frame takes and the time between frames
    shown are reported."""
    import statistics
    import time
    view, item = _view(qtbot, 1200, 800)
    try:
        lines, labels, routes = sample.page()
        markers = sample.trains(routes)
        keys = list(markers)
        t0 = time.perf_counter()
        item.set_page(lines, labels, QRectF(0, 0, sample.WIDTH, sample.HEIGHT))
        trains = sample.Trains(item)
        trains.set_markers(markers)
        build_ms = 1000 * (time.perf_counter() - t0)
        item.fit()
        s0, x0, y0 = item.scale_, item.dx, item.dy
        work, shown = [], []
        for n in range(MAP_FRAMES):
            with qtbot.waitSignal(view.frameSwapped, timeout=10000):
                t = time.perf_counter()
                if n < MAP_FRAMES // 2:                                       # pan, then zoom about the centre
                    item.set_view(s0 * 2, x0 - n * 4, y0 - n * 2)
                else:
                    item.zoom_at(1.03 if n % 20 < 10 else 1 / 1.03, 600, 400)
                trains.move(sample.places(routes, keys, n / 60.0 * 15))      # playing at 15 min/s
                view.update()
                work.append(1000 * (time.perf_counter() - t))
            shown.append(time.perf_counter())
        gaps = [1000 * (b - a) for a, b in zip(shown[5:], shown[6:])]        # (the first frames left out)
        per_frame, median = statistics.mean(work[5:]), statistics.median(gaps)
        record_property("timing", f"map: build {build_ms:.0f} ms, Python {per_frame:.2f} ms a frame, median frame "
                                  f"{median:.1f} ms")
        assert item.lines.triangle_count() > 25000
        assert len(shown) == MAP_FRAMES
    finally:
        view.close()


def test_stage14_tab_reaches_every_control_on_every_tool_page(window, qtbot):
    """Keyboard only: from the first control, Tab visits every control a mouse could use on each tool page (shown,
    enabled and taking Tab focus) before it comes round again. A group of radio buttons is one stop, as in Windows:
    Tab goes to its chosen option and the arrow keys move between the options."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QRadioButton
    missed, groups = {}, 0
    for key, _name, ready in shell.TOOLS:
        if not ready:
            continue
        window.show_tool(key)
        page = window.page(key)
        qtbot.waitUntil(page.isVisible)
        wanted = {w for w in page.findChildren(QWidget) if w.isVisible() and w.isEnabled()
                  and w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.focusProxy() is None}
        if not wanted:
            continue
        first = min(wanted, key=lambda w: (w.mapTo(window, w.rect().topLeft()).y(),
                                           w.mapTo(window, w.rect().topLeft()).x()))
        first.setFocus(Qt.FocusReason.TabFocusReason)
        QApplication.processEvents()
        seen, order = set(), []
        for _ in range(4 * len(wanted) + 40):
            f = window.focusWidget()
            if f is not None:
                seen.add(f)
                order.append(f)
            window.focusNextChild()
            QApplication.processEvents()
        # (18 Dec 2026) what can still take Tab after the walk: a page finishes setting itself up while events
        # run, so Stock Tools' days are turned off ("Choose both CWNs first") a moment after it opens, sooner or
        # later as the PC is quicker or busier; noted before the walk, they were missed on GitHub and once here
        usable = {w for w in wanted if w.isVisible() and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus}
        left = {w for w in usable - seen if not (isinstance(w, QRadioButton) and any(
            isinstance(o, QRadioButton) and o.parent() is w.parent() for o in seen))}
        for r in {o for o in seen if isinstance(o, QRadioButton) and o.isChecked()}:
            r.setFocus(Qt.FocusReason.TabFocusReason)
            QApplication.processEvents()
            if QApplication.focusWidget() is r:
                qtbot.keyClick(r, Qt.Key.Key_Down)
                assert window.focusWidget() is not r and isinstance(window.focusWidget(), QRadioButton)
            else:
                # (18 Dec 2026) Qt moves between radio buttons only from the application's focus widget, which is
                # none while another window is active, as on GitHub's runner (5.0.4's branch build): there, the
                # group must have another option the arrow keys can reach
                assert any(isinstance(o, QRadioButton) and o is not r and o.isVisible() and o.isEnabled()
                           for o in r.parent().children()), r.text()
            groups += 1
        if left:
            def named(w):
                return f"{type(w).__name__} {w.objectName() or w.accessibleName() or ''}".strip()
            # (in full, with the way Tab went, as GitHub's runner once missed Stock Tools' days and the log cut it)
            missed[key] = {"missed": sorted(named(w) for w in left),
                           "tab went": [named(w) for w in order[:len(wanted) + 5]],
                           "active": QApplication.activeWindow() is window, "size": window.size().toTuple()}
    assert not missed, "\n" + "\n".join(f"{k}: {v}" for k, v in missed.items())
    assert groups >= 2                                    # (Stock Tools' and the Stats Pack's choices)


_CLOSED_AT_EXIT = """
import sys
sys.path[:0] = [{root!r}, {tests!r}]
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget
{start}
def window():
    w = QMainWindow()
    w.view = QQuickView()                       # (held by Python, as the map pages hold theirs)
    w.setCentralWidget(QWidget.createWindowContainer(w.view, w))
    w.show()
    app.processEvents()
    return w
closed, left = window(), window()
closed.close()
closed.deleteLater()                            # (queued, and nothing runs the queue again)
{end}
print("reached the end")
"""


@pytest.mark.parametrize("start, end", [
    ("from tpt_qt.app import make_app; app = make_app()", ""),                                     # the app's guard
    ("import conftest; app = QApplication([])", "conftest.put_windows_away()"),                    # the tests' own
], ids=["the app", "the tests"])
def test_a_map_window_closed_as_the_process_ends_does_not_end_it_badly(start, end):
    """A window with a map in it, closed but not yet deleted when the process ends: PySide deleted the map's view
    before the window, and Qt ended the process with an access violation (5.0.47)."""
    import os
    import subprocess
    import sys
    tests = os.path.dirname(os.path.abspath(__file__))
    code = _CLOSED_AT_EXIT.format(root=os.path.dirname(tests), tests=tests, start=start, end=end)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=240,
                         check=False)
    assert "reached the end" in out.stdout, out.stderr
    assert out.returncode == 0, f"exit code {out.returncode & 0xffffffff:#x}\n{out.stderr}"


def test_a_spin_boxs_unit_is_singular_at_one(qtbot):
    from PySide6.QtWidgets import QSpinBox

    from tpt_qt.widgets import count_suffix
    spin = QSpinBox()
    qtbot.addWidget(spin)
    spin.setRange(1, 50)
    spin.setValue(7)
    count_suffix(spin, "day")
    assert spin.text() == "7 days"
    spin.setValue(1)
    assert spin.text() == "1 day"
    spin.setValue(2)
    assert spin.text() == "2 days"
