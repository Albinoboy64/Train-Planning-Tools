"""Phase 2 of the plan after 5.0.29, the window's part: the result bar, status line and notification say what happened
(amber for nothing measured or something to check, red for a failure), nothing of another run is left on a page,
Enter never means Yes to deleting, and the smaller faults found beside them. Made-up files only; skipped where PySide6
is not installed."""
import os
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QLabel, QMessageBox, QPushButton

from rstools import run_texts, ttset

YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


@pytest.fixture
def window(main_window, monkeypatch):
    """The main window (questions answered Yes); window.told: each notification's (title, summary, whether it went
    well)."""
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: YES))
    w = main_window(boxes_ok=True, recent=True, notify=True, outputs=True, size=(1300, 900))
    w.told = []
    w.notify_done = lambda title, text, ok=True: w.told.append((title, text, ok))
    return w


@pytest.fixture
def asked(window, monkeypatch):
    """Every question asked: (its words, its buttons, the one Enter presses); each is answered No (or Cancel)."""
    found = []

    def question(_parent, _title, text, buttons=YES | NO, default=QMessageBox.StandardButton.NoButton):
        found.append((text, buttons, default))
        return NO
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return found


def _state(page) -> str:
    bar = page.action_bar.result
    return bar.property("state") if bar.isVisibleTo(page) else ""


def _said(page) -> str:
    return page.action_bar.result.accessibleDescription()


def _sets(window, *names):
    page = window.page("timetables")
    window.show_tool("timetables")
    left = list(names)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (left.pop(0), True)))
        for _ in names:
            page.new_set()
    return page


# --------------------------------------------------------------------------------------------- what a result says
def test_the_result_the_status_and_the_notification_agree(window):
    page = window.page("stock")
    page._took = 1.0
    page.tell("Compared", "3 changes found.")
    assert _state(page) == "ok" and window.told[-1][2] and "needs checking" not in page.status.text()
    page.tell("Compared", "Saved.", ["Nothing was compared."])
    assert _state(page) == "warn" and _said(page).index("Nothing was compared.") < _said(page).index("Saved.")
    assert window.told[-1][1].startswith("Nothing was compared.") and "needs checking" in page.status.text()
    page.tell("Compared", "1 made.", ["2 could not be compared."], failed=True)
    assert _state(page) == "error" and window.told[-1][2] is False


def test_check_everything_with_a_failed_check_is_not_a_success(window, tmp_path):
    """UXW-1: a check that failed ended green, with a tick."""
    from rstools import checkall as C
    page = _sets(window, "May 27")
    lst = tmp_path / "c.xlsx"
    lst.write_text("x")
    page.begin_run()
    page._checked("May 27", C.Checked(str(tmp_path), str(lst), [
        C.Outcome("Date splits", C.DONE, found="2 parts."), C.Outcome("Merge check", C.FAILED, found="No CWN.")]))
    assert _state(page) == "error" and "failed" in _said(page) and window.told[-1][2] is False
    page.begin_run()
    page._checked("May 27", C.Checked(str(tmp_path), str(lst), [C.Outcome("Date splits", C.DONE, found="2 parts.")]))
    assert _state(page) == "ok" and window.told[-1][2]


def test_checks_that_checked_nothing_are_amber_on_the_page(window, qtbot, tmp_path):
    """UXT-2: Section 4 with no train through any possession was green, 'no clashes'."""
    import test_timetable as tt
    window.show_tool("timing")
    tab = window.page("timing")
    tab.out.folder.set_text(str(tmp_path))
    xml, pdf = str(tmp_path / "p.xml"), str(tmp_path / "s4.pdf")
    tt.write_s4_xml(xml)
    tt.write_s4_pdf(pdf, [("Nowhere and Elsewhere 1.1", "MID WEEK", "0140 T-F to 0350 T-F BLOCKED", "")])
    tab.set_mode("section4")
    tab.s4_boxes["xml"].set_text(xml)
    tab.s4_boxes["pdf"].set_text(pdf)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    assert _state(tab) == "warn" and "Nothing was checked" in _said(tab), _said(tab)


