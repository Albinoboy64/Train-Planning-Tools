"""The Qt window's shell (tpt_qt 0.2): menus (read as plain data, never opened), shortcuts, settings.json,
Saved settings, Recent outputs, the theme and text size, Settings, the smaller windows, drops and the Windows shell
hookups (mocked). Synthetic data only; skipped where PySide6 is not installed."""
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QMessageBox, QWidget

from cwn_compare.options import Options
from tpt_qt import app as qt_app, dialogs, menus, settings_file, shell, theme, workers


@pytest.fixture
def window(main_window):
    shown = []
    w = main_window(boxes_ok=True, recent=lambda paths: shown.append(list(paths)) or True)
    w.jump = shown
    return w


def _labels(items):
    return [i.label for i in items if not i.separator]


# ------------------------------------------------------------------------------------------------- menus as data
def test_the_settings_menu_items():
    items = menus.settings_menu("dark", "large")
    assert _labels(items)[:3] == ["Settings...", "Theme", "Text size"]
    assert items[0].key == "Ctrl+,"
    themes = next(i for i in items if i.label == "Theme").children
    assert [t.label for t in themes] == ["Follow Windows", "Light", "Dark", "High contrast"]
    assert [t.checked for t in themes] == [False, False, True, False]
    sizes = next(i for i in items if i.label == "Text size").children
    assert [s.key for s in sizes if s.key] == ["Ctrl++", "Ctrl+-", "Ctrl+0"]
    assert next(s for s in sizes if s.checked).data == "large"
    lists = [i for i in items if i.action == "settings" and i.data != "General"]
    assert [i.label for i in lists] == [label for label, _p in menus.LIST_ITEMS]
    assert all(i.enabled and not i.tip for i in lists)            # every Settings page is in the preview (0.6)
    assert _labels(items)[-2:] == ["Open settings folder", "Clear remembered inputs..."]


def test_the_help_menu():
    items = menus.help_menu()
    assert _labels(items) == ["User guide...", "Shortcuts and drag and drop...", "Project page on GitHub",
                              "Check for updates...", "Data updates...", "Error log...",
                              "Check this PC...",
                              "Third-party software and licences...", "About Train Planning Tools"]
    assert items[0].key == "F1" and all(i.enabled for i in items if not i.separator)


def test_saved_settings_menu_lists_this_tabs_first_and_greys_tabs_not_here():
    saved = {"0:B": {"tab": 0, "name": "B", "state": {}}, "0:a": {"tab": 0, "name": "a", "state": {}},
             "1:Pack": {"tab": 1, "name": "Pack", "state": {}}}
    items = menus.saved_menu(saved, 0, ready=[0])
    assert items[0].label == "Save Stock Tools settings as..." and items[0].enabled
    names = [i.label for i in items[3:5]]
    assert names == ["a", "B"]                                  # A-Z, case ignored
    assert [c.label for c in items[3].children if not c.separator] == [
        "Load", "Load and run", "Replace with the current settings...", "Rename...", "Delete..."]
    stats = next(i for i in items if i.label == "Stats Pack")
    pack = stats.children[0]
    assert not pack.children[0].enabled and pack.children[3].enabled          # can't load here, can rename
    assert next(i for i in items if i.label.startswith("Timing Tools")).label == "Timing Tools (none saved)"
    assert not menus.saved_menu({}, 0, ready=[])[0].enabled


def test_recent_outputs_menu(tmp_path):
    there = tmp_path / "a.xlsx"
    there.write_text("x")
    items = menus.outputs_menu([str(there), str(tmp_path / "gone.xlsx")])
    assert items[0].enabled and items[0].action == "open_output" and items[0].data == str(there)
    assert not items[1].enabled and items[1].label.endswith("(moved or deleted)")
    assert _labels(items)[-3:] == ["Open the newest output's folder", "Clear list", "Send to my other PC..."]
    assert _labels(menus.outputs_menu([])) == ["No outputs yet", "Send to my other PC..."]


# ------------------------------------------------------------------------------------------------- the window
def test_menus_and_shortcuts_are_on_the_window(window):
    bar = [a.text() for a in window.menuBar().actions()]
    assert bar == ["&Settings", "S&aved settings", "&Recent outputs", "&Help"]
    keys = {s.key().toString() for s in window.shortcuts}
    assert {"F5", "Ctrl+Return", "Esc", "Ctrl+1", "Ctrl+M", "Ctrl+Tab"} <= keys
    assert "Ctrl+," not in keys and "F1" not in keys           # on their menu items, not twice
    window.do("tool", "editor")
    assert window.current_tool() == "editor"
    window.do("next_tool", 1)
    assert window.current_tool() == "timetables"                # (first in the side list since stage 11)
    window.do("next_tool", 1)
    assert window.current_tool() == "stock"


def test_theme_and_text_size(window):
    window.do("text_size", "large")
    assert window.opts.text_size == "large"
    assert QApplication.font().pointSizeF() == pytest.approx(9 * 1.2)
    window.do("text_step", 1)
    assert window.opts.text_size == "xlarge"
    window.do("text_step", 0)
    assert window.opts.text_size == "normal"
    window.do("theme", "dark")
    assert window.opts.theme == "dark" and theme.current("dark") == "dark"
    accent = QApplication.palette().color(QApplication.palette().ColorRole.Accent).name().upper()
    assert accent == "#4CC2FF"                                  # the app's dark accent (rstools.palette)
    window.do("theme", "nonsense")
    assert window.opts.theme == "system"


def test_the_window_uses_settings_json():
    """The window's settings are settings.json, as every version's."""
    assert settings_file.path() == Options.settings_path()
    first = settings_file.load()
    first.theme = "light"
    assert settings_file.save(first) and os.path.exists(Options.settings_path())
    assert Options.load().theme == "light" and settings_file.load().theme == "light"


def test_recent_outputs_and_the_status_bar(window, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: opened.append(p) or "")
    out = tmp_path / "out.xlsx"
    out.write_text("x")
    window.open_outputs([str(out)])
    assert window.opts.recent_outputs == [str(out)] and window.jump[-1] == [str(out)]
    assert opened == []                                                   # not opened unless asked
    window.do("open_last")
    assert opened == [str(out)]
    window.opts.open_when_done = True
    window.open_outputs([str(out)])
    assert opened[-1] == str(out)
    window.do("clear_outputs")
    assert window.opts.recent_outputs == [] and window.jump[-1] == []


def test_ctrl_o_and_ctrl_d_work_on_the_page_shown(window, tmp_path, monkeypatch):
    """UXW-21: Ctrl+O opens what the page's last run made, else the newest output still there; Ctrl+D is Details."""
    opened = []
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: opened.append(p) or "")
    assert ("Ctrl+O", "open_last") in [s[:2] for s in menus.SHORTCUTS]
    window.do("open_last")
    assert opened == [] and window.statusBar().currentMessage() == "There is no output to open yet. Run a task first."
    old = tmp_path / "old.xlsx"
    old.write_text("x")
    window.opts.recent_outputs = [str(tmp_path / "gone.xlsx"), str(old)]
    window.do("open_last")
    assert opened == [str(old)]
    window.show_tool("stock")
    bar = window.page("stock").action_bar
    was = bar.details_button.isChecked()
    window.do("details")
    assert bar.details_button.isChecked() != was
    window.show_tool("live")
    window.do("details")                                                # (no Details there: nothing happens)


def test_only_documents_and_folders_are_opened(tmp_path):
    from tpt_qt.winhost import open_path
    assert "not opened from the app" in open_path(str(tmp_path / "tool.exe"))


class _Page(QWidget):
    """A tool page with saved-settings state, standing in for Stock Tools."""

    def __init__(self):
        super().__init__()
        self.state = {"mode": "compare", "original": ""}
        self.runs = 0
        self.running = False

    def get_state(self):
        return dict(self.state)

    def set_state(self, s):
        self.state = dict(s)

    @staticmethod
    def files_in_state(s):
        return [s["original"]] if s.get("original") else []

    def run(self):
        self.runs += 1


def test_saved_settings_save_rename_load_and_delete(window, monkeypatch, qtbot, tmp_path):
    page = _Page()
    window.made["stock"] = page
    monkeypatch.setattr(window, "_ask_name", lambda *a, **k: "Round 1")
    yes = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "question", yes)
    window.do("saved_save")
    assert window.opts.saved == {"0:Round 1": {"tab": 0, "name": "Round 1", "state": page.state}}
    monkeypatch.setattr(window, "_ask_name", lambda *a, **k: "Round 2")
    window.do("saved_rename", "0:Round 1")
    assert list(window.opts.saved) == ["0:Round 2"]
    page.state = {"mode": "batch", "original": ""}
    window.do("saved_load", "0:Round 2")
    assert page.state == {"mode": "compare", "original": ""}
    window.do("saved_run", "0:Round 2")
    qtbot.waitUntil(lambda: page.runs == 1, timeout=3000)
    window.opts.saved["0:Round 2"]["state"]["original"] = str(tmp_path / "gone.xlsx")
    window.do("saved_run", "0:Round 2")
    qtbot.wait(500)  # (fixed wait: nothing must run, so no condition to wait for)
    assert page.runs == 1                                        # a file is gone: loaded, not run
    window.do("saved_delete", "0:Round 2")
    assert window.opts.saved == {}


def test_files_dropped_on_the_window_go_to_the_page_and_keep_the_focus(window, tmp_path):
    got = []
    page = _Page()
    page.take_files = lambda paths, target: got.append(paths)
    window.made["stock"] = page
    box = QLineEdit(window)
    box.show()
    box.setFocus()
    f = tmp_path / "a.xlsx"
    f.write_text("x")
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(f))])
    event = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, data, Qt.MouseButton.NoButton,
                       Qt.KeyboardModifier.NoModifier)
    window.dropEvent(event)
    assert got == [[os.path.normpath(str(f))]]
    assert QApplication.focusWidget() is box


def test_crew_files_and_a_section4_pdf_dropped_anywhere_go_to_their_homes(window, qtbot, monkeypatch, tmp_path):
    """rstools.filekind: crew prints and compendiums to Settings > Crew rules (the prints ask for the XML), a
    Section 4 PDF from Stock Tools to Timing Tools; the rest to the page shown."""
    pytest.importorskip("reportlab")
    import test_crew_prints as made
    import test_timetable as tt
    from rstools.crew import compendium
    from tpt_qt.settings_window import CrewRulesPage
    monkeypatch.setattr(compendium, "folder", lambda w=None: w or str(tmp_path / "crew_rules"))
    asked, read = [], []
    monkeypatch.setattr(CrewRulesPage, "work_out", lambda self, prints, xmls: read.append((list(prints), xmls)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.No))
    got, timing = [], []
    stock, other = _Page(), _Page()
    stock.take_files = lambda paths, target: got.append(list(paths))
    other.take_files = lambda paths, target: timing.append(list(paths))
    window.made["stock"], window.made["timing"] = stock, other
    window.show_tool("stock")
    cwn = tmp_path / "a.xlsx"
    cwn.write_text("x")
    s4 = str(tmp_path / "s4.pdf")
    tt.write_s4_pdf(s4, [])
    crew = made.docx(tmp_path / "drivers.docx", made.TLGN)
    book = made.compendium_docx(tmp_path / "book.docx", made.BOOK)
    window.take_dropped([str(cwn), crew, s4, book])
    win = window.settings_win
    page = win.pages["Crew rules"]
    qtbot.waitUntil(lambda: not page.job.running, timeout=10000)          # (read on a helper thread since 5.0.33)
    assert win.current_page() == "Crew rules" and page.status.text().startswith("Read 10 lists")
    assert read == [([crew], [])] and asked and "Attune XML" in asked[0]
    assert got == [[str(cwn)]] and timing == [[s4]] and window.current_tool() == "timing"
    assert window.statusBar().currentMessage() == "Moved to Timing Tools, which checks Section 4 PDFs."
    win.close()


