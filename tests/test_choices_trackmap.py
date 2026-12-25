"""The owner's choices (4.37.0) on the track map: Maps holds only the maps' upkeep, the data layers are under Show,
and a Reports menu has the reports and checks under names of their own (choice 7); the other operators' files are
the one list every tool shares (choice 6); everything the map saves goes to the output folder in Settings > General
(choice 3); Settings > Live data is now Settings > Accounts and keys, and the reference files are chosen in Help >
Data updates (choice 2); Side by side's marks are Side by side's (choice 1). Menus are made, never shown. Synthetic
data only; the window tests are skipped where PySide6 is not installed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ----------------------------------------------------------------------------- the shared list (backend, no Qt)
def test_the_map_draws_only_its_own_kinds_of_file_from_the_shared_list(tmp_path):
    from rstools.trackmap.otherops import drawn_files
    files = {}
    for name in ("a.xml", "b.VPT", "c.cif", "d.pdf", "e.xlsx", "f.txt"):
        files[name] = tmp_path / name
        files[name].write_text("x")
    shared = [str(files[n]) for n in ("e.xlsx", "a.xml", "b.VPT", "c.cif", "d.pdf", "f.txt")]
    shared.append(str(tmp_path / "gone.xml"))                     # (not there now: not drawn, but kept in the list)
    assert drawn_files(shared) == [str(files[n]) for n in ("a.xml", "b.VPT", "c.cif", "d.pdf", "f.txt")]
    assert drawn_files([]) == [] and drawn_files([None, 3]) == []  # type: ignore[list-item]


def test_a_change_on_the_map_keeps_the_files_it_does_not_draw():
    from rstools.trackmap.otherops import shared_after
    shared = ["book.xlsx", "a.xml", "missing.xml", "b.vpt"]
    drawn = ["a.xml", "b.vpt"]
    assert shared_after(shared, drawn, ["b.vpt"]) == ["book.xlsx", "missing.xml", "b.vpt"]       # a.xml removed
    assert shared_after(shared, drawn, drawn + ["c.cif"]) == shared + ["c.cif"]                # added at the end
    assert shared_after(shared, drawn, []) == ["book.xlsx", "missing.xml"]                     # Remove all
    assert shared_after([], [], ["a.xml", "a.xml"]) == ["a.xml"]                               # (once each)


def test_messages_name_accounts_and_keys_and_data_updates():
    from rstools.livefeed import account, download
    from rstools.mapdata import kb, works
    from rstools.trackmap import otherops
    with pytest.raises(kb.KbError, match=r"Settings > Accounts and keys\.$"):
        kb.fetch("stations", "", "")
    with pytest.raises(works.WorksError, match="Settings > Accounts and keys"):
        works.fetch("", "")
    _routes, why = otherops.national_plans(0, folder=os.devnull)
    assert "Settings > Accounts and keys" in why
    texts = [account.files.__doc__ or "", account.service_codes_file.__doc__ or ""]
    assert all("Help > Data updates" in t for t in texts)
    assert download.GiveUp.__name__ == "GiveUp"
    import inspect
    for module in (account, download, kb, works, otherops):
        assert "Settings > Live data" not in inspect.getsource(module), module.__name__


# ----------------------------------------------------------------------------- the page (Qt)
qt = pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMenu  # noqa: E402

from test_qt_trackmap import _shown, _told  # noqa: E402

UPKEEP = ["Add PDFs...", "Add Sectional Appendix PDFs...", "Forget the Sectional Appendix...", "Track map names...",
          "Read maps again...", "Trim maps"]
REPORTS = ["Track map coverage report", "Late running report", "Seats on a stretch...",
           "Trains passing speed restrictions", "Where trains wait at signals",
           "Check the trains against the Timetable Planning Rules...", "Check map speed"]


def _texts(menu: QMenu):
    return [a.text() for a in menu.actions() if a.text()]


def test_maps_holds_only_the_upkeep_and_reports_have_names_of_their_own(page):
    maps = page.maps_menu_in(QMenu(page))
    assert _texts(maps) == UPKEEP
    reports = page.reports_menu_in(QMenu(page))
    assert _texts(reports) == REPORTS
    assert len(set(_texts(reports))) == len(REPORTS)
    assert all(a.toolTip().endswith(".") for a in reports.actions() if a.text())
    assert all(a.toolTip().endswith(".") for a in maps.actions() if a.text() in ("Add PDFs...", "Track map names..."))
    page._fill_maps_menu()                                       # (the button's own menu, filled as it opens)
    page._fill_reports_menu()
    assert _texts(page.maps_menu) == UPKEEP and _texts(page.reports_menu) == REPORTS
    assert page.reports_button.menu() is page.reports_menu and page.reports_button.accessibleName() == "Reports"
    assert "report" not in page.maps_button.toolTip().lower() and "data" not in page.maps_button.toolTip().lower()


def test_the_data_layers_are_under_show(page):
    subs = [a.menu() for a in page.show_menu.actions() if a.menu() is not None]
    assert subs == [page.data_menu] and page.data_menu.title() == "Data on the network"
    page._fill_data_menu()
    texts = _texts(page.data_menu)
    for words in ("Show delays from Network Rail's delay files...", "Show punctuality from Live trains' kept times",
                  "Show engineering works and disruption", "Show engineering works from a saved file...",
                  "Show flood warnings near the railway", "Show Met Office weather warnings",
                  "Operators' service status...", "Fetch station details from National Rail",
                  "Add station usage from the Office of Rail and Road..."):
        assert words in texts, words
    page._fill_data_menu()                                       # (filled again as it opens: never twice over)
    assert _texts(page.data_menu) == texts
    assert page.show_ticks and all(t in page.show_menu.actions() for t in page.show_ticks.values())


def test_every_action_the_old_maps_menu_had_is_still_reachable(page):
    """Nothing was lost in the move: each item of 4.36's Maps menu is on Maps, Reports or Show > Data on the
    network (two under the names they now have)."""
    old = ["Add PDFs...", "Check the trains against the Timetable Planning Rules...", "Late running report",
           "Add Sectional Appendix PDFs...", "Forget the Sectional Appendix...", "Read maps again...", "Trim maps",
           "Show delays from Network Rail's delay files...", "Show punctuality from Live trains' kept times",
           "Operators' service status...", "Fetch station details from National Rail"]
    renamed = {"Coverage report": "Track map coverage report"}
    page._fill_data_menu()
    now = set(_texts(page.maps_menu_in(QMenu(page))) + _texts(page.reports_menu_in(QMenu(page)))
              + _texts(page.data_menu))
    assert [w for w in old if w not in now] == []
    assert all(new in now for new in renamed.values())


def test_each_report_runs_what_it_names(page, monkeypatch):
    ran = []
    for name in ("_coverage", "late_running", "seats_on_a_stretch", "restrictions_report", "waits_report", "_ask_tpr",
                 "speed_check"):
        monkeypatch.setattr(page, name, lambda n=name: ran.append(n))
    for action in page.reports_menu_in(QMenu(page)).actions():
        if action.text():
            action.trigger()
    assert ran == ["_coverage", "late_running", "seats_on_a_stretch", "restrictions_report", "waits_report", "_ask_tpr",
                   "speed_check"]
    opened = []
    from tpt_qt import widgets
    monkeypatch.setattr(widgets, "open_settings_at", lambda w, at: opened.append(at))
    next(a for a in page.maps_menu_in(QMenu(page)).actions() if a.text() == "Track map names...").trigger()
    assert opened == ["Track map names"]


def test_seats_on_a_stretch_says_how_to_pick_the_two_places(page, qtbot, world):
    page.seats_on_a_stretch()
    assert _told(page).startswith("Choose the Attune XML first")
    _shown(page, qtbot, world)
    page.seats_on_a_stretch()
    assert page.network_shown()
    assert page.status.text().startswith("Seats on a stretch: right-click the first location on the network")
    page.network_button.setChecked(False)


def test_the_maps_other_operators_files_are_the_shared_list(page, qtbot, world, monkeypatch):
    xml, vpt, book = world / "other.xml", world / "other.vpt", world / "book.xlsx"
    for p in (xml, vpt, book):
        p.write_text("x")
    opts = page.window_.opts
    read = []
    monkeypatch.setattr(page, "_read_others", lambda: read.append(list(page._others)))
    opts.other_files = [str(book)]
    page.window_.option_changed.emit("other_files")                # (another page changed it: nothing to draw)
    assert page._others == [] and read == []
    opts.other_files = [str(book), str(xml)]
    page.window_.option_changed.emit("other_files")                # (Stock Tools added an XML: drawn here too)
    assert page._others == [str(xml)] and read == [[str(xml)]]
    assert page.others_button.text() == "Other operators' files (1)"
    seen = []
    page.window_.option_changed.connect(seen.append)
    page._set_others([str(xml), str(vpt)])                         # (added on the map: the others hear of it)
    assert opts.other_files == [str(book), str(xml), str(vpt)] and seen == ["other_files"]
    page._set_others([])                                           # Remove all: another tool's file stays
    assert opts.other_files == [str(book)] and page._others == []
    opts.other_files = [str(vpt)]
    page.hide()
    page.show()                                                    # (shown again: follows the list as it is now)
    assert page._others == [str(vpt)]


def test_everything_the_map_saves_goes_to_the_output_folder_in_settings(page, qtbot, world, tmp_path,
                                                                        monkeypatch):
    from tpt_qt.trackmap.window import save_failed
    opts = page.window_.opts
    opts.output_dir = str(tmp_path / "stock-only")                 # (Stock Tools' own folder: not the map's)
    opts.output_root = str(tmp_path / "out")
    assert page.save_folder() == str(tmp_path / "out")
    opts.output_root = ""
    assert page.save_folder() == ""                                # (Downloads, as output_folder reads a blank)
    opts.output_root = str(tmp_path / "out")
    os.makedirs(opts.output_root)
    words = save_failed("The seats", "X")
    assert words.endswith("or choose another as the output folder in Settings > General.")
    assert "Stock Tools" not in words
    _shown(page, qtbot, world)
    monkeypatch.setattr(page.window_, "open_outputs", lambda paths, **k: None)
    saved = page.save_picture(str(tmp_path / "out" / "map.png"))
    assert saved and os.path.dirname(saved) == str(tmp_path / "out")
    from tpt_qt.trackmap.stretch import StretchSeats
    win = StretchSeats(page, saved=lambda p: None, folder=page.save_folder)
    try:
        assert win.folder() == str(tmp_path / "out")
    finally:
        win.close()


def test_the_status_line_offers_accounts_and_keys_and_the_page_names_match_settings(page, monkeypatch):
    from tpt_qt import settings_window, widgets
    from tpt_qt.trackmap import live
    from rstools.run_texts import SETTINGS_PAGES, settings_page_in
    assert SETTINGS_PAGES == settings_window.PAGES                 # (one list: the map never imports Settings)
    assert settings_page_in("Add it in Settings > Accounts and keys.") == "Accounts and keys"
    assert settings_page_in("Add it in Settings > Live data.") == ""
    opened = []
    monkeypatch.setattr(widgets, "open_settings_at", lambda w, at: opened.append(at))
    page.tell("The Live trains account was refused. Check it in Settings > Accounts and keys.")
    assert page.status_settings.isVisibleTo(page)
    page.status_settings.click()
    assert opened == ["Accounts and keys"]
    page.tell("The late running report could not be saved. " + "Choose another as the output folder in Settings > "
              "General.")
    page.status_settings.click()
    assert opened[-1] == "General"
    assert "Help > Data updates" in live.fetch_problem("SMART", OSError("x"))
    assert "Accounts and keys" in page.live_button.toolTip()
    import inspect
    from tpt_qt.trackmap import window
    for module in (window, live):
        assert "Settings > Live data" not in inspect.getsource(module), module.__name__


def test_side_by_sides_marks_are_named_so(page, qtbot, world):
    _shown(page, qtbot, world)
    page.show_network(True)
    page.show_marks([])
    qtbot.waitUntil(lambda: page.status.text() == "The Side by side marks are off.", timeout=30000)
    page.network_button.setChecked(False)


def test_the_two_reports_made_from_the_xml_are_saved_and_opened(page, qtbot, monkeypatch, tmp_path):
    """Trains passing speed restrictions and Where trains wait at signals (5.0.56): made in a helper process, opened,
    and what is missing said."""
    import test_crowding as C
    import test_restrictions as S
    from rstools.livefeed import download
    opened = []
    monkeypatch.setattr(page.window_, "open_outputs", opened.extend)
    page.xml.setText("")
    page.restrictions_report()
    assert not opened
    page.xml.setText(C.write_plan(str(tmp_path)))
    page.waits_report()
    qtbot.waitUntil(lambda: "No train describer recordings" in page.status.text(), timeout=60000)
    S.write_held(download.store_dir())
    page.restrictions_report()
    qtbot.waitUntil(lambda: bool(opened), timeout=60000)
    assert opened[0].endswith(".xlsx") and "Speed Restrictions" in opened[0]
