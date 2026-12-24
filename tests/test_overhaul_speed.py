"""The window's speed fixes of the UI overhaul: the look applied once (start-up, theme, text size), no wait on a
network drive on the window's thread (recent files, Browse, Stock's readers, Live's refresh, Timing's drops), the
output name hints without the writers' modules, the background build of pages put back while the user types, the
guide's search and glyphs, the action bar's status line and Stop's icon. Synthetic data only; the window tests are
skipped where PySide6 is not installed."""
import os
import subprocess
import sys
import threading
import warnings

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont, QKeyEvent, QRawFont
from PySide6.QtWidgets import QApplication, QGroupBox, QPushButton

from cwn_compare.options import Options
from tpt_qt import app as qt_app, dialogs, shell, theme, widgets, workers

from shared_fixtures import ROOT


@pytest.fixture
def window(main_window):
    yield main_window(boxes_ok=True, recent=True, size=(1280, 820))
    theme.apply(QApplication.instance())               # (the next test starts in the default look)


@pytest.fixture
def sheets(monkeypatch):
    """Every stylesheet the app is given (each one polishes every widget again)."""
    app = QApplication.instance()
    got = []
    real = app.setStyleSheet

    def count(sheet):
        got.append(sheet)
        real(sheet)
    monkeypatch.setattr(app, "setStyleSheet", count)
    return got


# ------------------------------------------------------------------------------------- the look, applied once
def _unfollow_scheme(keep=None) -> None:
    """Windows other than `keep` stop following Windows' colour scheme. A window left from an earlier test may have
    been unhooked already (the two tests below both do this): PySide then warns rather than raises, so neither is
    reported."""
    from PySide6.QtGui import QGuiApplication
    for w in QApplication.topLevelWidgets():
        if isinstance(w, shell.MainWindow) and w is not keep:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                try:
                    QGuiApplication.styleHints().colorSchemeChanged.disconnect(w._recolour)
                except (RuntimeError, TypeError):
                    pass


def test_the_look_is_applied_with_one_stylesheet_and_not_again_when_nothing_changed(window, sheets):
    app = QApplication.instance()
    _unfollow_scheme()          # (theme.apply alone: a window following Windows' scheme restyles for its own theme)
    theme.apply(app, "dark", "large")
    assert len(sheets) == 1                         # (font, scheme and accent: one stylesheet at the end)
    theme.apply(app, "dark", "large")
    assert len(sheets) == 1                         # the same look: nothing polished again
    theme.set_text_size(app, "large")
    assert len(sheets) == 1


def test_a_theme_change_restyles_once_and_the_same_theme_not_at_all(window, sheets):
    _unfollow_scheme(keep=window)   # (an earlier test's window, closed but not yet gone, would follow it too)
    for mode in ("dark", "light", "contrast", "system"):
        before = len(sheets)
        window.set_theme(mode)
        assert len(sheets) - before == 1, mode      # (light and high contrast were styled twice)
        assert theme.current_setting() == mode
    window.set_theme("system")
    window.set_theme("system")
    assert len(sheets) == 4


def test_a_text_size_change_reaches_every_card_and_bold_text(window, sheets):
    """The stylesheet holds no sizes, but under a stylesheet a new app font reaches no widget until it is polished
    again, so a text size change keeps one restyle: card titles and semibold text follow the new size."""
    window.show_tool("stock")
    page = window.page("stock")
    window.set_text_size("large")
    assert len(sheets) == 1
    want = QApplication.instance().font().pointSizeF()
    card = page.findChildren(QGroupBox)[0]
    run = next(b for b in page.findChildren(QPushButton) if b.property("role") == "primary")
    for w in (card, run):
        assert abs(w.font().pointSizeF() - want) < 0.01 and w.font().weight() == QFont.Weight.DemiBold, w
    window.set_text_size("large")
    assert len(sheets) == 1                         # the same size: nothing done
    window.set_text_size("normal")
    assert len(sheets) == 2 and abs(card.font().pointSizeF() - QApplication.instance().font().pointSizeF()) < 0.01