def test_cwns_for_different_days_or_an_unknown_part_are_amber_on_the_page(window, qtbot, tmp_path):
    """CWN-2 and CWN-4 (5.0.32): combining CWNs by period ended green, 'no changes'."""
    import test_cwn_periods as cp
    window.show_tool("stock")
    tab = window.page("stock")
    tab.set_mode("cwn_periods")
    tab.out_dir.set_text(str(tmp_path))
    sx = cp._named(tmp_path, "sx", "SX May 27", [cp._block("1A01", "06.00", "Victoria")])
    so = cp._named(tmp_path, "so", "SO May 27", [cp._block("1A01", "09.00", "Victoria", days={5})], frozenset({5}))
    undated = cp.write_period(tmp_path / "x.xlsx", "SX Test", "no dates", [cp._block("1A02BS", "09.00", "Worthing")])
    plan = cp._versions(tmp_path / "plan.xml", cp.THREE)
    for files, words in (([sx, so, "", ""], "so nothing was compared with it"),
                         ([undated, "", plan, ""], "It cannot be told which part")):
        for box, text in zip(tab.berth_boxes["cwn_periods"], files):
            box.set_text(text)
        tab.run()
        qtbot.waitUntil(lambda: not tab.running, timeout=60000)
        assert _state(tab) == "warn" and words in _said(tab), _said(tab)


def test_check_everything_on_an_empty_set_makes_nothing(window, tmp_path):
    """UXW-3."""
    out = tmp_path / "out"
    out.mkdir()
    window.opts.output_root = str(out)
    page = _sets(window, "May 27")
    page.run()
    assert not page.running and _state(page) == "warn" and "no files yet" in _said(page) and not os.listdir(out)
    assert page.status.text() == run_texts.NOT_RUN


# ------------------------------------------------------------------------------------------------- old results gone
@pytest.mark.parametrize("tool, first, other", [("stock", "compare", "reorder"), ("timing", "timetables", "section4"),
                                                ("stats", "summary", "packs")])
def test_another_task_shows_nothing_of_the_last_run(window, tmp_path, tool, first, other):
    """UXS-13, UXT-3, UXT-4: Details, the status line and Open still held the last task's run."""
    made = tmp_path / "made.xlsx"
    made.write_text("x")
    window.show_tool(tool)
    page = window.page(tool)

    def pick(mode):
        page.task_box.show_mode(mode)
        page._task_picked()
    pick(first)
    page._took = 1.0
    page.log_line("What the last run did")
    page.tell("Finished", "3 changes.")
    page.action_bar.open_button.set_files([str(made)])
    page.action_bar.show_details(True)
    pick(other)
    assert not page.action_bar.result.isVisibleTo(page) and page.log.toPlainText().strip() == ""
    assert page.status.text() == run_texts.READY and page.action_bar.open_button.outputs == []


def test_a_refused_run_shows_nothing_of_the_last_one(window):
    """UXS-20: 'Finished' and the last log stayed under the refusal."""
    window.show_tool("stock")
    page = window.page("stock")
    page.set_mode("compare")
    page._took = 1.0
    page.log_line("What the last run did")
    page.tell("Finished", "3 changes.")
    page.run()
    assert _state(page) == "warn" and page.status.text() == run_texts.NOT_RUN
    assert "last run" not in page.log.toPlainText()


def test_another_set_shows_nothing_of_the_last_ones_check(window, tmp_path, monkeypatch):
    """UXW-12: also when the set that was checked is removed."""
    page = _sets(window, "May 27", "Dec 26")
    page._took = 1.0
    page.tell("Check everything finished", "All done.")
    page.log_line("Dec 26 was checked")
    page._fill_list("May 27")
    page._show_set()
    assert not page.action_bar.result.isVisibleTo(page) and "Dec 26" not in page.log.toPlainText()
    page.tell("Check everything finished", "All done.")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: YES))
    page.remove_set()
    assert not page.action_bar.result.isVisibleTo(page)


# ------------------------------------------------------------------------------------------------- Enter, and questions
def test_enter_presses_ok_in_the_berthing_charts_dialogs(window, qtbot):
    """UXD-1: Enter pressed Back to built-in, Add files... or Find."""
    from rstools.berthing import activities
    from tpt_qt.stock.locations import LocationsDialog
    from tpt_qt.stock.nextday_dialogs import ActivityColoursDialog, BerthingRulesDialog, RoadEndsDialog
    for dlg in (RoadEndsDialog(window, []), ActivityColoursDialog(window, dict(activities.COLOURS)),
                BerthingRulesDialog(window, [], {}), LocationsDialog(window, "TLGN", [], lambda log: [])):
        qtbot.addWidget(dlg)
        dlg.show()
        default = [b for b in dlg.findChildren(QPushButton) if b.isDefault()]
        assert [b.text() for b in default] == ["OK"], type(dlg).__name__
        qtbot.keyClick(dlg, Qt.Key.Key_Return)
        assert dlg.result() == 1 and dlg.result_ is not None, type(dlg).__name__


