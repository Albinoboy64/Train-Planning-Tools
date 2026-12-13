"""The UI overhaul's shared pieces (tpt_qt.widgets, theme, Settings): the form label rules, fitted tables, Settings
links and F1, the result bar's states and next steps, the Output card and day picker, file boxes, recent files by
type, the smaller look rules and the Settings, Data updates and Update windows. Synthetic data only; menus are never
shown. Skipped where PySide6 is not installed."""
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QStandardItem, QStandardItemModel  # noqa: E402
from PySide6.QtWidgets import (QGroupBox, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,  # noqa: E402
                               QTableView, QToolButton, QWidget)

from cwn_compare.options import Options  # noqa: E402
from rstools import recent_types  # noqa: E402
from tpt_qt import app as qt_app, settings_window, shell, theme, widgets  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch):
    qt_app.make_app()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


@pytest.fixture
def holder(qtbot):
    qt_app.make_app()
    w = QWidget()
    qtbot.addWidget(w)
    return w


# ------------------------------------------------------------------------------------------------ form labels
def test_one_colon_and_optional_in_the_label():
    assert widgets.form_label_text("Save to folder") == "Save to folder:"
    assert widgets.form_label_text("Save to folder:") == "Save to folder:"
    assert widgets.form_label_text("Output name", optional=True) == "Output name (optional):"
    assert widgets.form_label_text("&Task") == "&Task:"
    assert widgets.plain_label("&Task:") == "Task"


def test_a_form_shares_its_label_column_and_names_its_boxes(holder):
    column = widgets.LabelColumn()
    one, two = QGroupBox("One", holder), QGroupBox("Two", holder)
    a, b = widgets.Form(one, column), widgets.Form(two, column)
    short, long_ = QLineEdit(), QLineEdit()
    a.add_row("Day", short)
    lab = b.add_row("A much longer label here", long_, optional=True)
    assert lab.text() == "A much longer label here (optional):" and lab.buddy() is long_
    assert short.accessibleName() == "Day" and long_.accessibleName() == "A much longer label here"
    assert a.grid.columnMinimumWidth(0) == b.grid.columnMinimumWidth(0) == column.width > 0
    files = widgets.FileBox("x", lambda: [], lambda _w: "")
    a.add_row("Original CWN", files)
    assert files.edit.accessibleName() == "Original CWN" and files.browse.accessibleName() == "Browse for original CWN"
    narrow = QLineEdit()
    narrow.setMaximumWidth(80)
    a.add_row("Limit", narrow, key="limit")
    item = a.grid.itemAtPosition(a.grid.rowCount() - 1, 1)
    assert item.alignment() & Qt.AlignmentFlag.AlignLeft           # (a narrow box at the start of its column)
    a.set_row_visible("limit", False)
    assert narrow.isHidden() and a.label("limit").isHidden()


def test_a_label_wider_than_the_most_wraps(holder):
    column = widgets.LabelColumn(most=60)
    form = widgets.Form(QGroupBox(holder), column)
    lab = form.add_row("A label far wider than sixty pixels", QLineEdit())
    assert lab.wordWrap() and column.width == 60


# ------------------------------------------------------------------------------------------------ tables
def test_fit_table_puts_numbers_on_the_right_and_never_cuts_a_heading(holder):
    model = QStandardItemModel(0, 3)
    model.setHorizontalHeaderLabels(["Name", "A rather long heading", "Count"])
    for name, n in (("Brighton", "1,204"), ("Hove", "17")):
        model.appendRow([QStandardItem(name), QStandardItem("x"), QStandardItem(n)])
    view = QTableView(holder)
    view.setModel(model)
    widgets.fit_table(view)
    header = view.horizontalHeader()
    assert header.defaultAlignment() & Qt.AlignmentFlag.AlignLeft
    assert view.columnWidth(1) >= header.sectionSizeFromContents(1).width() + 12
    assert isinstance(view.itemDelegateForColumn(2), widgets._RightAligned)
    assert not isinstance(view.itemDelegateForColumn(0), widgets._RightAligned)
    assert model.headerData(2, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole) \
        & Qt.AlignmentFlag.AlignRight


