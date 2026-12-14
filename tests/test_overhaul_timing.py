"""The UI overhaul of the Timing Tools page: one column of cards with the Output card under the input (where the
other tools have it), one label column, the shared Output card, no Clear buttons, plural boxes that say so, the HSP
key shown before Run with the way to Settings > Accounts and keys, the Section 4 card's Rule sets..., problems and
failures in the result bar (with Open Settings where the words name a Settings page), the settled finish titles,
date boxes, day pills and station boxes for the running check, Enter runs, and the page's words. Synthetic data only;
skipped where PySide6 is not installed."""
import os
import re

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtWidgets import QDateEdit, QGroupBox, QMessageBox, QPushButton, QWidget  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.timetable import choices  # noqa: E402
from tpt_qt import app as qt_app, shell, widgets  # noqa: E402


@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    boxes = []

    def say(*a, **k):
        boxes.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    opened = []
    monkeypatch.setattr(w, "open_settings", lambda page="General": opened.append(page))
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("timing")
    t = w.page("timing")
    t.boxes_shown, t.settings_opened = boxes, opened
    return t


def _said(tab):
    return tab.action_bar.result.accessibleDescription()


def _cards(tab):
    return [c for c in tab.findChildren(QGroupBox) if c.isVisibleTo(tab)]


# ------------------------------------------------------------------------------------------------ the layout
def test_the_output_card_is_under_the_input_in_the_one_column(tab):
    """look.md 7: the Output card sat on the right on Timing Tools, on the left on the other tools."""
    left = tab.page_scroll.left_col
    for mode in choices.MODES_ALL:
        tab.set_mode(mode)
        cards = _cards(tab)
        # (the changes sheet has its rows, for notes, between them: read, then noted, then saved)
        between = ["Rows and notes"] if mode == choices.TOVR else []
        assert [c.title() for c in cards] == ["Input", *between, "Output"], mode
        assert all(left.isAncestorOf(c) for c in cards), mode
        assert isinstance(cards[-1], widgets.OutputCard)
        assert all(a.geometry().bottom() < b.geometry().top() for a, b in zip(cards, cards[1:]))
    assert not tab.page_scroll.right_col.findChildren(QGroupBox)          # (nothing left empty beside it)
    assert left.maximumWidth() < 5000                                     # (a readable width, not the whole screen)


def test_every_box_starts_on_one_line_and_no_page_clear_buttons(tab, qtbot):
    """look.md 5 and 10: one label column for every card; the file boxes' own clear icon, no Clear buttons."""
    for mode in choices.MODES_ALL:
        tab.set_mode(mode)
        qtbot.wait(5)
        starts = set()
        for form_label in tab.findChildren(widgets.FormLabel):
            buddy = form_label.buddy()
            if buddy is not None and buddy.property("role") == "quiet":
                continue                                  # (the HSP key's row: its link comes after the words)
            if form_label.isVisibleTo(tab) and buddy is not None and buddy.isVisibleTo(tab):
                starts.add(buddy.mapTo(tab, buddy.rect().topLeft()).x())
        assert len(starts) == 1, (mode, starts)
        assert not [b for b in tab.findChildren(QPushButton) if b.text() == "Clear" and b.isVisibleTo(tab)], mode
    assert widgets.mnemonic_clashes(tab) == []


def test_boxes_for_several_files_say_so(tab):
    assert tab.s4_boxes["pdf"].browse.text() == "Add..." and tab.s4_boxes["others"].multi
    assert tab.s4_boxes["xml"].edit.placeholderText() == "Drop a file here"
    tab.set_mode("prints")
    assert tab.cmp_boxes["a"].edit.placeholderText() == "Drop files here" and tab.cmp_boxes["a"].multi
    assert tab.cmp_boxes["a"].browse.accessibleName() == "Browse for original train prints or VPT"
    tab.set_mode("timetables")
    assert tab.cmp_boxes["a"].browse.text() == "Browse..." and not tab.cmp_boxes["a"].multi


def test_optional_boxes_say_so_in_the_label_and_the_output_card_is_the_shared_one(tab):
    tab.set_mode(choices.S4)
    labels = {lab.text() for lab in tab.findChildren(widgets.FormLabel) if lab.isVisibleTo(tab)}
    assert {"GTR VPT (optional):", "Other operators (optional):", "Output name (optional):"} <= labels
    assert all(lab.endswith(":") and not lab.endswith("::") for lab in labels)
    assert tab.out.name.placeholderText() == "Section 4 check \u2013 [XML name]"
    tab.set_mode(choices.ASSOC)
    assert not tab.fmt.isVisibleTo(tab)                                   # (a tracker: Excel only)


