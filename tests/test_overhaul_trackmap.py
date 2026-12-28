"""UI overhaul, the track map page: its compact header, the Attune XML and VPT as file boxes with recent files of
their type, labels with colons and no Alt letter used twice, failures on the status line (no box to close) with
Open Settings... and Open beside it, greyed controls that say why, the hover card's "Right-click for more", the
search box's icon, the empty map's hint in the window's type, the guide's part for F1, and the words rules
("picked", "Live trains"). Synthetic data only; skipped where PySide6 is not installed."""
import os
import re
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QAbstractButton, QLabel, QMenu

from test_qt_trackmap import _shown, _told


def test_the_page_has_a_compact_header_and_a_map_window_does_not(page, qtbot, world):
    from tpt_qt import theme
    from tpt_qt.trackmap import window as W
    assert page.header.isVisible() and page.title_label.text() == "Track map"
    assert page.title_label.property("role") == "title" and page.about_label.property("role") == "subtitle"
    assert page.title_label.font().pointSizeF() == theme.title_font(page.about_label.font()).pointSizeF()
    assert page.header.sizeHint().height() < 3 * page.fontMetrics().height()     # (one line: the map keeps its room)
    win = W.open_window(page.window_, str(world / "plan.xml"), "Brighton")
    qtbot.addWidget(win)
    qtbot.waitExposed(win)
    assert not win.page.header.isVisible()                    # (the window's own title names it)
    win.close()


def test_the_plan_files_are_file_boxes_with_labels_and_recent_files_by_type(page, qtbot, world):
    from tpt_qt.widgets import FileBox
    assert isinstance(page.xml_box, FileBox) and page.xml is page.xml_box.edit and page.vpt is page.vpt_box.edit
    labels = {lab.text(): lab for lab in page.findChildren(QLabel) if lab.buddy() is not None}
    assert labels["Attune &XML:"].buddy() is page.xml and labels["&VPT (optional):"].buddy() is page.vpt
    assert labels["&Location:"].buddy() is page.place and labels["Pa&ge:"].buddy() is page.page_box
    assert labels["&Follow a train:"].buddy() is page.follow_box
    assert page.vpt_box.browse.accessibleName() == "Browse for VPT of the same plan"
    _shown(page, qtbot, world)
    plan = os.path.normpath(str(world / "plan.xml"))
    assert plan in page.window_.recent_files("trackmap_xml", (".xml",))
    assert plan in page.window_.recent_files("another_xml", (".xml",))     # (every Attune XML box offers it)


def test_no_alt_letter_is_used_twice_and_tooltips_are_sentences(page):
    from tpt_qt.widgets import mnemonic_clashes
    assert mnemonic_clashes(page) == []
    bad = [b.toolTip() for b in page.findChildren(QAbstractButton)
           if b.toolTip() and not b.toolTip().rstrip().endswith((".", "?"))]
    assert bad == []


def test_failures_are_said_on_the_status_line_with_settings_and_open_beside_it(page, qtbot, monkeypatch, tmp_path):
    from tpt_qt import widgets
    assert page.export() is None                              # (nothing shown yet: said, not in a box)
    assert "first" in _told(page) and not page.said and not page.status_settings.isVisibleTo(page)
    opened = []
    monkeypatch.setattr(widgets, "open_settings_at", lambda w, at: opened.append(at))
    page.tell("To fetch the engineering works, add the incidents address and key in Settings > Accounts and keys.")
    assert page.status_settings.isVisibleTo(page)
    assert page.status_settings.toolTip() == "Open Settings > Accounts and keys."
    page.status_settings.click()
    assert opened == ["Accounts and keys"]
    page.tell("The station details could not be fetched.", "National Rail did not answer.\nMore detail here.")
    assert _told(page) == "The station details could not be fetched. National Rail did not answer."
    assert not page.status_settings.isVisibleTo(page)
    saved = tmp_path / "map.png"
    saved.write_bytes(b"x")
    went = []
    monkeypatch.setattr(widgets, "open_actions", lambda paths, w: [("Open", lambda: went.append(("file", paths))),
                                                                  ("Open folder", lambda: went.append("folder"))])
    page.say_saved(str(saved))
    assert page.status.text() == f"Saved: {saved.name}" and page.status.toolTip() == str(saved)
    assert not page.status.warn
    assert [b.isVisibleTo(page) for b in page.status_open] == [True, True]
    page.status_open[1].click()
    assert went == ["folder"]
    page.status.setText("Something else.")                    # (the next words: the buttons go)
    assert [b.isVisibleTo(page) for b in page.status_open] == [False, False]