def test_main_styles_the_app_once_in_the_saved_look_before_the_window_is_built(monkeypatch):
    """Start-up applied the theme twice (the second after the window was built: 160 ms of the start)."""
    from PySide6.QtWidgets import QWidget

    from tpt_qt import data_window, settings_file, update_window
    from tpt_qt.trackmap import renderer
    qt_app.make_app()                                   # (a QApplication for the window stand-in)
    saved = Options()
    saved.theme, saved.text_size = "dark", "large"
    calls = []

    class FakeApp:
        def exec(self):
            return 0

    class FakeWindow(QWidget):
        def __init__(self, opts=None):
            super().__init__()
            calls.append(("window", opts))
            self.opts, self.pending_update = opts, None

        def say_settings_problem(self):
            pass
    monkeypatch.setattr(settings_file, "load", lambda: saved)
    monkeypatch.setattr(qt_app, "make_app", lambda argv=None, theme_name="system", text_size="normal":
                        calls.append(("app", theme_name, text_size)) or FakeApp())
    monkeypatch.setattr(theme, "apply", lambda *a, **k: calls.append(("apply again",)))
    monkeypatch.setattr(shell, "MainWindow", FakeWindow)
    monkeypatch.setattr(renderer, "use_renderer", lambda: None)
    monkeypatch.setattr(update_window, "tidy_at_start", lambda w: None)
    monkeypatch.setattr(update_window, "startup_check", lambda w: None)
    monkeypatch.setattr(update_window, "finish_update", lambda p: None)
    monkeypatch.setattr(data_window, "startup_check", lambda w: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    assert qt_app.main([]) == 0
    assert calls == [("app", "dark", "large"), ("window", saved)]


# ------------------------------------------------------------------------------------- network drives
def test_a_network_path_is_told_from_its_text_without_asking_the_server():
    b = "\\"
    assert widgets.remote(b * 2 + "server" + b + "share" + b + "a.xls")
    assert widgets.remote("//server/share/a.xls")
    assert widgets.remote(b * 2 + "?" + b + "UNC" + b + "server" + b + "share")
    assert not widgets.remote(b * 2 + "?" + b + "C:" + b + "a.xls")
    assert not widgets.remote(os.path.join(ROOT, "README.md")) and not widgets.remote("")


@pytest.fixture
def far(monkeypatch, tmp_path):
    """Files under tmp_path/'far' count as on a network drive; every look at one on the window's thread is noted."""
    folder = tmp_path / "far"
    folder.mkdir()
    looked = []
    real_exists, real_isfile, real_isdir = os.path.exists, os.path.isfile, os.path.isdir

    def noted(real):
        def look(p):
            if str(p).startswith(str(folder)) and threading.current_thread() is threading.main_thread():
                looked.append(str(p))
            return real(p)
        return look
    monkeypatch.setattr(widgets, "remote", lambda p: str(p).startswith(str(folder)))
    monkeypatch.setattr(os.path, "exists", noted(real_exists))
    monkeypatch.setattr(os.path, "isfile", noted(real_isfile))
    monkeypatch.setattr(os.path, "isdir", noted(real_isdir))
    monkeypatch.setattr(widgets, "_GONE", {})
    return folder, looked


def test_recent_files_on_a_network_drive_are_looked_at_on_a_helper_thread(window, qtbot, tmp_path, far):
    folder, looked = far
    there, gone, here = folder / "there.xls", folder / "gone.xls", tmp_path / "here.xls"
    there.write_bytes(b"")
    here.write_bytes(b"")
    window.opts.recent["cwn"] = [str(gone), str(there), str(here), str(tmp_path / "moved.xls")]
    window.show_tool("stock")
    box = window.page("stock").orig
    box.show_recent()
    # listed at once (a file on this PC that is gone is left out as before), the network ones as there ...
    assert box.model.stringList() == [str(gone), str(there), str(here)] and not looked
    # ... and the helper takes out the one that is not
    qtbot.waitUntil(lambda: box.model.stringList() == [str(there), str(here)], timeout=5000)
    assert not looked
    box.show_recent()                                  # found missing: left out at once for a while
    assert box.model.stringList() == [str(there), str(here)]
    box.edit.setText("")
    assert widgets.start_folder(box) == str(folder) and not looked     # Browse: the folder, not looked at
    box.edit.completer().popup().hide()
    workers.wait()


def test_stock_reads_a_cwn_on_a_network_drive_without_looking_at_it_first(window, far):
    folder, looked = far
    window.show_tool("stock")
    page = window.page("stock")
    page.orig.set_text(str(folder / "a.xls"))
    page.upd.set_text(str(folder / "b.xls"))
    page._read_days()
    assert not looked
    workers.wait()


def test_live_refresh_takes_which_files_are_there_from_the_helper_thread(window, tmp_path, far):
    folder, looked = far
    window.show_tool("live")
    live = window.page("live")
    a, b = tmp_path / "a.vpt", folder / "b.vpt"
    a.write_text("x")
    b.write_text("x")
    live.auto.setChecked(True)
    live.result, live.watching = object(), {str(a): None, str(b): None}
    try:
        live._keep_watching({str(a): (1, 1), str(b): None})          # b: not read just now (gone or unreachable)
        watched = {os.path.normcase(os.path.normpath(p)) for p in live.fs_watch.files()}
        assert os.path.normcase(str(a)) in watched and os.path.normcase(str(b)) not in watched and not looked
    finally:
        live.watch_timer.stop()
        live.fs_watch.removePaths(live.fs_watch.files())
        live.result, live.watching = None, {}


def test_a_folder_dropped_from_a_network_drive_is_listed_on_a_helper_thread(window, qtbot, monkeypatch, far):
    from tpt_qt.timing import tab as timing_tab
    folder, looked = far
    monkeypatch.setattr(timing_tab, "remote", widgets.remote)
    (folder / "plan.xml").write_text("x")
    (folder / "gtr.vpt").write_text("x")
    window.show_tool("timing")
    page = window.page("timing")
    page.take_files([str(folder)], None)
    assert not looked
    qtbot.waitUntil(lambda: page.s4_boxes["vpt"].text() == str(folder / "gtr.vpt"), timeout=5000)
    assert page.s4_boxes["xml"].text() == str(folder / "plan.xml")


def _tasks(page):
    """Every task on a page's list (its boxes' choices)."""
    return [m for m in (page.task_box.itemData(n, Qt.ItemDataRole.UserRole) for n in range(page.task_box.count())) if m]


@pytest.mark.parametrize("tool", ["stock", "stats", "timing", "live"])
def test_run_looks_at_files_on_a_network_drive_on_a_helper_thread(window, qtbot, monkeypatch, tmp_path, far, tool):
    """Each file of a task was looked for on the window's thread as Run was pressed (audit 5.0.35, Low): on a server
    that did not answer, the window stood still for seconds. Every task with sample files, its files counted as on a
    network drive."""
    from rstools import samplefill
    folder, looked = far
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path / "data"))
    monkeypatch.setattr(samplefill, "folder", lambda: str(folder))
    monkeypatch.setattr(widgets, "sure", lambda *a, **k: True)         # (closing the window with a run going)
    window.show_tool(tool)
    page = window.page(tool)
    jobs, real = [], workers.start
    tried = 0
    for mode in _tasks(page):
        if not samplefill.has(tool, mode):
            continue
        page.set_mode(mode)
        page.clear_inputs()                              # (the samples of the task before)
        assert page.timetable_line.try_samples(), mode
        workers.wait()
        QApplication.processEvents()
        if tool == "stats":                              # (its fleets come from the print, read in the background)
            qtbot.waitUntil(lambda: not page._trent_pending(), timeout=10000)
        if not any(str(folder) in t for t in (page._boxes if tool == "live" else page.box_texts)().values()):
            continue
        jobs.clear()
        monkeypatch.setattr(workers, "start", lambda fn, name="": jobs.append(fn) if jobs else
                            (jobs.append("look"), real(fn, name))[1])
        looked.clear()
        page.run()
        page.run()                                       # (a second press while it looks starts nothing)
        assert page.running and jobs == ["look"] and page.status.text() == "Looking for the files on the network " \
            "drive...", mode
        qtbot.waitUntil(lambda: page._looking is None, timeout=20000)
        said = getattr(page, "result_bar", None) or page.action_bar.result
        assert len(jobs) > 1 and (page.running or page._pairing), (mode, said.accessibleDescription())
        assert not looked, (mode, looked[:3])
        monkeypatch.setattr(workers, "start", real)
        page._pairing = False
        page._stopped()
        tried += 1
    assert tried >= 3