# ------------------------------------------------------------------------------------------------ the way to Settings
def test_the_running_check_shows_the_hsp_key_before_run(tab, monkeypatch):
    """flow.md 1: the missing key was said only after Run; now the card says so, with the way to Accounts and keys."""
    from rstools.livefeed import account
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    tab.set_mode(choices.RUNNING)
    assert tab.hsp_state.text() == "Not added yet." and tab.hsp_state.property("role") == "warn"
    assert tab.hsp_link.text() == "Add key..." and tab.hsp_link.settings_page == "Accounts and keys"
    tab.hsp_link.click()
    assert tab.settings_opened == ["Accounts and keys"]
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.sendEvent(tab, QEvent(QEvent.Type.ActivationChange))      # (back from Settings)
    assert tab.hsp_state.text() == "Added." and tab.hsp_link.text() == "Change key..."


def test_the_section4_card_has_its_rule_sets_link(tab):
    tab.set_mode(choices.S4)
    assert tab.rule_sets.isVisibleTo(tab) and tab.rule_sets.text() == "Rule sets..."
    tab.rule_sets.click()
    assert tab.settings_opened == ["Rules"]


def test_problems_go_to_the_result_bar_with_open_settings(tab, monkeypatch, tmp_path):
    from rstools import rules
    monkeypatch.setattr(rules, "active_set_info", lambda: None)
    xml = tmp_path / "plan.xml"
    xml.write_text("x")
    tab.set_mode(choices.S4)
    tab.s4_boxes["xml"].set_text(str(xml))
    tab.run()
    assert not tab.running and not tab.boxes_shown
    assert _said(tab).startswith("Choose the Section 4 PDFs, or add a Section 4 rule set in Settings > Rules.")
    assert tab.action_bar.result.state == "warn"
    assert [b.text() for b in tab.action_bar.result.buttons] == ["Open Settings"]
    tab.action_bar.result.buttons[0].click()
    assert tab.settings_opened == ["Rules"]
    tab.set_mode("timetables")
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert _said(tab) == choices.FILES_DROP and not tab.action_bar.result.buttons and not tab.boxes_shown


def test_a_failed_run_is_said_in_the_result_bar(tab, qtbot, monkeypatch, tmp_path):
    """flow.md 4: a failure was a box to close; now it is the result bar in red, with Open Settings when it helps."""
    import rstools.timetable.engine as engine
    a, b = tmp_path / "gtr.xlsx", tmp_path / "nr.xlsx"
    a.write_text("x")
    b.write_text("x")

    def fail(*_a, **_k):
        raise engine.TimetableRunError("The station list could not be read. Check Settings > Accounts and keys.")
    monkeypatch.setattr(engine, "run", fail)
    tab.set_mode("timetables")
    tab.cmp_boxes["a"].set_text(str(a))
    tab.cmp_boxes["b"].set_text(str(b))
    tab.out.folder.set_text(str(tmp_path))
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=30000)
    result = tab.action_bar.result
    assert result.state == "error" and not tab.boxes_shown
    assert _said(tab).startswith("Check the GTR timetable against Network Rail failed The station list")
    assert [b.text() for b in result.buttons] == ["Open Settings"]


# ------------------------------------------------------------------------------------------------ finish titles
def test_finish_titles_are_the_settled_ones(tab):
    assert choices.done_title(choices.DAYMERGE) == "Merge check finished"
    assert choices.done_title(choices.TOVR) == "Changes sheet created"
    assert choices.done_title(choices.RUNNING) == "Running check finished"
    assert choices.done_title("timetables") == ""                        # (widgets.finish_title of the task)
    assert choices.failed_title("prints") == "Compare two sets of train prints or VPT exports failed"
    tab.set_mode("timetables")
    assert tab._title() == "Check the GTR timetable against Network Rail finished"
    tab.set_mode(choices.TOVR)
    tab._finished([os.path.join("C:\\", "x", "changes \u2013 Changes sheet.xlsx")], "42 rows.",
                  choices.warnings_note(2))
    said = _said(tab)
    assert said.startswith("Changes sheet created 42 rows.") and "Saved: changes \u2013 Changes sheet.xlsx" in said
    assert "2 warnings: see the log." in said
    assert [b.text() for b in tab.action_bar.result.buttons] == ["Open", "Open folder"]
    assert tab.open_button.entries()[0][:2] == ("Open output", True) and "Run the task first" not in \
        tab.open_button.toolTip()