def test_the_taskbar_stop_button_reaches_the_window(window, monkeypatch, qtbot):
    """The window's messages go to winshell through nativeEvent (no subclassing): the preview's Stop button stops
    the current run, once Windows' message handling is over (never from inside it)."""
    import ctypes
    from rstools import winshell
    from tpt_qt.winhost import _MSG
    stopped = []
    monkeypatch.setattr(window, "stop_run", lambda: stopped.append(1))
    window.host.on_stop = window.stop_run
    assert window.host.attached
    msg = _MSG(int(window.winId()), 0x0111, (0x1800 << 16) | winshell.STOP_ID, 0)
    handled = window.host.native(b"windows_generic_MSG", ctypes.addressof(msg))
    assert handled == 0 and stopped == []
    qtbot.waitUntil(lambda: stopped == [1], timeout=5000)
    other = _MSG(int(window.winId()), 0x0005, 0, 0)
    assert window.host.native(b"windows_generic_MSG", ctypes.addressof(other)) is None


def test_a_run_finishing_in_the_background_notifies(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window.host, "notify", lambda t, m, ok=True: calls.append(("notify", t, ok)) or False)
    monkeypatch.setattr(window.host, "flash", lambda: calls.append(("flash",)) or True)
    monkeypatch.setattr(window.host, "failed", lambda: calls.append(("failed",)))
    monkeypatch.setattr(window, "isActiveWindow", lambda: False)
    window.notify_done("CWN comparison failed", "No sheet", ok=False)
    assert calls == [("failed",), ("notify", "CWN comparison failed", False), ("flash",)]
    assert "CWN comparison failed" in window.statusBar().currentMessage()


# ------------------------------------------------------------------------------------------------- windows
def test_the_smaller_windows_open_once_each(window, qtbot):
    for opener, attr in ((dialogs.about, "about_win"), (dialogs.shortcuts, "shortcuts_win"),
                         (dialogs.licences, "licences_win")):
        first = opener(window)
        qtbot.waitExposed(first)
        assert opener(window) is first and getattr(window, attr) is first
        if attr == "about_win":                     # (how new the map data is, the track model's date its own)
            from PySide6.QtWidgets import QLabel

            from rstools.network import datadates
            texts = [w.text() for w in first.findChildren(QLabel)]
            assert "Map data" in texts and datadates.rows()[0][2] in texts
        first.close()
    win = dialogs.guide_window(window, "CWNs")
    assert len(win.items()) > 10 and "CWNs" in win.page.toHtml()
    assert {win.list.topLevelItem(i).text(0) for i in range(win.list.topLevelItemCount())} >= {
        "CWNs", "Stats Pack", "Timing Tools", shell.guide_chapter("live"), "Track map"}
    win.search.setText("berthing chart")
    assert 0 < len(win.items()) < len(win.entries) + win.list.topLevelItemCount()
    win.close()


def test_the_error_log_hides_paths_and_names_until_asked(window, qtbot, tmp_path):
    from rstools import errorlog
    errorlog.write(f'Traceback\n  File "{tmp_path}\\secret\\plan.py", line 1\nValueError: boom')
    win = dialogs.error_log(window)
    assert win is not None and "boom" in win.shown() and "secret" not in win.shown()
    win.hide_ticks["paths"].setChecked(False)
    assert "secret" in win.shown()
    win.close()


def test_help_counts_the_error_logs_new_entries_until_it_is_opened(window, qtbot):
    """4.37.23: Help > Error log (2 new)... until the log is opened; then plain again until another entry comes."""
    from rstools import errorlog

    def label() -> str:
        return next(i.label for i in window.help_items() if i.action == "error_log")
    assert label() == "Error log..."
    errorlog.write("Traceback\nValueError: one")
    errorlog.write("Traceback\nValueError: two")
    assert label() == "Error log (2 new)..."
    window.open_error_log()
    assert label() == "Error log..." and window.opts.error_log_seen
    window.error_log_win.close()


def test_the_error_log_shows_each_kind_once_with_what_it_means(window, qtbot):
    """4.37.22: a list of the kinds of error above the log, the latest first; choosing one says what it means and
    shows its latest entry."""
    from rstools import errorlog
    for _ in range(2):
        errorlog.write("Traceback\nOSError: Network Rail refused the download (401).")
    errorlog.write('Traceback\n  File "tpt_qt\\x.py", line 1, in go\nValueError: boom')
    win = dialogs.error_log(window)
    qtbot.waitExposed(win)
    assert win.summary.topLevelItemCount() == 2
    first, second = win.summary.topLevelItem(0), win.summary.topLevelItem(1)
    assert first.text(0) == "Fault in the app" and first.text(1) == "1"
    assert second.text(1) == "2" and second.text(3) == dialogs.__version__
    assert "fault in the app" in win.advice.text() and "x.py" not in win.advice.text()
    win.summary.setCurrentItem(second)
    assert "Accounts and keys" in win.advice.text()
    assert win.box.textCursor().block().text().startswith("===== ")
    win.hide_ticks["content"].setChecked(False)                   # the list keeps its place as the ticks change
    assert win.summary.currentItem().text(1) == "2"
    win.close()


def test_settings_pages_and_a_list_saved_to_the_users_copy(window, qtbot):
    from tpt_qt.settings_window import PAGES, open_settings
    win = open_settings(window, "Depots")
    qtbot.waitExposed(win)
    page = win.pages["Depots"]
    assert page.model.rowCount() > 0
    page.add_row()
    page.model.item(page.model.rowCount() - 1, 0).setText("NEWDEPOT")
    assert page.dirty and page.save() and not page.dirty
    assert os.path.abspath(page.path) != os.path.abspath(page.spec.default)
    for name in PAGES:
        win.show_page(name)
    assert set(win.pages) == set(PAGES)
    from rstools import limits      # every limit a refusal names ('...' in Settings > File limits) has a box
    assert set(win.pages["File limits"].boxes) == set(limits.DEFAULTS)
    window.do("settings", "Section 4 rules")
    assert win.stack.currentWidget() is win.pages["Section 4 rules"]
    win.close()


def test_a_settings_list_is_searched_in_every_column(window, qtbot):
    """Search shows only the rows with the text in any column (any letter case); Add row clears it so the new row
    shows, and Remove takes only rows that are shown."""
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Depots")
    qtbot.waitExposed(win)
    page = win.pages["Depots"]
    page.load([{page.columns[0].name: "Brighton"}, {page.columns[0].name: "Selhurst"},
               {page.columns[-1].name: "near BRIGHTON"}])
    first = page.columns[0].name
    page.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)           # sorted by a heading: shown in that order
    assert page.shown_rows() == [1, 0, 2]
    assert [r.get(first, "") for r in page.rows()][:2] == ["Brighton", "Selhurst"]   # the file keeps its order
    page.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
    page.search.setText("brighton")
    assert page.shown_rows() == [0, 2] and page.shown.text() == "Showing 2 of 3 rows"
    page.table.selectAll()
    page.remove_rows()
    assert page.model.rowCount() == 1 and page.model.item(0, 0).text() == "Selhurst"
    page.search.setText("selhurst")
    page.add_row()
    assert page.search.text() == "" and page.shown_rows() == [0, 1]
    assert page.shown.text() == ""
    page.dirty = False
    win.close()


def _no_questions(monkeypatch, answer=QMessageBox.StandardButton.Yes):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: answer))


def _by_text(monkeypatch):
    """Yes to 'sure?' questions, and Save where the unsaved changes are asked about."""
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda _p, _t, _text, buttons=QMessageBox.StandardButton.Yes, *_a: QMessageBox.StandardButton.Save
        if buttons & QMessageBox.StandardButton.Save else QMessageBox.StandardButton.Yes))


def test_berthing_locations_are_edited_saved_and_put_back(window, qtbot, monkeypatch):
    from rstools.berthing import sets
    from tpt_qt.settings_window import open_settings
    _by_text(monkeypatch)
    win = open_settings(window, "Berthing locations")
    qtbot.waitExposed(win)
    page = win.pages["Berthing locations"]
    assert page.operator() == "SNGX" and page.table.rowCount() == len(sets.rows("SNGX"))
    assert page.info.text() == sets.describe("SNGX") and not page.dirty
    page.table.item(0, 3).setText("7")                              # a capacity
    assert page.dirty and page.save() and not page.dirty
    assert sets.info("SNGX")["saved"] and sets.rows("SNGX")[0]["Capacity"] == "7"
    assert page.info.text().startswith("Your SNGX locations")
    page.table.item(0, 3).setText("8")
    page.set_operator("TLGN")                                       # unsaved: Save saves them first
    assert page.operator() == "TLGN" and sets.rows("SNGX")[0]["Capacity"] == "8"
    assert page.table.rowCount() == 0 and "TLGN has no location set yet" in page.info.text()
    page.set_operator("SNGX")
    page.reset()
    assert not sets.info("SNGX")["saved"] and page.info.text() == sets.describe("SNGX")
    win.close()


def test_audit5_changed_berthing_notes_are_asked_about_before_they_go(window, qtbot, monkeypatch):
    """UI-1: notes typed and not saved went without a word when another location or timetable was chosen, or the
    window closed."""
    from rstools.berthing import notes
    from tpt_qt.settings_window import open_settings
    asked = []
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save, QMessageBox.StandardButton.Discard,
               QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard]

    def answer(_parent, _title, text, *_a, **_k):
        asked.append(text)
        return answers[len(asked) - 1]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(answer))
    win = open_settings(window, "Berthing notes")
    qtbot.waitExposed(win)
    page = win.pages["Berthing notes"]
    first, second = page.location.itemText(0), page.location.itemText(1)

    def choose(i):
        page.location.setCurrentIndex(i)
        page.location.activated.emit(i)
    choose(1)
    choose(0)
    assert not page.dirty and not asked                              # (nothing typed: nothing to ask)
    page.text.setPlainText("Shunt to Sdg 2")
    choose(1)                                                        # Cancel: still there
    assert first in asked[0] and page.location.currentText() == first
    assert page.dirty and page.text.toPlainText() == "Shunt to Sdg 2"
    choose(1)                                                        # Save: saved for the first location
    assert page.location.currentText() == second and not page.dirty
    assert notes.load()[page._tt()][page.berths[first][0]]["notes"] == ["Shunt to Sdg 2"]
    assert page.berths[second][0] not in notes.load()[page._tt()]
    page.side.setText("(no water)")
    page.timetable.setCurrentIndex(1)
    page.timetable.activated.emit(1)                                 # Discard: left out
    assert not page.dirty and page.berths[second][0] not in notes.load()[page.timetables[0]]
    page.text.setPlainText("Keep clear")
    assert win.unsaved() == ["Berthing notes"]
    win.reject()                                                     # Cancel: the window stays, the notes too
    assert win.isVisible() and page.text.toPlainText() == "Keep clear"
    monkeypatch.setattr(notes, "save", lambda data: False)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    assert not page.save() and page.dirty and page.text.toPlainText() == "Keep clear"
    win.reject()                                                     # Discard
    assert len(asked) == 5


def test_berthing_notes_are_changed_removed_and_put_back_per_timetable(window, qtbot, monkeypatch):
    _no_questions(monkeypatch)
    from rstools.berthing import notes
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Berthing notes")
    qtbot.waitExposed(win)
    page = win.pages["Berthing notes"]
    assert page.location.count() > 0 and page._berth() is not None
    assert page.state.text().startswith("The built-in layout's notes")
    page.text.setPlainText("Shunt to Sdg 2\n\nKeep clear")
    page.side.setText("(no water)")
    assert page.save()
    key = page._berth()[0]
    saved = notes.load()[page._tt()][key]
    assert saved["notes"] == ["Shunt to Sdg 2", "Keep clear"] and saved["label_note"] == "(no water)"
    assert page.state.text() == notes.state_text(saved, 1, page._tt())
    page.remove()
    assert notes.load()[page._tt()][key].get("removed") and page.state.text().startswith("Notes removed")
    page.reset()
    assert key not in notes.load().get(page._tt(), {})
    page.timetable.setCurrentIndex(1)
    page.timetable.activated.emit(1)
    page.copy()
    assert page.state.text().startswith("Copied from")
    _no_questions(monkeypatch, QMessageBox.StandardButton.Discard)   # (the copied notes were not saved)
    page.op.buttons["TLGN"].click()                                  # TLGN has no location set yet
    assert page.location.count() == 0 and "TLGN has no location set yet" in page.state.text()
    win.close()