def test_enter_never_deletes_replaces_or_forgets(window, asked):
    """UXD-9."""
    from tpt_qt import dialogs, widgets
    log = dialogs.ErrorLogDialog(window, "2026-12-23 00:00:00\nValueError: made up\n")
    next(b for b in log.findChildren(QPushButton) if b.text().startswith(("Clear", "Delete"))).click()
    assert not widgets.sure(window, "Delete it?") and asked
    for text, _buttons, default in asked:
        assert default == NO and "?" in text, text
    asked.clear()
    assert widgets.ask_save(window, "Save the changes?") == "cancel"
    B = QMessageBox.StandardButton
    assert asked[0][1] == B.Save | B.Discard | B.Cancel


def test_no_question_about_deleting_is_asked_without_a_default():
    """UXD-9, for the ones to come: a yes or no question in the window goes through widgets.sure (Enter: No), or is one
    of those where Yes loses nothing."""
    import re
    from shared_fixtures import ROOT
    found = []
    for folder, _dirs, files in os.walk(os.path.join(ROOT, "tpt_qt")):
        for name in files:
            if not name.endswith(".py") or name == "widgets.py":
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = fh.read()
            for m in re.finditer(r"QMessageBox\.question\(", text):
                words = text[m.end():m.end() + 260]
                if re.search(r"\b(Delete|Replace|Forget|Remove|Clear|Put every|Stop it)\b", words):
                    found.append(f"{name}: {' '.join(words.split())[:80]}")
    assert found == []


# ------------------------------------------------------------------------------------------------- the smaller faults
def test_more_options_shows_only_with_something_to_open(window):
    """UXS-1."""
    window.show_tool("stock")
    tab = window.page("stock")
    for mode in ("date_check", "berth_blank", "berth_make"):
        tab.set_mode(mode)
        tab.more_chart.button.setChecked(True)
        lay = tab.more_chart.lay
        rows = [lay.itemAt(i).widget() for i in range(lay.count())]
        inside = [w for w in rows if w is not None and w is not tab.more_chart.button and w.isVisibleTo(tab)]
        assert tab.more_chart.isVisibleTo(tab) == bool(inside), mode


def test_a_run_buttons_tooltip_follows_its_words(window):
    """UXW-6: once greyed, its tooltip stayed at what it first said."""
    from tpt_qt.widgets import set_enabled
    bar = window.page("stock").run_bar
    bar.set_run_text("Compare")
    set_enabled(bar.run, False, "Running")
    set_enabled(bar.run, True)
    bar.set_run_text("Make the chart")
    tip = bar.run.toolTip()
    set_enabled(bar.run, False, "Choose a file first.")
    assert bar.run.toolTip() == "Choose a file first."
    set_enabled(bar.run, True)
    assert bar.run.toolTip() == tip and "Make the chart" in tip and "Compare" not in tip


def test_ready_is_not_said_with_no_set(window):
    """UXW-8."""
    window.show_tool("timetables")
    page = window.page("timetables")
    assert not page.run_bar.run.isEnabled() and page.status.text() != run_texts.READY
    _sets(window, "May 27")
    assert page.run_bar.run.isEnabled() and page.status.text() == run_texts.READY


def test_a_file_the_box_cannot_use_is_not_kept_and_one_that_has_gone_is_flagged(window, tmp_path):
    """UXD-3 and UXW-5, the Timetables boxes: any file was taken unread, and one that had gone was not flagged."""
    page = _sets(window, "May 27")
    wrong = tmp_path / "notes.txt"
    wrong.write_text("x")
    page.boxes["xmls"].set_text(str(wrong))
    assert ttset.load()[0][0].xmls == [] and page.boxes["xmls"].text() == "" and "notes.txt" in _said(page)
    page.current().xmls = [str(tmp_path / "plan.xml")]      # (chosen earlier, and since moved)
    page._show_set()
    assert "plan.xml" in page.needs.text() and page.needs.property("state") != ""


def test_lists_that_could_not_be_checked_are_not_up_to_date(window):
    """UXW-5."""
    from tpt_qt import data_window
    win = data_window.open_data_updates(window)
    win.checked([], ["The track model could not be checked: no internet connection."])
    assert "up to date" not in win.head.text() and "could not be checked" in win.head.text()
    win.checked([], [])
    assert win.head.text() == "Every list is up to date"
    win.close()


def test_an_own_copy_that_is_another_file_is_put_back_and_said(window, tmp_path):
    """UXD-3, the Data updates window."""
    from rstools import dataupdates as du
    from tpt_qt import data_window
    wrong = tmp_path / "notes.json"
    wrong.write_text('{"rows": []}')
    win = data_window.open_data_updates(window)
    win.own[du.SMART].set_text(str(wrong))
    win.choose_own(du.SMART)
    assert win.own[du.SMART].text() == "" and du.own_file(du.SMART) == "" and "not changed" in win.sub.text()
    win.close()