def _held(monkeypatch, folder):
    """A network drive that does not answer until `let` is set."""
    let, asked = threading.Event(), threading.Event()
    real = os.path.isfile

    def slow(p):
        if str(p).startswith(str(folder)):
            asked.set()
            let.wait(20)
        return real(p)
    monkeypatch.setattr(os.path, "isfile", slow)
    return let, asked


@pytest.mark.parametrize("tool", ["stock", "stats", "timing", "live"])
def test_stop_ends_a_run_that_is_still_looking_on_a_network_drive(window, qtbot, monkeypatch, far, tool):
    folder, _looked = far
    window.show_tool(tool)
    page = window.page(tool)
    page.set_mode({"stock": "compare", "stats": "plans", "timing": "crosscheck", "live": "cwn"}[tool])
    boxes = [page.orig, page.upd] if tool == "stock" else [b for b in page.findChildren(widgets.FileBox)
                                                           if b.isVisibleTo(page)]
    let, asked = _held(monkeypatch, folder)
    for n, box in enumerate(boxes):
        box.edit.blockSignals(True)                     # (nothing reads them but the run)
        box.set_text(str(folder / f"{n}.xls"))
        box.edit.blockSignals(False)
    went = []
    monkeypatch.setattr(page, "_start", lambda *a: went.append(a))
    page.run()
    assert page.running and asked.wait(5) and page.run_bar.stop.isEnabled() and not page.run_bar.run.isEnabled()
    page.stop_run()
    assert not page.running and page.run_bar.run.isEnabled() and page.status.text().startswith("Stopped")
    let.set()
    workers.wait()
    QApplication.processEvents()
    assert not went and not page.running                 # (what it found is not acted on)
    page.run()                                           # (and the next run starts as usual)
    qtbot.waitUntil(lambda: bool(went), timeout=5000)
    assert not page.running and len(went) == 1