def test_messages_of_several_lines_read_as_one_paragraph():
    from rstools.run_texts import settings_page_in
    from tpt_qt.trackmap.window import one_paragraph
    assert one_paragraph("These were not added:\na.docx\nb.txt") == "These were not added: a.docx; b.txt"
    assert one_paragraph("It failed.\n\nTry again.") == "It failed. Try again."
    assert settings_page_in("Check the account in Settings > Accounts and keys.") == "Accounts and keys"
    assert settings_page_in("Settings > Track map names holds them") == "Track map names"
    assert settings_page_in("No settings named") == ""


def test_greyed_controls_say_why(page):
    assert not page.play_button.isEnabled() and page.play_button.toolTip() == "Show a location or the network first."
    assert page.export_button.accessibleDescription() == "Show a location or the network first."


def test_the_hover_card_ends_with_right_click_for_more(page, qtbot, world):
    from tpt_qt.trackmap.hud import RIGHT_CLICK
    _shown(page, qtbot, world)
    page.set_time(3 * 3600)
    i, pts = page._hit[0]
    page._hovered(*pts[0])
    assert page.card.isVisible() and page.card.rows[-1] == RIGHT_CLICK == ("Right-click for more", "hint")


def test_the_search_box_has_its_icon_and_the_empty_map_hint_uses_the_windows_type(page):
    from tpt_qt import theme
    assert not page._find_icon.icon().isNull() and page.find_box.accessibleName() == "Find a train or location"
    hint = page.empty_hint
    assert hint.isVisible() and hint.title in ("No track maps yet", "Choose a timetable", "Choose a location")
    assert hint.fonts[0].pointSizeF() == theme.title_font(page.font()).pointSizeF()
    shown = theme.current(page.window_.opts.theme)
    if shown != "contrast":
        assert hint.ink.name().lower() == theme.colours(shown)["fg"].lower()
        assert hint.quiet.name().lower() == theme.colours(shown)["muted"].lower()


def test_f1_opens_the_guide_at_what_the_map_shows(page):
    assert page.guide_view() == "place"
    page.show_network(True)
    assert page.guide_view() == "network"
    page.live_button.blockSignals(True)                       # (Live trains' feed is never started here)
    page.live_button.setChecked(True)
    try:
        assert page.guide_view() == "live"
    finally:
        page.live_button.setChecked(False)
        page.live_button.blockSignals(False)
    page.network_button.setChecked(False)


def test_the_words_on_the_map(page):
    """'Live trains', never Live alone (Side by side is a name); full stops on the menus'
    tooltips; the picked train's heading."""
    from rstools.trackmap import otherops
    texts = [w.text() for w in page.findChildren(QAbstractButton)] + [w.text() for w in page.findChildren(QLabel)]
    menu = page._data_menu(QMenu(page))
    texts += [a.text() for a in menu.actions()] + [a.toolTip() for a in menu.actions()]
    texts += [w.toolTip() for w in page.findChildren(QAbstractButton)]
    bare = [t for t in texts if re.search(r"\bLive\b(?! trains| View| data)", t)]
    assert bare == []
    assert "Show punctuality from Live trains' kept times" in [a.text() for a in menu.actions()]
    own = [a for a in menu.actions() if a.text() and a.toolTip() not in (a.text(), a.text().removesuffix("..."))]
    assert own and all(a.toolTip().endswith(".") for a in own)           # (Qt's own tooltip is the item's words)
    _routes, why = otherops.national_plans(0, folder=os.devnull)
    assert why.endswith("(it needs a Network Rail open data account in Settings > Accounts and keys).")


def test_the_seats_window_has_labelled_times_and_says_why_it_cannot_save(page):
    from tpt_qt.trackmap.stretch import StretchSeats
    win = StretchSeats(page, saved=lambda path: None)
    try:
        win.show_stretch([], "BTN", "HOV", {"BTN": "Brighton", "HOV": "Hove"}, 0)
        labels = {lab.text(): lab for lab in win.findChildren(QLabel) if lab.buddy() is not None}
        assert labels["&From:"].buddy() is win.start and labels["&To:"].buddy() is win.end
        assert [b.text() for b in win.save_buttons] == ["Save as Excel", "Save as PDF", "Save as Word"]
        assert not win.save_buttons[0].isEnabled() and "choose other times" in win.save_buttons[0].toolTip()
    finally:
        win.close()


def test_a_shortened_status_line_keeps_its_words_in_its_tooltip_after_the_page_clears_it(qtbot):
    from tpt_qt.trackmap.common import _StatusLine
    line = _StatusLine()
    qtbot.addWidget(line)
    line.resize(200, 40)
    line.set_short(True)
    said = "The last train finished at 00:30 and the next one is at 01:50. " * 4
    line.setText(said)
    assert line.toolTip() == said
    line.setToolTip("")                         # (a new view of the map does this)
    line.setText(said)
    assert line.toolTip() == said
    line.setText("Ready.")
    assert line.toolTip() == ""