def test_the_operators_buttons_say_what_they_are(window):
    """From phase 1: the merge check's Operators buttons had no visible label."""
    tab = window.page("stock")
    row = tab.split_ops.parentWidget()
    assert "Operators:" in [lab.text() for lab in row.findChildren(QLabel)]


def test_trim_with_no_maps_kept_says_so(tmp_path, monkeypatch):
    """UXM-3: it was reported as an unexpected error."""
    from rstools.trackmap import pdfmap
    from tpt_qt.trackmap import mapfiles
    monkeypatch.setattr(pdfmap, "stored_maps", lambda: [])
    (tmp_path / "plan.xml").write_text("<x/>")
    said = []
    mapfiles._ask_trim(SimpleNamespace(tell=said.append, _vpt="", _maps_work=lambda *a: None,
                                       xml=SimpleNamespace(text=lambda: str(tmp_path / "plan.xml"))))
    assert len(said) == 1 and "no track maps to trim" in said[0]


def test_play_works_on_the_network_after_overnight(page, qtbot, world, monkeypatch):
    """UXM-2: play and speed stayed greyed on the network view."""
    from rstools.trackmap import style
    page.mode.setCurrentText(style.NIGHT_MODE)
    monkeypatch.setattr(page, "network_shown", lambda: True)
    page._controls_state()
    assert page.play_button.isEnabled() and page.speed.isEnabled() and page.slider.isEnabled()


def test_a_train_from_a_place_off_the_maps_is_named_not_coded(page, qtbot, world):
    """UXM-5: "'HOVE' is not a location in plan.xml", and the Place box left on the code."""
    from test_qt_trackmap import _shown
    _shown(page, qtbot, world)
    page.show_train(str(world / "plan.xml"), "5H73BV", follow=True)
    qtbot.waitUntil(lambda: "stays where it was" in page.status.text(), timeout=30000)
    assert page.status.text().startswith("No page of the track maps kept names Hove.")
    assert page.place.currentText() == "Hove"


def test_the_smallest_window_with_the_largest_text_shows_every_button(window, qtbot):
    """UXW-10: Side by side lost its Browse... buttons off the page's edge, and the run button's words were cut."""
    from PySide6.QtWidgets import QApplication
    from tpt_qt import theme
    app = QApplication.instance()
    window.resize(window.minimumSize())
    window.show_tool("live")
    page = window.page("live")
    try:
        theme.apply(app, "light", list(theme.TEXT_SIZES)[-1])
        for mode in ("cwn", "timetables", "berth_next"):
            page.set_mode(mode)
            qtbot.wait(150)                  # (laid out again: nothing says when it has settled)
            view, run = page.page_scroll.viewport(), page.run_bar.run
            for key, box in page.boxes.items():
                if box.isVisibleTo(page):
                    assert box.browse.mapTo(view, box.browse.rect().topRight()).x() <= view.width(), (mode, key)
            assert run.width() >= run.sizeHint().width(), mode
    finally:
        theme.apply(app, "light", window.opts.text_size)


@pytest.mark.parametrize("key", ["stock", "timing", "stats", "live"])
def test_stop8_a_stop_before_a_runs_first_message_ends_it(window, qtbot, key):
    """The page stayed at Stopping... until the job first had something to say."""
    page, ran = window.page(key), []
    page.begin_run()
    page.stop_run()
    assert page.status.text() == "Stopping..."
    page.start_run(lambda: ran.append(1))
    qtbot.waitUntil(lambda: not page.running, timeout=5000)
    assert ran == [] and page.run_bar.run.isEnabled()


@pytest.mark.parametrize("key", ["stock", "timing", "stats"])
def test_uxs19_a_name_that_cannot_be_used_as_typed_is_said_under_its_box_and_in_details(window, key):
    """A typed 'SX Proof 1/2' was saved as 'SX Proof 1-2' without a word."""
    page = window.page(key)
    card = page.out_card
    for fine in ("", "SX Proof 1", "SX Proof 1.xlsx"):
        card.name.setText(fine)
        assert card.name_note.text() == "" and card.name_note.isHidden()
    card.name.setText("SX Proof 1/2")
    assert card.name_note.text().startswith("Will be saved as SX Proof 1-2. ") and not card.name_note.isHidden()
    if not card.name.isEnabled():
        return
    page.begin_run()
    page._finish("done")
    assert "Note: the output name used is SX Proof 1-2. " in page.log.toPlainText()
    card.name_used()
    assert card.name_note.isHidden()