def test_the_window_closes_while_a_run_looks_on_a_network_drive(window, monkeypatch, far):
    from PySide6.QtWidgets import QMessageBox
    folder, _looked = far
    page = window.page("stock")
    let, asked = _held(monkeypatch, folder)
    for box in (page.orig, page.upd):
        box.edit.blockSignals(True)
        box.set_text(str(folder / "a.xlsx"))
        box.edit.blockSignals(False)
    went = []
    monkeypatch.setattr(page, "_start", lambda *a: went.append(a))
    monkeypatch.setattr(widgets, "sure", lambda *a, **k: True)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    page.run()
    assert asked.wait(5) and window.running()
    assert window.close() and not page.running
    let.set()
    workers.wait()
    QApplication.processEvents()
    assert not went


# ------------------------------------------------------------------------------------- lighter first use
def _modules_after(code: str) -> str:
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                         check=False)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_the_day_variants_name_hint_loads_no_openpyxl():
    """Picking 'Put each train's day variants in order' loaded openpyxl (180 ms) just for its output name."""
    got = _modules_after(
        "import sys\n"
        "from cwn_compare import stock_state\n"
        "f = stock_state.Fields(mode='reorder', util='C:/x/CWN week 32.xlsx')\n"
        "name = stock_state.default_output_name(f)\n"
        "print(bool(name), 'openpyxl' in sys.modules)")
    assert got == "True False"