# ------------------------------------------------------------------------------------------------ Settings
def test_a_settings_link_opens_settings_at_its_page(window):
    link = widgets.settings_link("Rule sets...", "Rules", parent=window.page("timing"))
    assert link.property("role") == "quiet" and link.toolTip() == "Open Settings > Rules."
    link.click()
    win = window.settings_win
    assert widgets.alive(win) and win.stack.currentWidget() is win.pages["Rules"]
    win.close()


def test_f1_in_settings_opens_the_guide_at_the_page(window, monkeypatch):
    from tpt_qt import dialogs
    opened = []
    monkeypatch.setattr(dialogs, "guide_window", lambda parent, chapter=None, section=None: opened.append(
        (chapter, section)))
    win = settings_window.open_settings(window, "Berthing notes")
    win.help_key.activated.emit()
    win.show_page("Track map names")
    win.open_guide()
    assert opened == [("Stock Tools", "Berthing charts"), ("Track map", "Track map names and drawing fixes")]
    from rstools import guide
    chapters = dict(guide.GUIDE)
    for page in settings_window.PAGES:                     # every page leads to a real chapter (and section)
        chapter, section = settings_window.guide_place(page)
        assert chapter in chapters
        assert section is None or section in [s for s, _p in chapters[chapter]]
    win.close()


def test_settings_pages_are_cards_in_a_scroll_area_with_save_at_the_foot(window):
    win = settings_window.open_settings(window, "General")
    assert win.nav.objectName() == "settingsNav"
    screen = win.screen().availableGeometry()
    assert win.width() <= screen.width() and win.height() <= screen.height()
    for page in ("General", "Updates", "Accounts and keys", "File limits", "Rules"):
        win.show_page(page)
        body = win.pages[page]
        assert body.findChildren(QScrollArea), page
        assert body.findChildren(QGroupBox), page
    live = win.pages["Accounts and keys"]
    saves = [b for b in live.findChildren(QPushButton) if b.text() == "Save"]
    assert len(saves) == 1 and saves[0].property("role") == "primary"
    assert not live.findChild(QScrollArea).isAncestorOf(saves[0])       # (always in view)
    for page in settings_window.PAGES:
        win.show_page(page)
        assert widgets.mnemonic_clashes(win.pages[page]) == [], page
    win.close()


def test_chart_for_is_a_pair_of_pills(window):
    win = settings_window.open_settings(window, "Berthing notes")
    page = win.pages["Berthing notes"]
    assert isinstance(page.op, widgets.Pills) and page.op.exclusive
    assert settings_window._chosen(page.op) == "SNGX"
    settings_window._choose(page.op, "TLGN")
    assert page.op.chosen() == ["TLGN"]
    win.close()


# ------------------------------------------------------------------------------------------------ result bar
def test_the_result_bar_says_failed_and_offers_next_steps(holder):
    bar = widgets.ResultBar(holder)
    done = []
    bar.fail("Compare two CWNs failed", "The file could not be read.", actions=[("Try again", lambda: done.append(1))])
    assert bar.state == "error" and bar.mark.accessibleName() == "Failed"
    assert [b.text() for b in bar.buttons] == ["Try again"] and not bar.actions_row.isHidden()
    bar.buttons[0].click()
    assert done == [1]
    bar.say("Compare two CWNs finished", warn=True)
    assert bar.state == "warn" and bar.buttons == [] and bar.actions_row.isHidden()
    bar.say("Compare two CWNs finished")
    assert bar.mark.accessibleName() == "Finished"
    assert widgets.finish_title(" Create a station working book ") == "Create a station working book finished"


def test_open_actions(tmp_path):
    out = tmp_path / "report.xlsx"
    opened = []

    class Win:
        def open_outputs(self, targets, force=False, remember=True):
            opened.append((list(targets), force, remember))

    acts = widgets.open_actions([str(out)], Win())
    assert [a for a, _d in acts] == ["Open", "Open folder"]
    acts[1][1]()
    assert opened == [([str(tmp_path)], True, False)]
    assert [a for a, _d in widgets.open_actions([str(tmp_path)], Win())] == ["Open folder"]
    assert widgets.open_actions([]) == []