def test_the_rules_page_lists_the_built_in_set_which_cannot_be_removed(window, qtbot, monkeypatch):
    from rstools import rules
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Section 4 rules")
    qtbot.waitExposed(win)
    page = win.pages["Section 4 rules"]
    sets_now = rules.list_sets()
    assert page.table.rowCount() == len(sets_now)
    built = next(r for r in range(page.table.rowCount()) if page.table.item(r, 1).text() == rules.BUILT_IN_S4)
    page.table.selectRow(built)
    assert page.selected() == rules.BUILT_IN_S4
    assert page.use_button.isEnabled() and not page.remove_button.isEnabled()
    page.remove(ask=False)
    assert len(rules.list_sets()) == len(sets_now)
    page.use()
    assert "is now the Section 4 rule set in use" in page.status.text()
    win.close()


def test_the_signalling_queue_needs_no_polling(qtbot):
    qt_app.make_app()
    q = workers.SignalQueue()
    got = []
    dispatcher = workers.Dispatcher(q, {"log": got.append})            # (kept: a dispatcher let go of stops reading)
    t = workers.start(lambda: q.put(("log", "hello")))
    t.join(5)
    qtbot.waitUntil(lambda: got == ["hello"], timeout=3000)
    assert dispatcher.q is q
    q.stop()
    from rstools.cancel import Cancelled
    errors = []

    def worker():
        try:
            q.put(("log", "more"))
        except Cancelled:
            errors.append("stopped")
    workers.start(worker).join(5)
    assert errors == ["stopped"]


def test_check_for_updates_opens_the_update_window(window, qtbot, monkeypatch):
    """Help > Check for updates: the newest release is looked up off the window's thread and said; a newer one can
    be downloaded (Download and install), the same one is called the latest."""
    from rstools import updater
    from tpt_qt import update_window
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="New things", page="https://github.com/x",
                          asset_api=updater.ASSET_API + "1", asset_size=1, digest="")
    monkeypatch.setattr(updater, "latest_release", lambda token="": rel)
    window.do("updates")
    win = window.update_win
    qtbot.waitUntil(lambda: "99.0.0" in win.head.text(), timeout=5000)
    assert win.install_button.isEnabled() and "New things" in win.notes.toPlainText()
    assert update_window.check_now(window) is win                     # one window at a time
    win.close()
    same = updater.Release(version=update_window.__version__, tag="v0", notes="", page="", asset_api="",
                           asset_size=0, digest="")
    other = update_window.UpdateWindow(window, same)
    assert other.head.text() == "You have the latest version" and not other.install_button.isEnabled()
    other.close()


def test_the_start_up_check_mentions_a_newer_version_in_the_banner(window, qtbot, monkeypatch):
    from rstools import updater
    from tpt_qt import update_window
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api="", asset_size=0, digest="")
    monkeypatch.setattr(updater, "latest_release", lambda token="": rel)
    window.opts.check_updates = True
    update_window.startup_check(window)
    qtbot.waitUntil(lambda: window.banner.isVisibleTo(window), timeout=5000)
    assert "99.0.0" in window.banner.text.text() and window.banner.action.text() == "Update..."
    window.banner.action.click()
    assert isinstance(window.update_win, update_window.UpdateWindow)
    window.update_win.close()


def test_the_updater_never_takes_a_classic_release():
    """Train Planning Tools Classic's releases (classic-v...) are never this app's update."""
    import io
    import json
    import urllib.request
    import pytest as _pytest
    from rstools import updater

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False
    data = {"tag_name": "classic-v3.42.170", "assets": [{"name": updater.ASSET, "url": updater.ASSET_API + "1",
                                                          "size": 5}]}
    real = urllib.request.urlopen
    urllib.request.urlopen = lambda *a, **k: Reply(json.dumps(data).encode())
    try:
        with _pytest.raises(updater.UpdateError, match="not one of this app's"):
            updater.latest_release()
    finally:
        urllib.request.urlopen = real


def test_audit_the_rules_page_tells_the_timing_tab_the_rule_set_in_use(window, qtbot, monkeypatch):
    from rstools import rules
    from tpt_qt.settings_window import open_settings
    timing = window.page("timing")
    told = []
    monkeypatch.setattr(timing, "show_rule_set", lambda: told.append(1))
    win = open_settings(window, "Section 4 rules")
    qtbot.waitExposed(win)
    page = win.pages["Section 4 rules"]
    built = next(r for r in range(page.table.rowCount()) if page.table.item(r, 1).text() == rules.BUILT_IN_S4)
    page.table.selectRow(built)
    page.use()
    assert told
    win.close()


def test_reading_tasks_started_from_settings_and_the_locations_window_show_their_steps_and_stop(window, qtbot,
                                                                                               monkeypatch):
    """Add Section 4 rule set, Make from XML and Find berthing locations show each file being read beside a moving
    bar, and Stop ends them after that file with nothing changed (workers.run_job, widgets.JobControls)."""
    import threading
    from rstools import rules
    from rstools.berthing import engine
    from tpt_qt.settings_window import open_settings
    from tpt_qt.stock.locations import LocationsDialog
    go = threading.Event()
    added: list = []

    def slow_add(name, paths, log=lambda m: None):
        for p in paths:
            log(f"Reading {os.path.basename(p)}")
            go.wait(10)
        added.append(name)
        return {}
    monkeypatch.setattr(rules, "add_section4_set", slow_add)
    win = open_settings(window, "Section 4 rules")
    qtbot.waitExposed(win)
    page = win.pages["Section 4 rules"]
    page.add_files("Stopped set", ["C:/x/a.pdf", "C:/x/b.pdf"])
    qtbot.waitUntil(lambda: page.status.text() == "Reading a.pdf")
    assert page.job.isVisible() and not page.add_button.isEnabled()
    page.job.stop.click()
    assert page.status.text() == "Stopping..."
    go.set()
    qtbot.waitUntil(lambda: page.status.text() == "Stopped: no rule set was added.")
    assert not page.job.isVisible() and page.add_button.isEnabled() and added == []

    def bad_xml(paths, op, log=lambda m: None, **kw):
        log("Reading tl.xml")
        raise engine.BerthingError("No TLGN units berth overnight in the XML.")
    monkeypatch.setattr(engine, "make_location_set", bad_xml)
    monkeypatch.setattr("tpt_qt.settings_window.QFileDialog.getOpenFileNames",
                        staticmethod(lambda *a, **k: (["C:/x/tl.xml"], "")))
    win.show_page("Berthing locations")
    berth = win.pages["Berthing locations"]
    berth.make()
    assert not berth.op.isEnabled()                # (5.0.75: the chart type waits until the locations are made)
    qtbot.waitUntil(lambda: berth.make_button.isEnabled())
    assert not berth.job.isVisible() and "Stopped" not in berth.info.text() and berth.op.isEnabled()
    win.close()

    found_go = threading.Event()

    def find(log):
        log("Reading one.xml")
        found_go.wait(10)
        log("Reading two.xml")
        return []
    dlg = LocationsDialog(window, "TLGN", [], find)
    qtbot.addWidget(dlg)
    dlg.show()
    dlg._find()
    qtbot.waitUntil(lambda: dlg.status.text() == "Reading one.xml")
    found_go.set()
    qtbot.waitUntil(lambda: dlg.find_button.isEnabled())
    assert not dlg.job.isVisible() and dlg.status.text() != "Stopped: no locations were added."
    dlg.close()
    # K17: closed while Find reads the XML, the job is stopped (not left reading); one location found is singular
    from rstools.berthing import auto
    assert auto.found_text([object()]) == "1 berthing location found." and auto.FIND_BUTTON in auto.intro("TLGN")
    found_go.clear()
    dlg = LocationsDialog(window, "TLGN", [], find)
    qtbot.addWidget(dlg)
    dlg.show()
    dlg._find()
    qtbot.waitUntil(lambda: dlg.status.text() == "Reading one.xml")
    dlg.reject()
    assert dlg.q.stopping
    found_go.set()


def test_the_shortcuts_window_lists_every_key_the_live_view_and_track_map_pages_set(window):
    """Each page's own keys (QShortcuts on the page) are in tpt_qt.menus.PAGE_SHORTCUTS, which the Shortcuts window
    shows under the tool's name."""
    import re
    from PySide6.QtGui import QShortcut
    listed = {tool: " ".join(k for k, _w in rows) for tool, rows in menus.PAGE_SHORTCUTS}
    run_pages = "Stock Tools, Stats Pack and Timing Tools"
    for tool, key in (("Timetable editor", "editor"),
                      ("Track map", "trackmap"), ("Side by side", "live"), (run_pages, "stock"), (run_pages, "stats"),
                      (run_pages, "timing")):
        page = window.page(key)
        keys = {sc.key().toString() for sc in page.findChildren(QShortcut)}
        words = set(re.split(r"[ ,]+", listed[tool].replace(" or ", " ")))
        missing = [k for k in keys if k and k.replace("Esc", "Escape") not in words and k not in words
                   and not (k == "Escape" and "Esc" in words) and not (k == "=" and "+" in words)]
        assert not missing, (tool, missing)
    win = dialogs.shortcuts(window)
    texts = [w.text() for w in win.findChildren(QLabel)]
    assert "Track map" in texts and "Find a train or location" in texts and "Side by side" in texts
    win.close()


def test_a_file_box_takes_a_quoted_path_offers_its_recent_files_and_browses_from_its_folder(window, qtbot, tmp_path):
    """Windows' Copy as path puts quotes round a path: they go. A click in the empty box (or Down) lists the recent
    files without typing; Browse opens in the folder of the file shown, else of the newest recent one."""
    from tpt_qt import widgets
    old = tmp_path / "old"
    old.mkdir()
    recent = [str(old / "a.xlsx"), str(tmp_path / "b.xlsx")]
    (old / "a.xlsx").write_bytes(b"")
    box = widgets.FileBox("Original CWN:", lambda: recent, widgets.open_files("Choose", "Excel (*.xlsx)"))
    qtbot.addWidget(box)
    box.show()
    box.edit.setText(f'"{tmp_path / "c.xlsx"}"')
    box.edit.editingFinished.emit()
    assert box.text() == str(tmp_path / "c.xlsx") and box.edit.text() == box.text()
    assert widgets.start_folder(box) == str(tmp_path)                      # the file shown's folder
    box.edit.setText("")
    assert widgets.start_folder(box) == str(old)                           # else the newest recent file's
    box.show_recent()
    assert box.edit.completer().popup().isVisible() and box.model.stringList() == recent
    box.edit.completer().popup().hide()


def test_live_data_errors_are_plain_and_an_earlier_test_cannot_end_a_later_one(window, qtbot, tmp_path, monkeypatch):
    """A folder that cannot be written gives a plain message (no system text); the account test's answer or time up
    for an earlier test leaves a later one running."""
    from rstools import errorlog
    from rstools.livefeed import account, sclass
    from tpt_qt.settings_window import open_settings
    _no_questions(monkeypatch)
    win = open_settings(window, "Accounts and keys")
    qtbot.waitExposed(win)
    page = win.pages["Accounts and keys"]
    with monkeypatch.context() as m:
        def refuse(*_a, **_k):
            raise PermissionError(13, "Access is denied", str(tmp_path / "x"))
        m.setattr(sclass, "add_table", refuse)
        m.setattr(sclass, "remove_tables", refuse)
        m.setattr(account, "save", refuse)
        m.setattr(errorlog, "write", lambda text: "")
        page.add_tables([str(tmp_path / "t.txt")])
        assert "was not added: it could not be read" in page.status.text()
        page.remove_tables()
        assert page.status.text().startswith("The tables could not all be removed.")
        assert page.save() is False and page.status.text().startswith("The account could not be saved.")
        assert "denied" not in page.status.text()

    class Client:
        stopped = False

        def stop(self, wait: float = 0.0) -> None:
            self.stopped = True
    old, new = Client(), Client()
    page._test = new
    page._tested("", old)                                       # an earlier test's time up
    assert page._test is new and not new.stopped
    page._tested("Connected", new)
    assert page._test is None and new.stopped and page.status.text() == "Connected: the account works."
    win.close()


