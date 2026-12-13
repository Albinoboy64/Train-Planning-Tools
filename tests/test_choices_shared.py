"""The owner's choices of 4.37 in the shared window pieces: the Open split button with 'Open outputs when finished'
in its menu (13), one default output folder in Settings > General (3), Settings > Accounts and keys (2), changes
applied at once (9), the rules reminder as a banner (10), the app opening on the tool used last (16) and Live View
named Side by side (1). Synthetic data only; skipped where PySide6 is not installed."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QCheckBox, QGroupBox, QMessageBox, QPushButton  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from tpt_qt import app as qt_app, menus, shell, widgets  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch):
    qt_app.make_app()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    w = shell.MainWindow(Options(), save_settings=False)
    opened = []
    monkeypatch.setattr(w, "open_outputs", lambda paths, force=False, saved=None, remember=True:
                        opened.append(list(paths)))
    w.opened = opened
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


# ------------------------------------------------------------------------------------------------ the Open button
def test_the_open_button_is_one_split_button_with_the_tick_in_its_menu(window, tmp_path):
    button = widgets.OpenButton(window, report=True)
    assert button.popupMode() == button.ToolButtonPopupMode.MenuButtonPopup
    words = [(w, usable) for w, usable, _d in button.entries()]
    assert words == [("Open output", False), ("Open report", False), ("Open folder", False)]
    assert button.toolTip().startswith(widgets.NOTHING_MADE)
    assert button.menu_.actions()[-1] is button.when_done and button.when_done.isCheckable()
    button.open_main()                                   # (nothing made: nothing opens)
    assert window.opened == []
    out, report = str(tmp_path / "a.xlsx"), str(tmp_path / "a report.pdf")
    button.set_files([out], report=report)
    assert [(w, usable) for w, usable, _d in button.entries()] == [
        ("Open output", True), ("Open report", True), ("Open folder", True)]
    button.open_main()
    assert window.opened == [[out]]
    dict((w, d) for w, _u, d in button.entries())["Open folder"]()
    assert window.opened[-1] == [str(tmp_path)]
    button.set_files([out, str(tmp_path / "b.xlsx")])
    assert button.entries()[0][0] == "Open outputs"
    button.clear_files()
    assert not button.usable()


def test_open_outputs_when_finished_is_one_setting_in_every_menu_and_in_settings(window):
    from tpt_qt.settings_window import open_settings
    one, two = widgets.OpenButton(window), widgets.OpenButton(window)
    assert not window.opts.open_when_done and not one.when_done.isChecked()
    one.when_done.trigger()
    assert window.opts.open_when_done and two.when_done.isChecked()
    win = open_settings(window, "General")
    general = win.pages["General"]
    assert general.ticks["open_when_done"].isChecked()
    general.ticks["open_when_done"].setChecked(False)
    assert not one.when_done.isChecked() and not two.when_done.isChecked()
    win.close()


def test_an_action_bar_given_the_old_buttons_makes_the_open_button_and_hides_the_tick(window):
    """A page that still passes 'Open output', 'Open folder' and the tick gets one Open button: the tick is off the
    bar and the old buttons are in the menu, greyed as they are."""
    run_bar = widgets.RunBar("Run")
    status = widgets.StatusLine("Ready")
    out, folder = QPushButton("Open output"), QPushButton("Open folder")
    clicked = []
    out.clicked.connect(lambda: clicked.append("out"))
    widgets.set_enabled(out, False, "Nothing yet.")
    folder.setEnabled(False)
    tick = widgets.open_when_done_tick(window)
    bar = widgets.ActionBar(run_bar, status, None, [out, folder, tick])
    assert isinstance(bar.open_button, widgets.OpenButton) and bar.open_button in bar.buttons
    assert tick not in bar.buttons and not tick.isVisibleTo(bar) and not out.isVisibleTo(bar)
    assert [(w, usable) for w, usable, _d in bar.open_button.entries()] == [("Open output", False),
                                                                           ("Open folder", False)]
    out.setEnabled(True)
    assert bar.open_button.entries()[0][1]
    bar.open_button.open_main()
    assert clicked == ["out"]
    bar.deleteLater()


@pytest.mark.parametrize("key", ["stock", "stats", "timing"])
def test_each_tool_has_the_open_button_and_no_tick_on_its_bar(window, key):
    page = window.page(key)
    bar = page.action_bar
    assert isinstance(bar.open_button, widgets.OpenButton) and bar.open_button.isVisibleTo(page)
    shown = [b for b in bar.run_bar.findChildren(QCheckBox) if b.isVisibleTo(page)]
    assert not [b for b in shown if b.text() == widgets.WHEN_DONE]
    assert widgets.mnemonic_clashes(page) == []


# ------------------------------------------------------------------------------------------------ output folder
def test_the_default_output_folder_is_chosen_in_general_and_shown_in_each_output_card(window, tmp_path):
    from tpt_qt.settings_window import open_settings
    card = widgets.OutputCard(window=window)
    assert card.folder.edit.placeholderText() == "Downloads" and card.save_folder() == ""
    win = open_settings(window, "General")
    general = win.pages["General"]
    root = tmp_path / "Planning outputs"
    root.mkdir()
    general.output_root.set_text(str(root))                     # (as Browse... sets it: applied at once)
    assert window.opts.output_root == str(root)
    assert card.folder.edit.placeholderText() == "Planning outputs" and str(root) in card.folder.edit.toolTip()
    assert card.save_folder() == str(root) == window.opts.save_folder("")
    card.folder.set_text(str(tmp_path))
    assert card.save_folder() == str(tmp_path) == window.opts.save_folder(card.folder_text())
    general.output_root.set_text(str(tmp_path / "not there"))   # (refused: the folder in use stays)
    assert window.opts.output_root == str(root) and general.root_note.property("role") == "warn"
    general.output_root.set_text("")                            # (the clear icon: Downloads again)
    assert window.opts.output_root == "" and card.folder.edit.placeholderText() == "Downloads"
    card.name.setText("Mine")
    card.name_used()
    assert card.name_text() == ""
    win.close()


def test_the_error_log_is_saved_in_the_default_folder(window, monkeypatch, tmp_path):
    from tpt_qt import dialogs
    seen = []
    monkeypatch.setattr(dialogs, "error_log", lambda parent, folder="": seen.append(folder))
    window.opts.output_root = str(tmp_path)
    window.do("error_log")
    assert seen == [str(tmp_path)]


# ------------------------------------------------------------------------------------------------ Settings
def test_accounts_and_keys_has_three_cards_and_the_old_name_opens_it(window):
    from tpt_qt import settings_window
    assert "Accounts and keys" in settings_window.PAGES and "Live data" not in settings_window.PAGES
    win = settings_window.open_settings(window, "Live data")
    assert win.current_page() == "Accounts and keys"
    page = win.pages["Accounts and keys"]
    titles = [g.title() for g in page.findChildren(QGroupBox)]
    assert titles == ["Network Rail open data account", "HSP key", "Knowledgebase keys"]
    assert not [b for b in page.findChildren(QPushButton) if b.text() == "Browse..."]     # (no reference files)
    link = widgets.settings_link("Add key...", "Live data")
    assert link.settings_page == "Accounts and keys" and link.toolTip() == "Open Settings > Accounts and keys."
    opened = []
    window.open_settings("Live data")
    opened.append(win.current_page())
    assert opened == ["Accounts and keys"]
    win.close()


def test_the_days_to_keep_apply_at_once_and_a_typed_account_is_asked_about(window, monkeypatch):
    from rstools.livefeed import account
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "Accounts and keys")
    page = win.pages["Accounts and keys"]
    page.days.setValue(30)
    assert account.keep_days() == 30 and "30 days" in page.status.text()
    assert not page.dirty and win.unsaved() == []
    page.email.textEdited.emit("me@example.com")
    assert page.dirty and win.unsaved() == ["Accounts and keys"]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Discard))
    win.close()


def test_a_file_limit_applies_when_its_box_is_left(window):
    from rstools import limits
    from rstools.limits_edit import _is_mb, _show
    from tpt_qt.settings_window import open_settings
    win = open_settings(window, "File limits")
    page = win.pages["File limits"]
    assert not [b for b in page.findChildren(QPushButton) if b.text() == "Save"]
    name = next(iter(page.boxes))
    box = page.boxes[name]
    before = limits.current()[name]
    box.setText(_show(before * 2, _is_mb(name)))
    box.editingFinished.emit()
    assert limits.current()[name] == before * 2 and "changed" in page.status.text()
    box.setText("lots")
    box.editingFinished.emit()
    assert limits.current()[name] == before * 2 and "not a positive number" in page.status.text()
    page.reset()
    assert limits.current()[name] == limits.DEFAULTS[name] and page.status.text() == "Back to the built-in limits."
    assert win.unsaved() == []
    win.close()
    limits.reload()


# ------------------------------------------------------------------------------------------------ the shell
def test_the_rules_reminder_is_a_banner(window, monkeypatch):
    from rstools import rules
    monkeypatch.setattr(rules, "new_timetable_reminder", lambda start: "First time for DEC27.")
    assert window.rules_reminder("2027-12-12") == "First time for DEC27."
    assert window.banner.isVisibleTo(window) and window.banner.action.text() == "Open Settings > Rules..."
    assert not window.findChildren(QMessageBox)


def test_the_app_opens_on_the_tool_used_last_and_builds_only_that_page(qtbot):
    qt_app.make_app()
    w = shell.MainWindow(Options(last_tool="timing"), save_settings=False)
    qtbot.addWidget(w)
    assert w.current_tool() == "timing" and list(w.made) == ["timing"]
    w.show_tool("live")
    assert w.opts.last_tool == "live" and w.opts.last_tab == 0
    w.show_tool("trackmap")
    assert w.opts.last_tool == "trackmap" and w.opts.last_tab == 9
    old = shell.MainWindow(Options(last_tab=9), save_settings=False)          # (settings from before 4.37)
    qtbot.addWidget(old)
    assert old.current_tool() == "trackmap" and list(old.made) == ["trackmap"]
    unknown = shell.MainWindow(Options(last_tool="gone"), save_settings=False)
    qtbot.addWidget(unknown)
    assert unknown.current_tool() == "stock"


def test_the_last_tool_is_kept_in_the_settings_file(tmp_path):
    path = str(tmp_path / "settings.json")
    assert Options(last_tool="stats").save(path)
    assert Options.load(path).last_tool == "stats"


def test_live_view_is_named_side_by_side_in_the_window(window):
    assert window.buttons["live"].text() == "Side by side" and shell.tool_name("live") == "Side by side"
    assert menus.TAB_NAMES[3] == "Side by side"
    assert ("Ctrl+4", "tool", "live", "Side by side") in menus.SHORTCUTS
    assert [name for name, _keys in menus.PAGE_SHORTCUTS] == ["Side by side", "Track map"]
    from rstools import guide
    assert shell.guide_chapter("live") in {chapter for chapter, _sections in guide.GUIDE}
    assert window.pages.widget(window.page_of["live"]).accessibleName() == "Side by side"