# ------------------------------------------------------------------------------------------------ cards and boxes
def test_the_output_card_and_day_picker(holder):
    card = widgets.OutputCard(recent=lambda: ["C:/out"], formats=[("xlsx", "Excel"), ("pdf", "PDF")])
    card.setParent(holder)
    assert card.form.label("folder").text() == "Save to folder:"
    assert card.name.accessibleName() and "(optional)" in card.form.label(
        next(k for k in card.form.rows if k != "folder" and card.form.rows[k][1] is card.name)).text()
    assert card.formats is not None and list(card.formats.buttons) == ["xlsx", "pdf"]
    days = widgets.DayPicker()
    days.setParent(holder)
    seen = []
    days.toggled.connect(lambda: seen.append(1))
    days.set_enabled_keys(range(5))
    days.pick(lambda d: True)                               # All: only the usable days
    assert days.chosen() == ["0", "1", "2", "3", "4"] and seen
    days.set_chosen([6])
    assert days.chosen() == ["6"] and days.note.isHidden()


def test_a_file_box_clears_says_how_many_and_sends_enter(holder, qtbot):
    box = widgets.FileBox("Train prints", lambda: [], lambda _w: [], holder, multi=True)
    assert box.edit.isClearButtonEnabled() and box.browse.text() == "Add..."
    assert box.edit.placeholderText() == "Drop files here"
    clear = [b for b in box.edit.findChildren(QToolButton) if b.accessibleName().startswith("Clear")]
    assert clear and clear[0].accessibleName() == "Clear train prints"
    box.set_label("Original CWN", multi=False)
    assert box.browse.text() == "Browse..." and box.edit.placeholderText() == "Drop a file here"
    with qtbot.waitSignal(box.submitted, timeout=1000):
        box.edit.returnPressed.emit()
    ran = []
    widgets.enter_runs(lambda: ran.append(1), box)
    box.edit.returnPressed.emit()
    assert ran == [1]


def test_recent_files_are_shared_by_type_and_old_lists_still_read():
    recent = {"orig": ["C:/old/a.xlsx"]}                     # (a list from before: the box's own only)
    recent_types.add(recent, "cwn", ["C:/w/new.xlsx"])
    assert recent["type:cwn"] == [os.path.normpath("C:/w/new.xlsx")]
    assert recent_types.files_for(recent, "util") == [os.path.normpath("C:/w/new.xlsx")]
    assert recent_types.files_for(recent, "orig") == ["C:/old/a.xlsx"]
    recent_types.add(recent, "live_xml", ["C:/x/plan.xml"])
    assert recent_types.files_for(recent, "book_xml") == [os.path.normpath("C:/x/plan.xml")]
    assert recent_types.files_for(recent, "other", exts=(".xml",)) == [os.path.normpath("C:/x/plan.xml")]
    for i in range(recent_types.KEEP + 3):
        recent_types.add(recent, "xml", [f"C:/x/{i}.xml"])
    assert len(recent["type:xml"]) == recent_types.KEEP


def test_window_recent_files_reads_by_type(window, tmp_path):
    f = tmp_path / "plan.xml"
    f.write_text("<x/>", encoding="utf-8")
    window.add_recent("live_xml", str(f))
    assert window.recent_files("book_xml") == [os.path.normpath(str(f))]


# ------------------------------------------------------------------------------------------------ small look rules
def test_a_note_hides_while_empty_unless_the_page_says(holder):
    n = widgets.note()
    n.setParent(holder)
    assert n.isHidden()
    n.setText("Something to say")
    assert not n.isHidden()
    n.setText("")
    assert n.isHidden()
    n.setVisible(True)                                     # (shown empty: the page's own choice wins)
    n.setText("")
    assert not n.isHidden()
    m = widgets.note("Words")
    m.setParent(holder)
    m.setVisible(False)                                    # (hidden with words: so too)
    m.setText("Other words")
    assert m.isHidden()


def test_a_capped_note_is_tall_enough_for_its_lines(holder):
    n = widgets.note("word " * 60)
    n.setParent(holder)
    n.setMaximumWidth(200)
    assert n.heightForWidth(900) == QLabel.heightForWidth(n, 200)


def test_the_task_box_shows_no_indent(holder):
    box = widgets.TaskBox([("Compare", [("a", "Compare two CWNs")])], holder)
    box.setCurrentIndex(1)
    assert box.currentText().startswith(" ") and box.shown_text() == "Compare two CWNs"