def test_the_track_map_reads_its_xml_only_when_first_shown(qtbot, tmp_path, monkeypatch):
    """The track map page built ahead (the prebuild) reads no Attune XML, warms no network and asks nothing until it
    is first shown."""
    from rstools.network import model
    from tpt_qt.trackmap.window import MapPage
    qt_app.make_app()
    xml = tmp_path / "plan.xml"
    xml.write_text("<x/>", encoding="utf-8")
    warmed: list = []
    monkeypatch.setattr(model, "warm", lambda: warmed.append(1))
    monkeypatch.setattr(MapPage, "_xml_changed", lambda self, *a: None)
    monkeypatch.setattr(MapPage, "_check_outdated", lambda self: None)
    w = shell.MainWindow(Options(trackmap_xml=str(xml)), save_settings=False)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    page = w.page("trackmap")
    assert page.xml.text() == "" and not page._started and not warmed
    w.show_tool("trackmap")
    assert page._started and page.xml.text() == str(xml)
    qtbot.waitUntil(lambda: bool(warmed), timeout=5000)
    w.close()


def test_signalling_tables_are_added_and_removed_in_live_data(window, qtbot, tmp_path, monkeypatch):
    _no_questions(monkeypatch)
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Accounts and keys")
    qtbot.waitExposed(win)
    page = win.pages["Accounts and keys"]
    assert page.tables.text() == "None added" and not page.remove_tables_button.isEnabled()
    table = tmp_path / "table.txt"
    table.write_text("Address Identity\nZZ00:0 S101(OFF)\nZZ00:1 R101A(M)\n", encoding="utf-8")
    (tmp_path / "empty.txt").write_text("no table here\n", encoding="utf-8")
    page.add_tables([str(table), str(tmp_path / "empty.txt")])
    assert page.tables.text() == "2 bits for ZZ" and page.remove_tables_button.isEnabled()
    assert page.status.text().startswith("Added 2 bits for ZZ.") and "was not added" in page.status.text()
    page.remove_tables()
    assert page.tables.text() == "None added" and page.status.text().startswith("The signalling tables are removed")
    win.close()


def test_many_signalling_tables_keep_live_data_its_width(window, qtbot, tmp_path, monkeypatch):
    """Tables for 75 areas: the line counts them (the names in its tooltip), the message after adding is one
    sentence, and the page is no wider than with none added."""
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Accounts and keys")
    qtbot.waitExposed(win)
    page = win.pages["Accounts and keys"]
    wide = page.sizeHint().width()
    paths = []
    for i in range(75):
        area = f"{chr(65 + i // 10)}{i % 10}"
        table = tmp_path / f"{area}.txt"
        table.write_text(f"Address Identity\n{area}00:0 S{i + 101}(OFF)\n", encoding="utf-8")
        paths.append(str(table))
    page.add_tables(paths)
    assert page.tables.text() == "75 bits for 75 areas" and "H4" in page.tables.toolTip()
    assert page.status.text() == "Added 75 bits for 75 areas. Live trains uses them the next time it is switched on."
    assert page.sizeHint().width() <= wide
    _no_questions(monkeypatch)
    page.remove_tables()
    win.close()


def test_esc_and_enter_in_settings_never_lose_or_save_changes_unasked(window, qtbot, monkeypatch):
    """Esc asks about unsaved changes as the close button does (a dialog's own Esc closed it without asking), and
    no button on a page is a default one, so Enter in a list never saves it."""
    from PySide6.QtWidgets import QPushButton

    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Depots")
    qtbot.waitExposed(win)
    page = win.pages["Depots"]
    assert not any(b.autoDefault() or b.isDefault() for b in page.findChildren(QPushButton))
    page.add_row()
    assert page.dirty
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard]
    asked: list = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a) or answers.pop(0)))
    for sc in window.shortcuts:              # (a hidden desktop can leave the main window active: its Esc
        sc.setEnabled(False)                 # would take the key, as it never can with Settings in front)
    win.nav.setFocus()                       # (in a cell being edited Esc first ends the edit)
    qtbot.keyClick(win.nav, Qt.Key.Key_Escape)
    assert len(asked) == 1 and win.isVisible() and page.dirty
    qtbot.keyClick(win.nav, Qt.Key.Key_Escape)
    assert len(asked) == 2
    from tpt_qt.widgets import alive
    qtbot.waitUntil(lambda: not alive(win) or not win.isVisible(), timeout=3000)


def test_f1_and_esc_on_the_track_map(window, qtbot, monkeypatch):
    """F1 on the track map opens the guide at its chapter (its 'mode' is a time box, not a task), and the window's
    own Esc gives way to the map's there, so the key is not ambiguous (then neither ran)."""
    from PySide6.QtGui import QKeySequence

    from tpt_qt.trackmap.window import MapPage
    monkeypatch.setattr(MapPage, "_check_outdated", lambda self: None)
    opened: list = []
    monkeypatch.setattr(dialogs, "guide_window", lambda w, chapter, section=None: opened.append((chapter, section)))
    window.show_tool("trackmap")
    window.open_guide()
    assert opened and opened[0][0] == shell.GUIDE_CHAPTERS["trackmap"]
    esc = [sc for sc in window.shortcuts if sc.key() == QKeySequence("Escape")]
    assert esc and not any(sc.isEnabled() for sc in esc)
    window.show_tool("stock")
    assert all(sc.isEnabled() for sc in esc)


def test_a_settings_list_that_cannot_be_read_is_kept_aside_before_it_is_shown_empty(window, qtbot):
    """H6: an unreadable list showed empty, and Save then wrote the empty list over the planner's own."""
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Depots")
    page = win.pages["Depots"]
    page.add_row()
    page.model.item(page.model.rowCount() - 1, 0).setText("NEWDEPOT")
    assert page.save()
    path = page.path
    win.close()
    with open(path, "wb") as fh:
        fh.write(b"\x00\x01\x02" * 1000)
    win = open_settings(window, "Depots")
    page = win.pages["Depots"]
    assert page.model.rowCount() == 0 and "could not be read" in page.status.text()
    folder, name = os.path.split(path)
    kept = [n for n in os.listdir(folder) if n.startswith(os.path.splitext(name)[0] + " (damaged")]
    import pathlib
    assert kept and pathlib.Path(folder, kept[0]).read_bytes() == b"\x00\x01\x02" * 1000
    win.close()


def _fleet(window, qtbot):
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Fleet data")
    qtbot.waitExposed(win)
    return win, win.pages["Fleet data"]


def test_a_settings_list_is_not_saved_with_rows_that_make_no_sense_or_none(window, qtbot, monkeypatch):
    """UXD-6: nonsense was saved, and a list emptied and saved came back as the built-in one without a word."""
    from rstools import csvfile
    said, asked = [], []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2]) or answers.pop(0)))
    win, page = _fleet(window, qtbot)
    n, file = page.model.rowCount(), csvfile.read(page.path)
    page.add_row()
    page.add_row()
    page.model.item(n + 1, 0).setText(page.model.item(0, 0).text())
    assert page.save() is False and page.dirty and csvfile.read(page.path) == file
    assert f"is in rows 1 and {n + 2}. Keep one of them." in said[0]
    page.model.setRowCount(0)
    assert page.save() is False and "There are no rows left in Fleet data" in asked[0]
    assert page.save() is True and page.model.rowCount() == n and page.status.text() == "Back to the built-in list."
    win.close()


def test_a_list_saved_twice_at_one_moment_is_seen_as_changed(tmp_path):
    """Two saves in one tick of Windows' clock, of the same length, had the same stamp: Save wrote over the second."""
    from rstools import csvfile
    from tpt_qt import settings_window
    path = str(tmp_path / "list.csv")
    stamps = []
    for value in ("4242", "4444"):
        assert csvfile.write(path, ["Spare Units"], [{"Spare Units": value}])
        os.utime(path, ns=(10 ** 18, 10 ** 18))
        stamps.append(settings_window._stamp(path))
        assert settings_window._stamp(path) == stamps[-1]
    assert stamps[0] != stamps[1] and settings_window._stamp(str(tmp_path / "none.csv")) != stamps[1]


def test_excel_and_a_settings_list_do_not_write_over_each_other(window, qtbot, monkeypatch):
    """UXD-7: Open in Excel opened the list without the page's changes, and Save wrote over what Excel had saved."""
    from rstools import csvfile
    from tpt_qt import settings_window
    opened, asked, choices = [], [], []
    monkeypatch.setattr(window, "open_outputs", lambda paths, **k: opened.append(paths))
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2]) or answers.pop(0)))
    monkeypatch.setattr(settings_window, "_changed_outside", lambda parent, name: choices.pop(0))
    win, page = _fleet(window, qtbot)

    def excel(spare, extra=""):
        headings, rows = csvfile.read(page.path)
        rows[0]["Spare Units"] = spare
        if extra:
            headings.append(extra)
            rows[0][extra] = "mine"
        assert csvfile.write(page.path, headings, rows)

    def kept():
        return csvfile.read(page.path)[1][0]
    col = [c.name for c in page.columns].index("Spare Units")
    page.model.item(0, col).setText("41")
    page.open_file()                                        # (Cancel)
    assert not opened and page.dirty and "Save the changes to Fleet data first?" in asked[0]
    page.open_file()                                        # (Save)
    assert opened == [[page.path]] and not page.dirty and kept()["Spare Units"] == "41"
    excel("4242", extra="My column")
    page.look_again()                                       # (as when Settings comes to the front)
    assert page.model.item(0, col).text() == "4242" and "changed outside this page" in page.status.text()
    assert page.columns[-1].name == "My column" and page.save() and kept()["My column"] == "mine"
    page.model.item(0, col).setText("43")
    excel("4444")
    page.look_again()
    assert page.model.item(0, col).text() == "43"           # (changed here: left for Save to ask)
    choices[:] = ["cancel", "save"]
    assert page.save() is False and page.dirty and kept()["Spare Units"] == "4444"
    assert page.save() is True and kept()["Spare Units"] == "43"
    page.model.item(0, col).setText("45")
    excel("4646")
    choices[:] = ["file"]
    assert page.save() is False and not page.dirty and page.model.item(0, col).text() == "4646"
    win.close()


def test_the_question_about_a_list_changed_outside_has_three_answers(window, qtbot, monkeypatch):
    from tpt_qt import settings_window
    for text, answer in (("Save this page's rows", "save"), ("Show the changed list", "file"), ("Cancel", "cancel")):
        def press(box, text=text):
            box.show()
            next(b for b in box.buttons() if b.text().replace("&", "") == text).click()
            return 0
        monkeypatch.setattr(QMessageBox, "exec", press)
        assert settings_window._changed_outside(window, "Depots") == answer


def test_berthing_locations_say_which_rows_have_no_sheet_or_berth(window, qtbot, monkeypatch):
    """UXD-6, UXD-7: rows with no sheet or berth were dropped without a word, and Save wrote over a berth list changed
    in Excel."""
    from rstools import csvfile
    from rstools.berthing import mapping, sets
    from tpt_qt import settings_window
    said, choices = [], ["cancel", "save"]
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    monkeypatch.setattr(settings_window, "_changed_outside", lambda parent, name: choices.pop(0))
    win = settings_window.open_settings(window, "Berthing locations")
    page = win.pages["Berthing locations"]
    page.table.item(0, 2).setText("")
    assert page.save() is False and "Row 1: Berth is blank." in said[0] and not sets.info("SNGX")["saved"]
    page.reload()
    page.table.item(0, 3).setText("7")
    path = mapping.ensure_user_copy()
    headings, rows = csvfile.read(path)
    assert csvfile.write(path, headings, rows + [{**rows[0], "Berth": "Extra"}])
    assert page.save() is False and not sets.info("SNGX")["saved"]
    assert page.save() is True and sets.info("SNGX")["saved"]
    page.dirty = False
    win.close()