def test_greyed_open_buttons_say_why(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    qtbot.addWidget(w)
    page = w.page("timing")
    assert not page.open_button.usable() and "Run the task first" in page.open_button.toolTip()


# ------------------------------------------------------------------------------------------------ the running check
def test_the_running_check_has_date_boxes_day_pills_and_station_names(tab, qtbot):
    tab.set_mode(choices.RUNNING)
    for d in tab.rn_dates.values():
        assert isinstance(d, QDateEdit) and d.calendarPopup() and d.displayFormat() == "dd/MM/yyyy"
        assert d.maximumDate() < d.maximumDate().currentDate()
    assert isinstance(tab.rn_days, widgets.Pills) and tab.rn_days.value() in dict(choices.RUN_DAYS)
    assert tab.rn_boxes["rn_t1"].placeholderText() == "e.g. 07:00"
    qtbot.waitUntil(lambda: tab.station_list.rowCount() > 100, timeout=10000)
    assert "Brighton (BTN)" in tab.station_list.stringList()
    tab.rn_boxes["rn_from"].setText("Brighton (BTN)")
    tab.rn_boxes["rn_to"].setText("vic")
    assert tab.out.name.placeholderText().startswith("Running against the plan BTN-VIC ")


def test_the_station_rules():
    assert choices.crs_of("Brighton (BTN)") == "BTN" and choices.crs_of(" btn ") == "BTN"
    assert "London Victoria (VIC)" in choices.station_choices()
    state = {**choices.defaults(), "rn_from": "Brighton", "rn_to": "VIC", "rn_t1": "07:00", "rn_t2": "10:00",
             "rn_d1": "02/11/2026", "rn_d2": "06/11/2026"}
    assert choices.check_running(state, True) == \
        "Pick the first station from the list, or type its three-letter code, e.g. BTN."
    assert choices.running_inputs({**state, "rn_from": "Brighton (BTN)"})["frm"] == "BTN"
    assert choices.problem_parts("Short.\nMore") == ("Short.", "More")
    head, rest = choices.problem_parts(choices.check_running(state, False))
    assert head == "Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys."
    assert rest.startswith("Subscribe")
    assert choices.settings_page(head) == "Accounts and keys" and choices.settings_page("Choose the XML.") == ""


def test_enter_in_a_box_runs_the_task(tab, qtbot):
    from PySide6.QtTest import QTest
    tab.set_mode(choices.ASSOC)
    tab.as_boxes["xml"].edit.setFocus()
    QTest.keyClick(tab.as_boxes["xml"].edit, Qt.Key.Key_Return)
    assert _said(tab) == "Choose the associations tracker."


# ------------------------------------------------------------------------------------------------ words
def test_the_page_words_follow_the_rules(tab):
    """docs-followups.md and words.md: '(reference)' not ' - reference', the TPRs group heading, the day merge run
    button, no hyphen used as a dash, no '(s)', no contractions; tooltips end with a full stop; the subtitle is one
    line."""
    assert choices.SIDES["print_tt"][0] == "Train prints (reference):"
    assert choices.SIDES["list_tt"][0] == "Attune train list (reference):"
    assert "Section 4 and Timetable Planning Rules (TPRs)" in [g for g, _t in choices.TASK_GROUPS]
    assert choices.layout(choices.DAYMERGE, "timetables").run_text == "Check what could merge"
    words = [choices.ONE_FILE, choices.RUN_NOTE, choices.RUN_TIP, choices.RUN_TOCS_TIP, choices.TOVR_NOTE,
             choices.TOVR_ABOUT, choices.DM_NOTE, choices.rule_set_text("")]
    words += [t for _g, tasks in choices.TASK_GROUPS for _m, t in tasks] + [g for g, _t in choices.TASK_GROUPS]
    for w in tab.findChildren(QWidget):
        text = getattr(w, "text", None)
        words += [w.toolTip() if w is not tab.out.name else ""] + ([text()] if callable(text) else [])
    for text in words:
        assert " - " not in text and "(s)" not in text, text
        assert not re.search(r"\b(can't|don't|isn't|won't|doesn't)\b", text), text
    for w in tab.findChildren(QWidget):
        tip = w.toolTip()
        if tip and not re.search(r"\(\w+(\+\w+)*\)$", tip):                # (a name-and-key tooltip has none)
            assert tip.endswith("."), (w, tip)
    from tpt_qt.timing.tab import ABOUT
    assert tab.fontMetrics().horizontalAdvance(ABOUT) < widgets.SUBTITLE_MOST