def test_stylesheet_rules(holder):
    app = qt_app.make_app()
    before = theme.current_setting()
    theme.apply(app, "contrast")
    try:
        sheet = app.styleSheet()
    finally:
        theme.apply(app, before)
    assert 'QPushButton[role="pill"]:checked:disabled' in sheet
    assert sheet.find(":!flat") < sheet.rfind('QPushButton[role="primary"]')   # (contrast's primary wins)
    assert "QListWidget#settingsNav" in sheet and 'QLabel[role="subhead"]' in sheet
    title = sheet[sheet.find("QGroupBox::title"):]
    assert "font-size" in title[:title.find("}")]


def test_high_contrast_number_boxes_draw_their_arrows_from_files(holder):
    import re
    app = qt_app.make_app()
    before = theme.current_setting()
    theme.apply(app, "contrast")
    try:
        sheet = app.styleSheet()
    finally:
        theme.apply(app, before)
    arrows = re.findall(r"QAbstractSpinBox::(up|down)-arrow[^{]*\{ image: url\(([^)]+)\)", sheet)
    assert {part for part, _ in arrows} == {"up", "down"} and len(arrows) == 4      # (each greyed as well)
    assert all(os.path.isfile(path) and "\\" not in path for _, path in arrows)


def test_an_icon_can_carry_its_greyed_out_colour(holder):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QIcon
    from tpt_qt import icons
    if not icons.family():
        pytest.skip("no icon font")
    both = icons.icon("play", "#ffffff", 16, 4, disabled="#808080")
    on = both.pixmap(QSize(20, 16), QIcon.Mode.Normal).toImage()
    off = both.pixmap(QSize(20, 16), QIcon.Mode.Disabled).toImage()
    def inked(image):
        """The colour of the image's most opaque pixel."""
        pixels = [image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())]
        return max(pixels, key=lambda c: c.alpha()).name()
    assert inked(on) == "#ffffff" and inked(off) == "#808080"
    assert icons.icon("play", "#ffffff", 16, 4, disabled="#808080") is both            # (kept, not drawn again)


def test_minimum_window_and_subtitle_cap(window):
    assert (window.minimumWidth(), window.minimumHeight()) == theme.MIN_WINDOW
    head = window.page("stock").findChild(QWidget, "pageHeader")
    subtitle = next(lab for lab in head.findChildren(QLabel) if lab.property("role") == "subtitle")
    assert subtitle.maximumWidth() == widgets.SUBTITLE_MOST


def test_a_greyed_control_says_why(holder):
    b = QPushButton("Run", holder)
    b.setToolTip("Run the task.")
    widgets.set_enabled(b, False, "Choose a CWN first.")
    assert not b.isEnabled() and b.toolTip() == "Choose a CWN first."
    widgets.set_enabled(b, True)
    assert b.isEnabled() and b.toolTip() == "Run the task." and b.accessibleDescription() == ""


def test_dialog_buttons_and_mnemonic_clashes(holder):
    from PySide6.QtWidgets import QDialog
    d = QDialog(holder)
    lay = widgets.dialog_layout(d)
    box = widgets.dialog_buttons(d, ok="Save")
    lay.addWidget(box)
    assert box.main.isDefault() and box.main.property("role") == "primary"
    QPushButton("&Save copy", d)
    QPushButton("&Run", d)
    QPushButton("&Rest", d)
    clashes = widgets.mnemonic_clashes(d)
    assert any(c.startswith("Alt+R") for c in clashes) and any(c.startswith("Alt+S") for c in clashes)


# ------------------------------------------------------------------------------------------------ small windows
def test_data_updates_focus_and_table(window):
    from tpt_qt import data_window
    win = data_window.open_data_updates(window)
    assert not win.page_button.autoDefault() and not win.page_button.hasFocus()
    assert win.table.minimumWidth() > 0
    win.close()


def test_the_update_window_shows_progress_only_while_busy(window):
    from rstools import updater
    from tpt_qt import update_window
    rel = updater.Release("99.0.0", "v99.0.0", "**New things**", "https://example.invalid", "", 10, "")
    win = update_window.UpdateWindow(window, rel)
    win.show()
    assert win.bar.isHidden() and "New things" in win.notes.toPlainText()
    win.failed("No connection.")
    assert win.bar.isHidden()
    win.close()