def test_accounts_refuse_nonsense_and_ask_for_an_email_only_when_one_is_missing(window, qtbot, monkeypatch):
    """UXD-10: nonsense was saved, an HSP key alone brought a request for an email, Forget sat in Network Rail's card,
    and the sign-up addresses were plain text."""
    from PySide6.QtWidgets import QGroupBox, QLabel, QPushButton

    from rstools.livefeed import account
    from tpt_qt.settings_window import open_settings
    monkeypatch.setattr(account, "_protect", lambda text: "dpapi:" + text)
    win = open_settings(window, "Accounts and keys")
    page = win.pages["Accounts and keys"]
    page.email.setText("someone")
    page.hsp_key.setText("a key")
    assert page.save() is False and page.status.text().startswith("Nothing was saved. 'someone' is not an email")
    assert account._read().get("hsp_key") is None
    page.email.setText("")
    url = page.kb_boxes["stations"][0]
    url.setText("raildata.org.uk/stations")
    assert page.save() is False and "https://" in page.status.text()
    url.setText("")
    assert page.save() is True and page.status.text() == "Saved." and account._read()["hsp_key"]
    page.email.setText("me@example.com")
    assert page.save() is True and page.status.text() == "Saved. Live trains also needs the account's password."
    forget = next(b for b in page.findChildren(QPushButton) if b.text() == "Forget the account and keys...")
    above = forget.parentWidget()
    while above is not page:
        assert not isinstance(above, QGroupBox)
        above = above.parentWidget()
    links = [x for x in page.findChildren(QLabel) if x.openExternalLinks()]
    assert [x.toolTip() for x in links] == [account.SIGN_UP, account.MARKETPLACE, account.MARKETPLACE]
    win.close()


def test_compendiums_are_read_off_the_windows_thread_and_a_missing_one_is_said_plainly(window, qtbot, monkeypatch,
                                                                                       tmp_path):
    """UXD-16: the window froze while compendiums were read, a missing file gave Windows' own words, and Cancel at the
    XML went on without one."""
    import threading

    from rstools.crew import compendium
    from tpt_qt.settings_window import CrewRulesPage
    monkeypatch.setattr(compendium, "folder", lambda w=None: w or str(tmp_path / "crew_rules"))
    go, on = threading.Event(), []

    def add(paths):
        on.append((threading.current_thread() is threading.main_thread(), [os.path.basename(p) for p in paths]))
        go.wait(10)
        return {}, []
    monkeypatch.setattr(compendium, "add", add)
    page = CrewRulesPage(window)
    qtbot.addWidget(page)
    (tmp_path / "here.docx").write_bytes(b"x")
    page.read_files([str(tmp_path / "gone.docx"), str(tmp_path / "here.docx")])
    assert page.job.running and not page.read_button.isEnabled() and not page.points_button.isEnabled()
    read = []
    monkeypatch.setattr(page, "work_out", lambda prints, xmls: read.append(xmls))
    B = QMessageBox.StandardButton
    answers = [B.Cancel, B.Yes, B.Yes, B.No]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: answers.pop(0)))
    picks = [("", ""), ("plan.xml", "")]
    monkeypatch.setattr("tpt_qt.settings_window.QFileDialog.getOpenFileName", lambda *a, **k: picks.pop(0))
    for _i in range(4):
        page.take_prints(["prints.docx"])
    assert read == [["plan.xml"], []]                       # (Cancel at the question or the XML: nothing read)
    ran = []
    page._begin("Next...", "points", lambda log: ran.append(1) or ("Read", 0, 0))      # (waits for the first)
    assert not ran
    go.set()
    qtbot.waitUntil(lambda: bool(ran) and not page.job.running, timeout=10000)
    assert on == [(False, ["here.docx"])]
    assert page.status.text().startswith("No lists were read. gone.docx was not read: it could not be found. Choose it "
                                         "again. Read.")
    assert page.read_button.isEnabled() and page.points_button.isEnabled()


def test_the_update_window_tries_again_and_cancels_a_download(window, qtbot, monkeypatch, tmp_path):
    """UXD-13: no Try again after a failed check, no way to cancel a download, and Download and install greyed under
    'You have the latest version'."""
    import threading

    from rstools import updater
    from tpt_qt import update_window, workers
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=1, digest="")
    same = updater.Release(version=update_window.__version__, tag="v0", notes="", page="", asset_api="", asset_size=0,
                           digest="")
    answers = [updater.UpdateError("Offline."), same, rel]

    def latest(token=""):
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(updater, "latest_release", latest)
    win = update_window.UpdateWindow(window)
    win.show()
    qtbot.waitUntil(win.again_button.isVisible, timeout=5000)
    assert win.head.text() == "Could not check for updates" and win.install_button.isHidden()
    win.again_button.click()
    assert win.again_button.isHidden() and not win.bar.isHidden()
    qtbot.waitUntil(lambda: win.head.text() == "You have the latest version", timeout=5000)
    assert win.install_button.isHidden() and win.again_button.isHidden()
    win.check()
    qtbot.waitUntil(win.install_button.isVisible, timeout=5000)
    assert win.cancel_button.isHidden()

    monkeypatch.setattr(updater, "download_target", lambda r: str(tmp_path / "new.zip"))
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2])))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: asked.append(a[2])))
    for late in (False, True):                              # (cancelled while it comes in, and once it is all there)
        go, started = threading.Event(), threading.Event()

        def download(r, target, token, progress, go=go, started=started, late=late):
            started.set()
            go.wait(10)
            if not late:
                progress(0.5)
            (tmp_path / "new.zip").write_bytes(b"x")
            return target
        monkeypatch.setattr(updater, "download", download)
        win.install_button.click()
        assert started.wait(5) and win.cancel_button.isVisible() and not win.install_button.isEnabled()
        win.cancel_button.click()
        assert win.sub.text() == "Stopping..." and not win.cancel_button.isEnabled()
        go.set()
        qtbot.waitUntil(lambda: not win.downloading, timeout=5000)
        assert win.sub.text().startswith("The download was stopped.") and win.install_button.isEnabled()
        assert win.head.text() == "Version 99.0.0 is available" and win.cancel_button.isHidden()
        assert os.listdir(tmp_path) == [] and not asked
    win.close()
    workers.wait()


def test_one_update_download_at_a_time_even_from_a_new_window(window, qtbot, monkeypatch, tmp_path):
    """H7: an update window closed while it downloaded left the download going, and a new window started a second
    one into the same file. The new window waits for the first to end, then offers its button."""
    import threading

    from rstools import updater
    from tpt_qt import update_window
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=1, digest="")
    go, calls = threading.Event(), []

    def download(r, target, token, progress):
        calls.append(target)
        go.wait(10)
        raise updater.UpdateError("Stopped by the test.")
    monkeypatch.setattr(updater, "download", download)
    monkeypatch.setattr(updater, "download_target", lambda r: str(tmp_path / "new.zip"))
    first = update_window.UpdateWindow(window, rel)
    first.install_button.click()
    qtbot.waitUntil(lambda: bool(calls), timeout=5000)
    first.close()
    second = update_window.UpdateWindow(window, rel)
    assert not second.install_button.isEnabled() and second.sub.text().startswith("The download you stopped is still")
    second.download()
    go.set()
    from tpt_qt import workers
    workers.wait()
    assert len(calls) == 1
    qtbot.waitUntil(second.install_button.isEnabled, timeout=5000)
    assert "still ending" not in second.sub.text()
    second.close()


def test_an_update_for_a_copy_on_a_network_share_is_saved_to_downloads(window, qtbot, monkeypatch, tmp_path):
    """Audit 4: a copy run from a team share is never updated in place (colleagues may be running it). The window
    says so, its button saves the zip to Downloads, and the message says who installs it and when; the window never
    closes the app for an update."""
    from rstools import updater
    from tpt_qt import update_window, winhost
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=1, digest="")
    shared = updater.InstallPlan(False, True, "Save to Downloads", "This copy runs from a network share, where "
                                 "colleagues may be using it, so it is not updated in place.")
    monkeypatch.setattr(updater, "install_plan", lambda: shared)
    monkeypatch.setattr(updater, "can_replace_in_place", lambda: False)
    monkeypatch.setattr(updater, "download_target", lambda r: str(tmp_path / "TrainPlanningTools-99.0.0.zip"))
    monkeypatch.setattr(updater, "download", lambda r, target, token, progress: target)
    said, opened = [], []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: said.append(a[2])))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: pytest.fail("never asks to close")))
    monkeypatch.setattr(winhost, "open_path", opened.append)
    win = update_window.UpdateWindow(window, rel)
    assert win.install_button.text() == "Save to Downloads" and "network share" in win.sub.text()
    win.install_button.click()
    qtbot.waitUntil(lambda: bool(said), timeout=5000)
    assert "whoever looks after the shared copy" in said[0] and "TrainPlanningTools-99.0.0.zip" in said[0]
    assert opened == [str(tmp_path)] and getattr(window, "pending_update", None) is None
    win.close()


def test_saved_settings_on_the_track_map_offers_no_other_tools_save():
    """H8: on the track map the menu offered 'Save Stock Tools settings as...' as if Stock Tools were shown."""
    saved = {"0:a": {"tab": 0, "name": "a", "state": {}}}
    items = menus.saved_menu(saved, None, ready=[0])
    assert items[0].label == "This tool has no saved settings" and not items[0].enabled
    assert not any(i.action == "saved_save" for i in items)
    assert [i.label for i in items if i.children][0] == "Stock Tools"


def test_clear_remembered_inputs_reaches_the_track_map_and_tools_not_opened(window, qtbot, monkeypatch, tmp_path):
    """H9: the track map kept its XML, place, VPT and the network's more plans, and a tool not opened yet kept the
    inputs in its own settings file."""
    from tpt_qt.trackmap.window import MapPage
    monkeypatch.setattr(MapPage, "_xml_changed", lambda self, *a: None)
    page = window.page("trackmap")
    page.xml.setText(str(tmp_path / "plan.xml"))
    page.place.setCurrentText("Brighton")
    window.opts.network_plans = [str(tmp_path / "more.xml")]
    assert "stats" not in window.made
    assert window.clear_remembered(ask=False)
    assert page.xml.text() == "" and page.place.currentText() == "" and window.opts.network_plans == []
    assert "stats" in window.made and "timing" in window.made


def test_an_ampersand_in_a_menu_label_is_shown_and_keypad_enter_runs(window):
    """H15: a saved setting or output named 'A & B' lost its '&' (Qt reads it as a key). H16: Ctrl+Enter on the
    number pad did not run the task."""
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QMenu
    menu = QMenu(window)
    window._fill(menu, [menus.Item("Rounds 1 & 2", "saved_load", "x")])
    assert menu.actions()[0].text() == "Rounds 1 && 2"
    assert any(sc.key() == QKeySequence("Ctrl+Enter") for sc in window.shortcuts)


def test_f1_finds_its_section_with_a_search_left_in_the_guide(window, qtbot):
    """H17: F1 with an earlier search still in the guide's box selected nothing."""
    win = dialogs.guide_window(window, "CWNs")
    win.search.setText("berthing chart")
    dialogs.guide_window(window, "Timing Tools")
    current = win.list.currentItem()
    assert win.search.text() == "" and current is not None and current.data(0, Qt.ItemDataRole.UserRole)[0] == \
        "Timing Tools"
    win.close()


def test_open_when_finished_and_the_theme_show_the_same_everywhere(window, qtbot):
    """H10: each tool's 'Open when finished' and Settings' tick were separate copies, and Settings' theme and text
    size choices stayed as they were after the Settings menu changed them."""
    from tpt_qt.settings_window import open_settings
    stock, stats = window.page("stock"), window.page("stats")
    win = open_settings(window, "General")
    general = win.pages["General"]
    item = stock.action_bar.open_button.when_done              # (4.37: an item in the Open button's menu)
    item.trigger()
    now = item.isChecked()
    assert window.opts.open_when_done == now
    assert stats.action_bar.open_button.when_done.isChecked() == now
    assert general.ticks["open_when_done"].isChecked() == now
    window.do("theme", "dark")
    assert next(b for b in general.theme_group.buttons() if b.isChecked()).property("key") == "dark"
    window.do("text_size", "large")
    assert next(b for b in general.size_group.buttons() if b.isChecked()).property("key") == "large"
    win.close()