def test_the_stats_pack_page_lists_fleets_without_making_the_users_fleet_file(window):
    from rstools.statspack import choices, fleet
    path = fleet.user_fleet_path()
    assert not os.path.exists(path)
    listing = choices.fleet_list(None, {}, {})
    assert listing.groups and not os.path.exists(path)         # (made where it is first needed, not here)
    assert listing.key == choices.fleet_list(None, {}, {}).key


def test_the_background_build_of_pages_waits_while_the_user_types(window, qtbot):
    window.start_prebuild(after=50)
    timer = window._prebuild_timer
    QApplication.sendEvent(window, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier,
                                             "a"))
    assert timer.isActive() and timer.remainingTime() > 300            # put back (PREBUILD_QUIET)
    qtbot.waitUntil(lambda: len(window.made) == len(shell.TOOLS) and window._input_watch is None, timeout=60000)


# ------------------------------------------------------------------------------------- the guide
def test_the_guide_searches_once_typing_pauses(window, qtbot):
    win = dialogs.guide_window(window, "CWNs")
    fills = []
    real = win._filter
    win._filter = lambda text: fills.append(text) or real(text)                 # (the window goes with the test)
    for ch in "platform":
        win.search.setText(win.search.text() + ch)
    assert not fills                                  # nothing rebuilt on each key ...
    qtbot.waitUntil(lambda: len(fills) == 1, timeout=3000)               # ... once, when typing pauses
    win.search.setText("berthing chart")
    assert 0 < len(win.items()) < len(win.entries) and len(fills) == 2  # (the list asked for: searched now)
    win.close()


def test_every_character_of_the_guide_is_in_the_windows_font():
    """A character the UI font lacks is drawn from another font, found on first use (164-195 ms for a section with
    a tick or a small triangle)."""
    qt_app.make_app()                                   # (fonts are listed once there is an app)
    family = theme.ui_family()
    if not family:
        pytest.skip("Windows' UI font is not installed")
    from rstools import guide
    raw = QRawFont.fromFont(QFont(family))
    text = "".join(ch + "".join(s + "".join(ps) for s, ps in secs) for ch, secs in guide.GUIDE)
    assert sorted({hex(ord(c)) for c in text if not raw.supportsCharacter(ord(c))}) == []


# ------------------------------------------------------------------------------------- the action bar
def test_a_long_status_line_never_widens_the_window(window, qtbot):
    window.show_tool("stock")
    page = window.page("stock")
    qtbot.wait(50)
    width = window.width()
    line = "Reading " + "a very long folder name\\" * 30 + "CWN.xls"
    page.status.setText(line)
    QApplication.processEvents()
    qtbot.wait(50)
    assert window.width() == width and window.minimumSizeHint().width() <= width
    assert page.status.shown().endswith("\u2026") and page.status.toolTip() == line
    page.status.setText("Ready")
    assert page.status.toolTip() == ""


def test_stop_has_its_icon_on_every_run_bar_and_job(window):
    from tpt_qt.widgets import JobControls, RunBar
    for key in ("stock", "live"):
        window.show_tool(key)
        for bar in window.page(key).findChildren(RunBar):
            assert not bar.stop.icon().isNull(), key            # (Live's Stop had none: only ActionBar set it)
    job = JobControls(widgets.QLabel())
    assert not job.stop.icon().isNull()
    window.set_theme("dark")
    assert not window.page("live").run_bar.stop.icon().isNull()
    job.deleteLater()