def test_a_settings_folder_that_cannot_be_written_is_said_not_called_saved(window, qtbot, monkeypatch):
    """H13: with a read-only settings folder, the token said 'Token saved.' and the account 'is forgotten'."""
    from rstools import fsutil
    from tpt_qt.settings_window import open_settings
    monkeypatch.setattr(fsutil, "write_json", lambda path, data: False)
    window.save_settings = True
    win = open_settings(window, "Updates")
    page = win.pages["Updates"]
    page.token.setText("abc")
    page.save()
    assert "could not be saved" in page.status.text()
    win.show_page("Accounts and keys")
    live = win.pages["Accounts and keys"]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.Yes))
    live.forget()
    assert "could not be forgotten" in live.status.text()
    window.save_settings = False
    win.close()


def test_a_file_boxs_browse_button_keeps_names_capitals():
    from tpt_qt.widgets import first_lower
    assert first_lower("Attune XML") == "Attune XML"
    assert first_lower("Original CWN") == "original CWN"
    assert first_lower("TRENT VL29 prints") == "TRENT VL29 prints"


def test_the_new_timetable_rules_reminder_offers_settings_rules(window, monkeypatch, qtbot):
    from rstools import rules
    texts = iter(["This is the first time a DEC27 timetable has been used.", None])
    monkeypatch.setattr(rules, "new_timetable_reminder", lambda start: next(texts))
    opened = []
    monkeypatch.setattr(window, "open_settings", lambda page="General": opened.append(page))
    said = window.rules_reminder("2027-12-12")                         # (4.37: a banner, not a box to answer)
    assert said is not None and "DEC27" in window.banner.text.text() and window.banner.isVisibleTo(window)
    assert window.banner.action.text() == "Open Settings..." and not window.findChildren(QMessageBox)
    window.banner.action.click()
    assert opened == ["Section 4 rules"] and not window.banner.isVisibleTo(window)
    assert window.rules_reminder("2027-12-20") is None                 # once for each timetable


def test_the_hsp_key_is_saved_hidden_and_forgotten_with_the_account(window, qtbot, monkeypatch):
    from rstools.livefeed import account
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Accounts and keys")
    qtbot.waitExposed(win)
    page = win.pages["Accounts and keys"]
    assert page.hsp_key.echoMode() == page.hsp_key.EchoMode.Password and account.hsp_key() == ""
    page.hsp_key.setText("  made-up-key ")
    assert page.save() and account.hsp_key() == "made-up-key"
    assert page.hsp_key.text() == "" and page.hsp_key.placeholderText() == "Saved (type to change it)"
    assert page.save() and account.hsp_key() == "made-up-key"          # an empty box keeps the saved key
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.Yes))
    page.forget()
    assert account.hsp_key() == "" and "HSP key are forgotten" in page.status.text()
    win.close()


def test_a_newer_service_codes_list_is_chosen_in_data_updates(window, qtbot, tmp_path):
    """4.37: the reference files are chosen in Help > Data updates only (Settings > Accounts and keys has none), and a
    choice applies at once."""
    import test_servicecodes as ts
    from rstools import dataupdates
    from rstools.livefeed import account, servicecodes
    from tpt_qt import data_window
    win = data_window.open_data_updates(window)
    box = win.own[dataupdates.SERVICE_CODES]
    assert box.text() == "" and box.edit.placeholderText() == dataupdates.OWN_HINT[dataupdates.SERVICE_CODES]
    newer = ts.tsc_file(tmp_path / "TSC20261211.xml.gz", [ts.item("24747000", 29, "LONDON - BRIGHTON (NEW)", "SN")])
    box.set_text(newer)                                                   # (as Browse... sets it: applied at once)
    assert win.sub.text().endswith("your own file has 1 code.") and account.service_codes_file() == newer
    assert win.table.item(2, 1).text() == "Your own file, from 11/12/2026"
    assert servicecodes.service_text("24747000") == "Service 24747000: LONDON - BRIGHTON (NEW)"
    box.set_text(str(tmp_path / "gone.xml.gz"))
    assert "could not be found" in win.sub.text() and account.service_codes_file() == newer       # (kept as it was)
    box.set_text("")                                                      # (the clear icon: the kept list again)
    assert account.service_codes_file() == "" and "kept or built-in list" in win.sub.text()
    assert servicecodes.service_text("24747000") == "Service 24747000: LONDON - BRIGHTON (SOUTHERN)"
    smart = win.own[dataupdates.SMART]
    smart.set_text(newer)                                                 # (another list's file: refused, and said)
    assert account.files() == ("", "") and smart.text() == "" and "not Network Rail's SMART file" in win.sub.text()
    import json
    own = tmp_path / "SMARTExtract.json"
    own.write_text(json.dumps({"BERTHDATA": [{"TD": "QQ", "FROMBERTH": "0101", "TOBERTH": "0102", "STANOX": "99901"}]}))
    smart.set_text(str(own))
    assert account.files()[0] == str(own) and win.table.item(1, 1).text() == "Your own file"
    smart.set_text("")
    assert account.files() == ("", "")
    from tpt_qt.settings_window import open_settings
    settings = open_settings(window, "Accounts and keys")
    page = settings.pages["Accounts and keys"]
    assert not hasattr(page, "service_codes") and not hasattr(page, "smart")
    settings.close()
    win.close()


def test_data_updates_are_marked_found_and_put_in_place_with_what_changed(window, qtbot, monkeypatch, tmp_path):
    """Help > Data updates: a newer train service codes file in Downloads is mentioned in the banner at start-up,
    marked on the Help menu, put in place by Update, and what changed is shown; nothing is fetched (no account)."""
    from rstools import dataupdates
    from rstools.fsutil import downloads_dir
    from tpt_qt import data_window
    from test_servicecodes import item, tsc_file
    tsc_file(os.path.join(downloads_dir(), "TSC20261211.xml.gz"), [item("99999999", 2026, "A NEW SERVICE", "GN")])
    window.opts.check_data_updates = True
    data_window.startup_check(window)
    qtbot.waitUntil(lambda: window.banner.isVisibleTo(window), timeout=10000)
    assert window.banner.text.text() == "Newer train service codes are available."
    labels = [a.text() for a in window.menu_help.actions()]
    assert "Data updates (newer data available)..." in labels
    window.banner.action.click()
    win = window.data_win
    assert isinstance(win, data_window.DataWindow) and win.update_button.isEnabled()
    assert win.table.item(2, 2).text() == "From 11/12/2026"
    win.update_button.click()
    qtbot.waitUntil(lambda: "99999999 (A NEW SERVICE)" in win.changes.toPlainText(), timeout=10000)
    assert win.head.text() == "Updated train service codes" and not win.update_button.isEnabled()
    assert "Data updates..." in [a.text() for a in window.menu_help.actions()]
    assert dataupdates.service_codes_date() == "20261211"
    win.close()


# ------------------------------------------------------------------------------------------------- audit 4
def test_audit4_the_taskbar_stop_stops_every_run_and_stays_while_one_goes(window, monkeypatch):
    """Audit 4: the preview's Stop stopped only the tool shown (which may not be running), and the first of two runs
    to finish hid it while the other still went."""
    from rstools import winshell

    class Running:
        def __init__(self):
            self.running, self.stopped = True, 0

        def stop_run(self):
            self.stopped += 1
    shown: list = []
    monkeypatch.setattr(winshell, "thumb_stop", lambda on: shown.append(on))
    a, b = Running(), Running()
    window.made["live"], window.made["timing"] = a, b
    try:
        window.show_tool("stock")                              # (neither run is the tool shown)
        window.host._event("stop")
        assert a.stopped == 1 and b.stopped == 1
        a.running = False
        window.host.running(False)                             # the first finishes: the other still goes
        b.running = False
        window.host.running(False)
        assert shown == [True, False]
    finally:
        window.made.pop("live", None)
        window.made.pop("timing", None)


def test_audit4_load_alone_never_says_the_settings_were_not_run(window, monkeypatch, tmp_path):
    page = _Page()
    window.made["stock"] = page
    said: list = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    window.opts.saved = {"0:Gone": {"tab": 0, "name": "Gone",
                                    "state": {"mode": "compare", "original": str(tmp_path / "gone.xlsx")}}}
    window.do("saved_load", "0:Gone")
    assert said and "could not be found" in said[0] and "not run" not in said[0]
    window.do("saved_run", "0:Gone")
    assert "loaded but not run" in said[1] and page.runs == 0


def test_audit4_the_error_log_opens_once(window, qtbot):
    from rstools import errorlog
    errorlog.write("Traceback\nValueError: boom")
    first = dialogs.error_log(window)
    assert first is not None
    qtbot.waitExposed(first)
    assert dialogs.error_log(window) is first                  # brought to the front, not a second window
    first.close()


def test_audit4_data_updates_opened_during_the_start_up_check_wake_up_when_it_ends(window, qtbot, monkeypatch):
    """Audit 4: a Data updates window opened while the start-up check ran kept Check now and Update greyed."""
    import threading
    from rstools import dataupdates
    from rstools.livefeed import account
    from tpt_qt import data_window
    go = threading.Event()

    def check(email, password, stop=lambda: False):
        go.wait(10)
        return [], []
    monkeypatch.setattr(dataupdates, "waiting", lambda: [])
    monkeypatch.setattr(dataupdates, "due", lambda: True)
    monkeypatch.setattr(dataupdates, "check", check)
    monkeypatch.setattr(account, "load", lambda: ("planner@example.com", "not-a-password"))
    window.opts.check_data_updates = True
    try:
        data_window.startup_check(window)
        qtbot.waitUntil(data_window._BUSY.is_set, timeout=5000)
        win = data_window.open_data_updates(window)
        assert not win.check_button.isEnabled()
    finally:
        go.set()
    qtbot.waitUntil(lambda: win.check_button.isEnabled(), timeout=10000)
    win.close()


def _gone(win) -> bool:
    """The window has been freed (its deferred delete handled)."""
    from PySide6.QtCore import QEvent
    from tpt_qt.widgets import alive
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return not alive(win)


def test_audit4_a_closed_update_window_is_freed_after_its_download_and_opens_again(window, qtbot, monkeypatch,
                                                                                     tmp_path):
    """Audit 4: a closed update window stayed alive, hidden, until the app ended (another each time). Now it is freed
    when closed, or once a download it started has ended. That download is cancelled (audit 5.0.35, Low: it went on
    unseen, and "Install version 99.0.0 now?" then came up over whatever the planner was doing): what it brought is
    removed, nothing is asked or opened, and the main window's status line says so."""
    import threading

    from rstools import updater
    from tpt_qt import update_window, winhost
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=1, digest="")
    go, said = threading.Event(), []

    def download(r, target, token, progress):
        go.wait(10)
        with open(target, "wb") as fh:                               # (the last of it, as the window closed)
            fh.write(b"zip")
        return target
    monkeypatch.setattr(updater, "download", download)
    monkeypatch.setattr(updater, "download_target", lambda r: str(tmp_path / "new.zip"))
    monkeypatch.setattr(updater, "can_replace_in_place", lambda: False)
    for name in ("information", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: said.append(a[2])))
    monkeypatch.setattr(winhost, "open_path", said.append)
    first = update_window.check_now(window, rel)
    first.close()
    assert _gone(first)
    win = update_window.check_now(window, rel)                       # (opens again: a new window)
    assert win is not first and win.isVisible()
    try:
        win.install_button.click()
        win.close()                                                  # closed while it downloads: kept for it
        assert not _gone(win)
    finally:
        go.set()
    qtbot.waitUntil(lambda: _gone(win), timeout=10000)
    assert not said and not (tmp_path / "new.zip").exists()
    assert window.statusBar().currentMessage() == update_window.STOPPED


def test_audit4_a_closed_data_updates_window_is_freed_after_its_check(window, qtbot, monkeypatch):
    """Audit 4: a closed Data updates window stayed alive, hidden, until the app ended. Now it is freed when closed,
    or once its own check has ended (the Help menu is still marked from the result)."""
    import threading
    from rstools import dataupdates
    from rstools.livefeed import account
    from tpt_qt import data_window
    go, marked = threading.Event(), []

    def check(email, password, stop=lambda: False, progress=lambda text: None):
        go.wait(10)
        return [], []
    monkeypatch.setattr(dataupdates, "waiting", lambda: [])
    monkeypatch.setattr(dataupdates, "check", check)
    monkeypatch.setattr(account, "load", lambda: ("planner@example.com", "not-a-password"))
    monkeypatch.setattr(window, "mark_new_data", lambda waiting: marked.append(waiting))
    first = data_window.open_data_updates(window)
    first.close()
    assert _gone(first)
    win = data_window.open_data_updates(window)
    assert win is not first and win.isVisible()
    try:
        win.check_button.click()
        win.close()                                                  # closed while it checks: kept for the result
        assert not _gone(win)
    finally:
        go.set()
    qtbot.waitUntil(lambda: _gone(win), timeout=10000)
    assert marked == [False]


def test_audit4_reading_task_errors_are_plain_and_unexpected_ones_logged(monkeypatch, tmp_path):
    """Audit 4: run_job handed on Python's own words ("[Errno 2] ...", or 'fleet' for a KeyError) and logged
    nothing; the domain errors keep their own words."""
    from rstools import errorlog
    from rstools.statspack.engine import StatsPackError
    logged: list = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or str(tmp_path / "error.log"))
    assert workers.problem(StatsPackError("No unit diagrams in the XML.")) == "No unit diagrams in the XML."
    missing = FileNotFoundError(2, "No such file or directory", str(tmp_path / "plan.xml"))
    words = workers.problem(missing, "The XML could not be read")
    assert words.startswith("The XML could not be read: No such file or directory.") and "Errno" not in words
    assert not logged
    own = "This settings list is not a readable CSV file: locations.csv"      # (the app's own OSError words)
    assert workers.problem(OSError(own), "The XML could not be read") == own and not logged
    words = workers.problem(KeyError("fleet"), "The XML could not be read")
    assert words.startswith("Unexpected error") and logged                 # in the error log
    q = workers.SignalQueue()
    workers.run_job(q, "made", lambda log: {}["fleet"]).join(5)
    key, value, message = q.get_nowait()
    assert key == "made" and value is None and message.startswith("Unexpected error") and len(logged) == 2


def test_audit4_knowledgebase_placeholders_use_the_right_possessive(window, qtbot):
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Accounts and keys")
    qtbot.waitExposed(win)
    page = win.pages["Accounts and keys"]
    url, key = page.kb_boxes["status"]
    assert "Knowledgebase National Service Indicator's specification page" in url.placeholderText()
    assert "Knowledgebase National Service Indicator's API access page" in key.placeholderText() or \
        key.placeholderText() == "Saved (type to change it)"
    url, _key = page.kb_boxes["incidents"]
    assert "Knowledgebase Incidents' specification page" in url.placeholderText()
    win.close()


def test_audit4_the_app_opens_on_the_tool_last_used(window):
    """Audit 4 kept only the track map; since 4.37 (the owner's choice 16) the app opens on whichever tool was shown
    last (opts.last_tool)."""
    window.show_tool("timing")
    window.close()
    assert window.opts.last_tool == "timing"


def test_audit4_enter_in_add_a_location_adds_it_and_keeps_the_dialog_open(window, qtbot):
    """Audit 4: Enter added the location and also pressed OK, so the dialog closed after the first one."""
    from PySide6.QtTest import QTest
    from tpt_qt.stock.locations import LocationsDialog
    dlg = LocationsDialog(window, "TLGN", [], None)
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.waitExposed(dlg)
    QTest.keyClicks(dlg.typed, "BRGHTN")
    QTest.keyClick(dlg.typed, Qt.Key.Key_Return)
    QTest.keyClicks(dlg.typed, "LEWES")
    QTest.keyClick(dlg.typed, Qt.Key.Key_Enter)
    assert dlg.isVisible() and dlg.result_ is None
    assert [r.text for r in dlg.rows] == ["BRGHTN (added)", "LEWES (added)"]
    assert dlg.typed.text() == ""
    dlg._ok()
    assert dlg.result_ is not None and not dlg.isVisible()

# ------------------------------------------------------------------------------------------------- UI overhaul
def test_overhaul_the_taskbar_stop_is_acted_on_after_windows_message_handling(window, qtbot, monkeypatch):
    """The preview's Stop was acted on inside Windows' message handling (nativeEvent), calling back into Qt there;
    it is now handed to the window once that has returned."""
    import ctypes

    from rstools import winshell
    from tpt_qt import winhost
    stopped: list = []
    host = winhost.Host(lambda: 0, lambda: stopped.append(1))
    host.attached = True
    monkeypatch.setattr(winshell, "handle_message", lambda message, wparam, lparam, event: event("stop") or 0)
    msg = winhost._MSG(0, 0x0111, 0, 0)
    host.native(b"windows_generic_MSG", ctypes.addressof(msg))
    assert stopped == []                                         # (not inside the message's handling)
    qtbot.waitUntil(lambda: stopped == [1], timeout=5000)


def _data_window_with(window, monkeypatch, check):
    from rstools import dataupdates
    from rstools.livefeed import account
    from tpt_qt import data_window
    monkeypatch.setattr(dataupdates, "waiting", lambda: [])
    monkeypatch.setattr(dataupdates, "check", check)
    monkeypatch.setattr(account, "load", lambda: ("planner@example.com", "not-a-password"))
    return data_window.open_data_updates(window)


def test_overhaul_a_data_updates_check_can_be_stopped(window, qtbot, monkeypatch):
    """Data updates had no Stop (two downloads of up to 2 minutes each): Stop ends the check, nothing is changed."""
    import threading
    import time
    began = threading.Event()

    def check(email, password, stop=lambda: False, progress=lambda text: None):
        began.set()
        end = time.monotonic() + 10
        while not stop() and time.monotonic() < end:
            time.sleep(0.02)                                    # (the fake helper's own work, off the window's thread)
        return [], []
    win = _data_window_with(window, monkeypatch, check)
    win.check_button.click()
    qtbot.waitUntil(began.is_set, timeout=5000)
    assert win.job.isVisible() and win.job.stop.isVisible() and not win.check_button.isEnabled()
    win.job.stop.click()
    qtbot.waitUntil(lambda: win.head.text() == "Check stopped", timeout=5000)
    assert win.sub.text().startswith("Nothing was changed") and not win.job.isVisible()
    assert win.check_button.isEnabled()
    win.close()


def test_overhaul_a_data_updates_failure_is_said_in_its_own_words(window, qtbot, monkeypatch):
    from rstools import errorlog
    from rstools.livefeed import download
    logged: list = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")

    def check(email, password, stop=lambda: False, progress=lambda text: None):
        raise download.GiveUp(download.UNREACHABLE)
    win = _data_window_with(window, monkeypatch, check)
    # (none of the domain errors' 360 modules is loaded for it, and a list that cannot be loaded loses no message: the
    # helper thread then ended without a word, and the window was left at Checking... This test failed so once)
    from rstools import errors
    monkeypatch.setattr(errors, "user_errors", lambda: pytest.fail("not needed for this one"))
    win.check_button.click()
    qtbot.waitUntil(lambda: win.sub.text() == download.UNREACHABLE, timeout=5000)
    assert logged == []

    def broken():
        raise ImportError("a module of the list")
    monkeypatch.setattr(errors, "user_errors", broken)
    monkeypatch.setattr(errorlog, "note_once", lambda where, exc: logged.append(where))
    monkeypatch.setattr("rstools.dataupdates.check", lambda *a, **k: 1 / 0)
    win.check_button.click()
    qtbot.waitUntil(lambda: win.check_button.isEnabled(), timeout=5000)
    assert "division by zero" in win.sub.text() and logged[0] == "The list of the app's own errors"
    win.close()


def test_a_message_for_a_window_that_has_gone_is_dropped(qtbot):
    """A helper thread's message that arrives after its window was deleted is not handed to it (asking a deleted
    window anything can corrupt memory, as a track map window's late 'outdated maps' message did); one for a
    window still there, or a plain function, is."""
    qt_app.make_app()

    class Page(QWidget):
        def __init__(self):
            super().__init__()
            self.got = []

        def took(self, value):
            self.got.append(value)
    gone, kept, plain = Page(), Page(), []
    q = workers.SignalQueue()
    dispatcher = workers.Dispatcher(q, {"gone": gone.took, "kept": kept.took, "plain": plain.append})
    from shiboken6 import delete
    delete(gone)
    for key in ("gone", "kept", "plain"):
        q.put((key, 1))
    qtbot.waitUntil(lambda: kept.got == [1] and plain == [1], timeout=3000)
    assert dispatcher.q is q and q.empty() and gone.got == []
    kept.deleteLater()


def test_the_crew_rules_page_reads_a_compendium(window, qtbot, monkeypatch, tmp_path):
    import test_crew_prints as made
    from rstools.crew import compendium
    from tpt_qt.settings_window import open_settings
    where = str(tmp_path / "crew_rules")
    monkeypatch.setattr(compendium, "folder", lambda w=None: w or where)
    opened = []
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: opened.append(p) or "")
    win = open_settings(window, "Crew rules")
    qtbot.waitExposed(win)
    page = win.pages["Crew rules"]
    assert page.table.rowCount() == len(compendium.LISTS) and page.table.item(0, 1).text() == "Not read"
    assert not page.open_button.isEnabled()
    page.read_files([made.compendium_docx(tmp_path / "book.docx", made.BOOK)])
    qtbot.waitUntil(lambda: not page.job.running, timeout=10000)
    assert page.status.text().startswith("Read 10 lists: Full berth locations (2)")
    assert page.table.item(0, 1).text() == "2" and page.table.item(0, 2).text() == "book.docx"
    page.table.selectRow(0)
    page.open_list()
    assert opened == [str(tmp_path / "crew_rules" / "full_berth.csv")]
    page.work_out([made.docx(tmp_path / "tlgn.docx", made.TLGN)], [made.allowance_xml(tmp_path / "plan.xml")])
    qtbot.waitUntil(lambda: "relief points" in page.status.text(), timeout=20000)
    assert page.status.text().startswith("3 relief points from 1 turn;") and page.points_button.isEnabled()
    row = list(compendium.LISTS).index("relief_points")
    assert page.table.item(row, 1).text() == "3"
    monkeypatch.setattr("rstools.crew.reliefs.found_share", lambda versions, calls: (1, 100))
    page.work_out([str(tmp_path / "tlgn.docx")], [str(tmp_path / "plan.xml")])       # another operator's XML
    qtbot.waitUntil(lambda: "was not linked" in page.status.text(), timeout=20000)
    assert ("tlgn.docx was not linked: the XML has only 1 of its 100 train times, so choose the XML of its own trains. "
            "The relief points list has") in page.status.text()
    win.close()


def test_the_locations_on_a_chart_can_be_searched(window, qtbot):
    """Locations on this chart... lists every location of the XML with no way to find one but scrolling."""
    from PySide6.QtTest import QTest
    from rstools.berthing import auto
    from tpt_qt.stock.locations import NO_MATCH, LocationsDialog
    rows: list = []
    dlg = LocationsDialog(window, "TLGN", rows, None)
    qtbot.addWidget(dlg)
    dlg.show()
    assert not dlg.search.isEnabled()                              # (nothing to search yet)
    for name in ("Brighton", "Lewes", "Hove sidings"):
        assert auto.add_typed(dlg.rows, name)
    dlg._draw()

    def shown():
        return [dlg.list.item(n).text().strip() for n in range(dlg.list.count()) if not dlg.list.item(n).isHidden()]
    everything = shown()
    assert dlg.search.isEnabled() and len(everything) == 4         # (one heading and three locations)
    QTest.keyClicks(dlg.search, "SID hov")
    assert shown() == [everything[0], "Hove sidings (added)"]
    QTest.keyClick(dlg.search, Qt.Key.Key_Return)
    assert dlg.isVisible() and dlg.result_ is None                 # (Enter does not press OK)
    item = next(dlg.list.item(n) for n in range(dlg.list.count()) if "Hove" in dlg.list.item(n).text())
    item.setCheckState(Qt.CheckState.Unchecked)
    dlg.search.setText("nowhere")
    assert shown() == [] and dlg.status.text() == NO_MATCH
    dlg.search.clear()
    assert shown() == everything and dlg.status.text() == ""
    assert [r.ticked for r in dlg.rows] == [True, True, False]
    dlg.search.setText("lewes")
    QTest.keyClicks(dlg.typed, "Seaford")
    QTest.keyClick(dlg.typed, Qt.Key.Key_Return)
    assert dlg.search.text() == "" and "Seaford (added)" in shown()     # (the one added is always seen)


def test_the_locations_dialogs_boxes_can_outlive_its_attributes(window, qtbot):
    """The filter on its two boxes read self.typed for every event, those of the dialog being made and destroyed
    too: the error (no attribute 'typed') then failed whichever test ran next, 54 of them in one run."""
    from PySide6.QtCore import QEvent
    from tpt_qt.stock.locations import LocationsDialog
    dlg = LocationsDialog(window, "TLGN", [], None)
    dlg.show()
    qtbot.waitExposed(dlg)
    boxes = [dlg.typed, dlg.search]
    dlg.__dict__.clear()                                       # (as Python leaves it while Qt still sends events)
    with qtbot.captureExceptions() as raised:
        for box in boxes:
            box.hide()
        dlg.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert raised == []


def test_settings_says_in_amber_that_saved_berthing_locations_cannot_be_read(qtbot, window):
    from rstools.berthing import sets
    from tpt_qt.settings_window import open_settings
    os.makedirs(os.path.dirname(sets.path("SNGX")), exist_ok=True)
    with open(sets.path("SNGX"), "w", encoding="utf-8") as fh:
        fh.write("{ not json")
    win = open_settings(window, "Berthing locations")
    qtbot.waitExposed(win)
    page = win.pages["Berthing locations"]
    assert page.info.text().startswith("Your saved SNGX locations could not be read")
    assert page.info.property("role") == "warn" and page.table.rowCount() == len(sets.rows("SNGX", builtin=True))
    page.dirty = True
    assert page.save()                                              # (saved again: read as any other set)
    assert page.info.property("role") == "note" and page.info.text().startswith("Your SNGX locations")
    win.close()


def test_general_adds_a_desktop_shortcut_and_says_so(window, qtbot, monkeypatch, tmp_path):
    from rstools import shortcut, updater
    from tpt_qt import settings_window
    win = settings_window.open_settings(window, "General")
    page = win.pages["General"]
    button = page.shortcut_button
    assert button.text() == "Add a desktop shortcut" and not button.isEnabled()        # (run from its source code)
    assert button.toolTip() == shortcut.NO_APP and page.shortcut_note.isHidden()
    win.close()
    monkeypatch.setattr(updater, "running_exe", lambda: str(tmp_path / "TrainPlanningTools.exe"))
    page = settings_window.GeneralPage(window)
    qtbot.addWidget(page)
    said = [(True, shortcut.DONE), (False, shortcut.FAILED)]
    monkeypatch.setattr(shortcut, "add", lambda: said.pop(0))
    for role, words in (("note", "The shortcut is on your desktop."), ("warn", shortcut.FAILED)):
        page.shortcut_button.click()
        qtbot.waitUntil(lambda words=words: page.shortcut_note.text() == words)
        assert page.shortcut_note.property("role") == role and page.shortcut_button.isEnabled()


def _copied(text):
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.clipboard().setText(text)


def _table_key(page, keys):
    """The table's own key pressed. (Not through qtbot.keyClick: the window may not be the active one, and Ctrl stays
    down for the tests after it.) It works while the table has the focus, not a cell being edited."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QShortcut
    key, = [sc for sc in page.table.findChildren(QShortcut) if sc.key().toString() == keys]
    assert key.context() == Qt.ShortcutContext.WidgetShortcut
    key.activated.emit()


@pytest.mark.parametrize("name", ["Fleet data", "Depots", "Stabling locations", "Corridors", "Track map names",
                                  "Berthing locations"])
def test_rows_copied_in_excel_are_pasted_into_every_settings_list(window, qtbot, name):
    """Ctrl+V: new rows below the one selected, selected and in view; Ctrl+Z takes them out; one more change and
    the paste can no longer be undone."""
    from tpt_qt import settings_window
    win = settings_window.open_settings(window, name)
    page = win.pages[name]
    before, names = page.rows(blank=True), page.headings()
    _copied(f"{names[1]}\t{names[0]}\r\nBeta\tZZONE\r\nBeta\tZZTWO\r\n")
    page.table.setFocus()
    page.search.setText(before[1][names[0]])                                       # (a search never hides them)
    page.table.selectRow(next(r for r in range(page.table.model().rowCount()) if not page.table.isRowHidden(r)))
    where = page.place()[0]
    _table_key(page, "Ctrl+V")
    after = page.rows(blank=True)
    assert after[:where + 1] + after[where + 3:] == before and page.search.text() == ""
    assert [(r[names[0]], r[names[1]]) for r in after[where + 1:where + 3]] == [("ZZONE", "Beta"), ("ZZTWO", "Beta")]
    assert page.status.text() == "2 rows pasted. Save to keep them." and page.dirty
    assert len(page.table.selectionModel().selectedRows()) == 2 and page.place()[0] == where + 1
    assert not page.paste.undo_button.isHidden()
    lines = [a.text() for a in page.paste.build_menu().actions()]
    assert "Paste rows" in lines and lines[-1] == "Undo paste"
    _table_key(page, "Ctrl+Z")
    assert page.rows(blank=True) == before and not page.dirty and page.paste.undo_button.isHidden()
    page.paste.paste()
    page.add_row()                                                                 # (something else changed)
    assert page.paste.undo_button.isHidden() and "Undo paste" not in [
        a.text() for a in page.paste.build_menu().actions()]
    now = page.rows(blank=True)
    page.paste.undo()
    assert page.rows(blank=True) == now
    page.dirty = False
    win.close()


def test_a_paste_that_does_not_fit_changes_nothing_and_a_cell_being_edited_takes_plain_text(window, qtbot,
                                                                                            monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLineEdit, QMessageBox
    from tpt_qt import settings_window
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text, *a: said.append(text))
    win = settings_window.open_settings(window, "Depots")
    page = win.pages["Depots"]
    before = page.rows(blank=True)
    _copied("A\tB\tC\tD\r\n")
    page.paste.paste()
    assert said == ["Nothing was pasted. The rows copied have 4 columns, and the list has 3 from TIPLOC, the column "
                    "selected. Copy only the columns the list has."]
    assert page.rows(blank=True) == before and not page.dirty and page.paste.undo_button.isHidden()
    page.table.edit(page.proxy.index(0, 1))
    box = page.table.findChild(QLineEdit)
    qtbot.waitUntil(box.isVisible)
    _copied("One\tTwo\r\n")
    qtbot.keyClick(box, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert page.model.rowCount() == len(before) and len(said) == 1                  # (no rows added)
    qtbot.keyClick(box, Qt.Key.Key_Escape)
    page.dirty = False
    win.close()


def test_pasted_rows_are_checked_and_kept_by_save(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from tpt_qt import settings_window
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text, *a: said.append(text))
    win = settings_window.open_settings(window, "Depots")
    page = win.pages["Depots"]
    twice = page.rows()[0]["TIPLOC"]
    _copied(f"ZZONE\tOne\tTL\r\n{twice}\tTwo\tTL\r\n")
    page.paste.paste()
    assert not page.save() and twice in said[0] and page.dirty
    page.paste.undo()
    _copied("ZZONE\tOne\tTL\r\n")
    page.paste.paste()
    assert page.save() and page.paste.undo_button.isHidden()
    assert page._read(page.path)[-1] == {"TIPLOC": "ZZONE", "Depot": "One", "Operator": "TL"}
    win.close()


def test_settings_fits_880_px_at_the_largest_text_with_every_button_in_view(window, qtbot):
    """General's backup buttons ran 14 px past the edge, and a list page's row buttons with Paste rows among them
    would have made the window wider: they go onto a second line."""
    from PySide6.QtWidgets import QPushButton
    from tpt_qt import settings_window
    window.set_text_size("xlarge")
    win = settings_window.open_settings(window, "General")
    for name in ("General", "Fleet data", "Berthing locations"):
        settings_window.open_settings(window, name)
        page = win.pages[name]
        for _ in range(3):
            win.resize(880, 530)
            qtbot.wait(100)            # (fixed wait: the pages take the larger text in steps, none with a signal)
        assert win.width() == 880, name
        assert [b.text() for b in page.findChildren(QPushButton)
                if b.isVisible() and b.mapTo(win, b.rect().topRight()).x() > win.width()] == [], name
    window.set_text_size("normal")
    win.close()


def test_a_changed_text_size_reaches_every_word_a_new_window_would_size(window):
    """The page titles, the task lists' group headings and the menu bar kept the size they were opened with until
    the app was started again (5.0.86)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QLabel

    from tpt_qt import theme
    from tpt_qt.widgets import TaskBox
    for key in ("stock", "trackmap"):
        window.show_tool(key)
    page = window.page("stock")

    def sizes():
        titles = {round(lab.font().pointSizeF(), 1) for lab in window.findChildren(QLabel)
                  if lab.property("role") == "title"}
        heads = {round(f.pointSizeF(), 1) for box in window.findChildren(TaskBox) for f in
                 (box.itemData(row, Qt.ItemDataRole.FontRole) for row in range(box.count())) if f is not None}
        return titles, heads, page.labels.width if hasattr(page, "labels") else 0
    window.resize(1280, 860)                          # (short of height, the map's title stays small)
    normal, bar = sizes(), window.menuBar().height()
    window.set_text_size("xlarge")
    try:
        app = QApplication.font()
        titles, heads, _wide = sizes()
        assert len(titles) == 1 and abs(titles.pop() - theme.title_font(app).pointSizeF()) < 0.1
        assert heads == {round(app.pointSizeF(), 1)}
        assert abs(window.menuBar().height() - bar) <= 2                    # (larger words, no less room for the page)
        assert "QMenuBar::item" in QApplication.instance().styleSheet()     # (else its words are drawn at 9 pt)
    finally:
        window.set_text_size("normal")
    assert sizes() == normal


def test_a_run_shown_in_its_result_bar_is_not_said_again_at_the_windows_foot(window, monkeypatch):
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    window.show()
    window.show_tool("timing")
    page = window.page("timing")
    page.tell("Timetable check finished", "4 differences found.")
    assert not window.statusBar().currentMessage()
    window.show_tool("stock")                            # (ended while another page is shown: said there)
    page.tell("Timetable check finished", "4 differences found.")
    assert window.statusBar().currentMessage() == "Timetable check finished: 4 differences found."


def test_an_update_is_forgotten_when_the_window_is_kept_open(window, monkeypatch, tmp_path):
    """(5.0.95) Saying No to leaving changes in the Timetable editor kept the window open, but the update went in the
    next time it was closed, unasked."""
    from rstools import install, updater
    from tpt_qt import update_window
    rel = updater.Release(version="99.0.0", tag="v99.0.0", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=1, digest="")
    path = str(tmp_path / "new.zip")
    monkeypatch.setattr(updater, "can_replace_in_place", lambda: True)
    monkeypatch.setattr(updater, "download_target", lambda r: path)
    monkeypatch.setattr(install, "others_running", lambda folder: 0)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    win = update_window.UpdateWindow(window, rel)
    with monkeypatch.context() as patch:
        patch.setattr(window, "close", lambda: False)
        win.downloaded(path)
        assert window.pending_update is None
        patch.setattr(window, "close", lambda: True)
        update_window.UpdateWindow(window, rel).downloaded(path)
        assert window.pending_update == path
    window.pending_update = None
