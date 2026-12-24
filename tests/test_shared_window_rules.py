"""The window rules moved out of the Tk window code (3.42.151) so the Qt window makes the same decisions: Stock
Tools' checks, state, layout, names and texts (cwn_compare.stock_checks, stock_state, stock_drop), saved settings,
recent-file suggestions, the taskbar by window handle, the palettes and Options in another file. No window is
opened. Synthetic data only."""
import os

import pytest

from cwn_compare import stock_checks, stock_drop, stock_state
from cwn_compare.options import Options
from cwn_compare.stock_specs import BERTH_MODES, STOCK_TASKS


def _file(tmp_path, name, text="x"):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


# ------------------------------------------------------------------------------------------------- checks
def test_the_comparison_checks_say_what_is_missing(tmp_path):
    o = Options(mode="compare")
    assert stock_checks.compare(o) == "Choose the original and the updated CWN."
    assert stock_checks.compare(Options(mode="cumulative")) == "Choose the earlier comparison CWN and the updated CWN."
    o.original, o.updated = _file(tmp_path, "a.xlsx"), str(tmp_path / "gone.xlsx")
    assert stock_checks.compare(o).startswith("gone.xlsx could not be found. Check it has not been moved")
    o.updated = _file(tmp_path, "b.xlsx")
    assert stock_checks.compare(o) == ""
    assert stock_checks.compare_options(o, [0, 1], []) == "Tick at least one day to check."
    assert stock_checks.compare_options(o, [0, 1], [1]) == ""
    assert stock_checks.compare_options(o, [], []) == ""                  # the days could not be read: all of them
    o.categories = {k: {"cwn": False, "show_old": False, "report": False} for k in o.categories}
    assert "Every change type is switched off" in stock_checks.compare_options(o, [], [])


def test_the_other_tasks_checks(tmp_path):
    assert stock_checks.reorder(Options(mode="reorder")) == "Choose the CWN first."
    assert stock_checks.reorder(Options(mode="reorder", original=str(tmp_path / "x.xlsx"))).startswith("x.xlsx could")
    assert stock_checks.batch(Options(mode="batch", original="", updated=""))
    o = Options(mode="berth_round", berth_operator="SNGX")
    files = stock_checks.berthing_files(o, ["", "", "", ""])
    assert stock_checks.berthing(o, files) == "Choose the berthing chart."
    xml = _file(tmp_path, "plan.xml")
    tlgn = Options(mode="berth_make", berth_operator="TLGN")
    assert stock_checks.berthing_files(tlgn, [xml, "", "layout.xlsx", ""])[2] == ""     # TLGN: no layout box
    assert stock_checks.berthing(tlgn, [xml + " ; " + str(tmp_path / "gone.xml"), "", "", ""]).startswith("gone.xml ")
    book = Options(mode="station", original=xml, book_station="Alpha", book_days=[])
    assert stock_checks.station_book(book) == ("Tick at least one sheet (SX, SO or Su).", [])
    book.book_days = ["SX"]
    assert stock_checks.station_book(book) == ("", [])
    book.book_list = "Beta [1-2]"
    assert stock_checks.station_book(book)[1] == [("Beta", "1-2"), ("Alpha", "")]
    assert stock_checks.station_book(Options(mode="station", original="a.csv"))[0] == (
        "Choose the Attune XML (.xml), or a VPT (.vpt).")
    assert stock_checks.merge_files(Options(book_merge=' "a.vpt" ; b.xml ;')) == ["a.vpt", "b.xml"]
    # K11: names keep their capitals inside a sentence ('Choose the cWN' once)
    assert stock_checks.berthing(Options(mode="add_others"), ["", ""]) == "Choose the CWN or platform workings."
    assert stock_checks.berthing(Options(mode="berth_make"), ["", "", "", ""]) == "Choose the Attune XML (LTP)."
    # K12: the cards have no numbers
    o = Options(mode="compare")
    from cwn_compare.compare import CATEGORIES
    for k, *_r in CATEGORIES:
        o.categories[k] = {"cwn": False, "show_old": False, "report": False}
    assert stock_checks.compare_options(o) == "Every change type is switched off. Tick some under Changes to include."


def test_the_output_folder_is_offered_to_be_made_only_on_this_pc(tmp_path, monkeypatch):
    from rstools import fsutil
    assert fsutil.check_output_folder("") == ("ok", "")
    assert fsutil.check_output_folder(str(tmp_path)) == ("ok", "")
    kind, text = fsutil.check_output_folder(str(tmp_path / "new"))
    assert kind == "ask" and text.endswith("Create it?")
    assert fsutil.make_output_folder(str(tmp_path / "new")) == "" and (tmp_path / "new").is_dir()
    assert fsutil.check_output_folder("relative\\folder")[0] == "refuse"
    monkeypatch.setattr(fsutil, "is_network_path", lambda p: True)
    assert fsutil.check_output_folder(str(tmp_path / "other"))[0] == "refuse"
    blocker = _file(tmp_path, "file")
    assert fsutil.make_output_folder(os.path.join(blocker, "sub")).startswith("The folder could not be made")


# ------------------------------------------------------------------------------------------------- state
def test_collect_uses_the_one_file_box_and_carries_app_wide_settings_over():
    current = Options(theme="dark", recent={"cwn": ["x"]}, saved={"0:a": {"tab": 0, "name": "a", "state": {}}})
    f = stock_state.Fields(mode="reorder", original="orig.xlsx", updated="upd.xlsx", util=' "multi.xlsx" ',
                           days=[0, 1], report_format="odt", output_name="  name ")
    o = stock_state.collect(f, current)
    assert (o.original, o.updated, o.days, o.report_format, o.output_name) == ("multi.xlsx", "", [], "xlsx", "name")
    assert o.theme == "dark" and o.recent == {"cwn": ["x"]} and o.saved == current.saved
    o = stock_state.collect(stock_state.Fields(mode="compare", original="a", updated="b", days=[2]), current)
    assert (o.original, o.updated, o.days) == ("a", "b", [2])
    again = stock_state.saved_for_next_time(o)
    assert again.output_name == "" and again.days == [] and again.original == "a"



def test_a_stock_run_and_its_saved_settings_leave_other_tools_settings_alone():
    """K1: a run saved Options built from the defaults, so every Stock run set the track map, Side by side and the
    window's place back to their built-in values; Saved settings kept and put back other tools' options too."""
    import dataclasses

    from cwn_compare.stock_specs import STOCK_KEYS
    assert set(STOCK_KEYS) <= {f.name for f in dataclasses.fields(Options)}
    current = Options(trackmap_xml="plan.xml", live_route="a.xml", window_state="abc", network_plans=["p.xml"])
    o = stock_state.collect(stock_state.Fields(mode="compare", original="a", updated="b"), current)
    assert (o.trackmap_xml, o.live_route, o.window_state, o.network_plans) == ("plan.xml", "a.xml", "abc", ["p.xml"])
    state = stock_state.state_of(o)
    assert set(state) <= set(STOCK_KEYS) and state["original"] == "a"
    later = Options(trackmap_xml="other.xml", original="z")
    back = stock_state.options_from_state({**state, "trackmap_xml": "old.xml"}, later)
    assert back.original == "a" and back.trackmap_xml == "other.xml"


def test_every_task_has_a_layout_and_a_run_button():
    for mode, _label in STOCK_TASKS:
        look = stock_state.layout(mode)
        assert look.run_text and look.cards
    assert stock_state.layout("compare").cards == {"compare", "categories", "compare_options"}
    assert stock_state.layout("station").out_card == "Output"            # (its stations: a card of their own)
    assert stock_state.layout("batch").orig_label == "Original CWN folder:"
    assert stock_state.layout("berth_round").colour and not stock_state.layout("berth_make").colour
    assert stock_state.layout("berth_make").run_text == BERTH_MODES["berth_make"][2]
    assert not stock_state.layout("cumulative").swap
    assert list(stock_state.clears("compare", "batch")) == ["original", "updated"]
    assert list(stock_state.clears("reorder", "station")) == ["util"]
    assert list(stock_state.clears("compare", "cumulative")) == []
    assert stock_state.section_of("berth_blank") == "berth" and stock_state.task_name("x") == "Stock Tools"
    assert stock_state.book_group_key("All GTR") == "GTR" and stock_state.book_group_shown("GTR") == "All GTR"


def test_the_output_name_hint_is_each_engines_own_default():
    f = stock_state.Fields(mode="station", book={"station": "Alpha", "timetable": "May 2027"}, book_group="TLGN")
    assert stock_state.default_output_name(f).endswith("May 2027 Station Working Book \u2013 Alpha")
    f.book["list"] = "Alpha; Beta"
    assert stock_state.default_output_name(f) == "[operator] [timetable] Station Working Book \u2013 [each station]"
    assert stock_state.default_output_name(stock_state.Fields(mode="batch")).startswith("[today's date]")
    blank = stock_state.Fields(mode="berth_blank", berth_timetable="May 2027", berth_operator="SNGX")
    assert "May 2027" in stock_state.default_output_name(blank)


def test_days_and_pairs():
    days, note, cache = stock_state.days_found({"a.xlsx": (1.0, [0, 4], False), "b.xlsx": None})
    assert days == {0, 4} and "Not read: b.xlsx." in note and list(cache) == ["a.xlsx"]
    assert stock_state.days_found({})[1] == "Choose the CWNs to pick which days to check."
    assert stock_state.chosen_days({0, 4}, {0, 4, 5}) == [] and stock_state.chosen_days({0, 4}, {4}) == [4]
    assert stock_state.pairs_text(None).startswith("Choose the two folders")
    text = stock_state.pairs_text(([("o/A.xlsx", "u/A.xlsx")], ["o/B.xlsx"], []))
    assert text == "1 pair found: A.xlsx > A.xlsx. Not paired: 1 original, 0 updated."


def test_drops_on_the_berthing_boxes():
    xmls, charts = stock_drop.berth_files(["a.XML", "b.vpt", "c.xlsx", "d.pdf", "e.txt.bak"])
    assert (xmls, charts) == (["a.XML", "b.vpt", "d.pdf"], ["c.xlsx"])       # (d.pdf: another operator's F3 print)
    assert stock_drop.BOX_TYPES["other"][-3:] == (".pdf", ".docx", ".docm")
    assert stock_drop.berth_mode_for("compare", ["a.xml", "b.xml"], ["c.xlsx"]) == "berth_round"
    assert stock_drop.berth_mode_for("compare", ["a.xml"], []) == "berth_make"
    assert stock_drop.berth_mode_for("compare", [], ["c.xlsx"]) == "berth_compare"
    assert stock_drop.berth_mode_for("work_berth", ["a.xml"], []) == "work_berth"
    assert stock_drop.left_out(1).endswith("was left out.") and stock_drop.left_out(2).endswith("were left out.")


def test_a_chart_with_xmls_goes_to_the_berthing_boxes_and_a_pdf_there_is_told_what_to_drop(tmp_path):
    """K15: a chart and two XMLs dropped while comparing CWNs went into a CWN box; a PDF dropped while on a
    berthing task was told to drop CWNs."""
    chart, x1, x2, pdf = (_file(tmp_path, n) for n in ("c.xlsx", "a.xml", "b.xml", "d.pdf"))
    drop = stock_drop.route([chart, x1, x2], "compare")
    assert drop.action == "berth" and set(drop.paths) == {chart, x1, x2}
    assert stock_drop.berth_mode_for("compare", *stock_drop.berth_files(drop.paths)) == "berth_round"
    assert stock_drop.route([pdf], "berth_compare") == stock_drop.Drop("warn", [], stock_drop.BERTH_NOTHING)
    assert stock_drop.route([chart], "compare").action == "cwns"              # a CWN alone still goes to its box


def test_two_dropped_cwns_go_older_first(tmp_path):
    a, b = _file(tmp_path, "a.xlsx"), _file(tmp_path, "b.xlsx")
    os.utime(a, (2_000_000, 2_000_000))
    os.utime(b, (1_000_000, 1_000_000))
    assert stock_drop.sort_drop([a, b], "compare").paths == [b, a]


# ------------------------------------------------------------------------------------------------- the rest
def test_saved_settings_names_and_keys():
    from rstools import saved_settings as ss
    saved: dict = {}
    assert ss.clean_name("  my   saved\tone ") == "my saved one" and len(ss.clean_name("x" * 99)) == 60
    key = ss.store(saved, 0, "Round 1", {"mode": "compare"})
    assert key == "0:Round 1" and ss.listed(saved, 0) == [("0:Round 1", "Round 1")] and ss.listed(saved, 1) == []
    assert ss.clash(saved, 0, "ROUND 1") == key and ss.clash(saved, 0, "round 1", leaving_out=key) == ""
    new = ss.rename(saved, key, "Round 2")
    assert new == "0:Round 2" and ss.name_of(saved, new) == "Round 2"
    assert ss.entry(saved, new, 4) == (0, {"mode": "compare"}, "Round 2")
    saved["bad"] = {"tab": 9, "state": {}}
    assert ss.entry(saved, "bad", 4) is None and ss.entry(saved, "missing", 4) is None


def test_the_taskbar_by_window_handle_is_silent_without_one(monkeypatch):
    from rstools import taskbar
    monkeypatch.setattr(taskbar, "_taskbar", lambda: None)
    taskbar.show_hwnd(123, 0.5)
    taskbar.failed_hwnd(123)
    taskbar.clear_hwnd(123)
    assert not taskbar.has_failed_hwnd(123)
    assert taskbar.flash(None) is False


def test_options_can_live_in_another_file(tmp_path):
    path = str(tmp_path / "settings-qt.json")
    Options(theme="dark", colour="92D050").save(path)
    assert Options.load(path).theme == "dark" and Options.load(path).colour == "92D050"
    assert Options.load(str(tmp_path / "none.json")).theme == "system"
    assert not os.path.exists(Options.settings_path())


def test_a_window_that_passes_its_own_messages_gets_the_stop_button(monkeypatch):
    """The Qt window hands its messages to winshell (attach / handle_message) instead of being subclassed: the
    taskbar preview's Stop button reaches it as 'stop', and other messages are left to the toolkit."""
    import sys
    from rstools import winshell
    if sys.platform != "win32":
        pytest.skip("Windows only")
    winshell.detach()
    assert winshell.attach(12345)
    try:
        got = []
        assert winshell.handle_message(0x0111, (0x1800 << 16) | winshell.STOP_ID, 0, got.append) == 0
        assert got == ["stop"]
        assert winshell.handle_message(0x0005, 0, 0, got.append) is None and got == ["stop"]
    finally:
        winshell.detach()
    assert winshell.handle_message(0x0111, (0x1800 << 16) | winshell.STOP_ID, 0, got.append) is None


def test_list_pages_and_file_limits_are_shared(tmp_path):
    from rstools import limits_edit, list_pages
    for name in list_pages.LIST_PAGES:
        spec = list_pages.page(name)
        assert spec.text and os.path.isfile(spec.default)
        cols = list_pages.columns(spec.default, spec.default, spec.numbers)
        assert cols and {c.name for c in cols if c.number} == set(spec.numbers)
    assert limits_edit.parse_limit("XML_MAX_BYTES", "2") == 2 * 1024 * 1024
    assert limits_edit.parse_limit("PDF_MAX_PAGES", "inf") is None
    from rstools import limits
    for name, built_in in limits.DEFAULTS.items():                 # (a least never refuses the built-in limit)
        assert 1 <= limits_edit.least(name) <= built_in
        assert limits_edit.refusal(name, limits_edit._show(built_in, limits_edit._is_mb(name)), built_in) == ""
    assert limits_edit.refusal("XML_MAX_BYTES", "0.0001", 512 * limits.MB) == (
        "Attune XML: 0.0001 is too small (the least is 1 MB), so the limit stays 512 MB.")
    assert limits_edit.refusal("PDF_MAX_PAGES", "3", 20000) == (
        "PDF pages: 3 is too small (the least is 100), so the limit stays 20000.")
    assert limits_edit.refusal("PDF_MAX_PAGES", "lots", 20000) == (
        "PDF pages: 'lots' is not a positive number, so the limit stays 20000.")


def test_a_settings_list_refuses_rows_that_make_no_sense():
    """UXD-6: duplicates, blank key cells, "-3" seats and "12.5" vehicles were saved. The built-in lists pass."""
    from rstools import csvfile, list_pages
    for name in list_pages.LIST_PAGES:
        spec = list_pages.page(name)
        cols = list_pages.columns_of(spec, spec.default)
        assert list_pages.problems(spec, cols, csvfile.read(spec.default)[1]) == []
    spec = list_pages.page("Fleet data")
    cols = list_pages.columns_of(spec, spec.default)
    rows = [{"Class Name": "111/1", "Spare Units": "-3", "Unit Length (metres)": "20.5"}, {},
            {"Class Name": "222", "Vehicles per Unit": "12.5", "Units Available": "4.0"},
            {"Operator": "SNGX", "Standing Capacity": "nan"}, {"Class Name": " 111/1 "}]
    assert list_pages.problems(spec, cols, rows) == [
        "Row 1, Spare Units: '-3' is less than 0.", "Row 3, Vehicles per Unit: '12.5' is not a whole number.",
        "Row 4: Class Name is blank.", "Row 4, Standing Capacity: 'nan' is not a number.",
        "111/1 is in rows 1 and 5. Keep one of them."]
    spec = list_pages.page("Corridors")
    cols = list_pages.columns_of(spec, spec.default)
    row = {"Type": "Corridor", "Name": "A to B", "Route stations": "A; B"}
    assert list_pages.problems(spec, cols, [row, {**row, "Type": "Service group"}]) == []
    assert list_pages.problems(spec, cols, [{**row, "Route stations": ""}]) == ["Row 1: Route stations is blank."]
    # (a row of any other type was saved, then passed over by every capacity report without a word)
    assert list_pages.problems(spec, cols, [{**row, "Type": "corridor"}, {**row, "Type": "Coridor", "Name": "C"}]) == [
        "Row 2, Type: 'Coridor' is not one the app knows. Use Service group or Corridor."]
    from rstools import remembered
    assert "berthing rule files" in remembered.question()
    from rstools.berthing import sets
    assert sets.problems([{"Sheet": "A", "Berth": "1"}, {}, {"Sheet": "A"}, {"Berth": "2", "Capacity": "4"}]) == [
        "Row 3: Berth is blank.", "Row 4: Sheet is blank."]
    assert sets.problems(sets.rows("SNGX", builtin=True)) == []


def test_the_accounts_are_checked_and_ask_only_for_what_is_missing():
    """UXD-10: any text was kept as an email or an address, and an HSP key alone brought a request for an email."""
    from rstools.livefeed import account
    assert not account.email_problem("") and not account.email_problem(" me.you@example.co.uk ")
    for bad in ("me", "me@", "me@example", "a b@example.com", "me@@example.com", "me@example..com"):
        assert "is not an email address" in account.email_problem(bad), bad
    assert not account.address_problem("X", "") and not account.address_problem("X", "https://api1.example.org/a/b?c=1")
    for bad in ("example.org", "http://example.org/a", "https://", "https://example", "https://a.org/b c"):
        assert "https://" in account.address_problem("X", bad), bad
    assert account.saved_text("", False) == account.saved_text("me@example.com", True) == "Saved."
    assert "password" in account.saved_text("me@example.com", False) and "email" in account.saved_text("", True)


def test_the_berthing_card_book_texts_and_saved_state():
    card = stock_state.berth_card("berth_make", "TLGN")
    assert card.rows == (0, 1, 3) and card.operator and card.issue and not card.timetable    # no layout for TLGN
    assert stock_state.berth_card("berth_make", "SNGX").rows == (0, 1, 2, 3)
    assert stock_state.berth_card("berth_blank", "SNGX").timetable and not stock_state.berth_card("work_berth",
                                                                                                    "SNGX").edit_sets
    assert stock_state.places_text([], []) == "Locations: the usual set"
    assert stock_state.places_text(["a"], ["b", "c"]) == "Locations: 1 left out, 2 added"
    assert stock_state.add_station("Alpha", " Beta ", "1;2") == "Alpha; Beta [1,2]"
    assert stock_state.add_station("Alpha", "Alpha", "") == "Alpha"
    assert stock_state.book_note(["A", "B"], range(7)) == "2 stations in the XML. It has unit diagrams for every day."
    assert "no unit diagrams for Sunday" in stock_state.book_note(["A"], range(6))
    assert stock_state.ops_text([], []) == "(none added)" and stock_state.ops_text(["SE", "XC"], ["XC"]) == "SE"
    assert stock_state.shown_operators(["SE"], []) is None
    assert stock_state.shown_operators(["SE", "XC"], ["XC"]) == ["SE"]
    o = Options(mode="nonsense", output_type="odd", book_services=stock_state.services_default("TLGN"),
                book_group="XYZ", berth_files={"berth_make": ["a.xml"]})
    f = stock_state.fields_from(o)
    assert (f.mode, f.output_type, f.book["services"], f.book_group) == ("compare", "full", "", "TLGN")
    assert f.berth_files["berth_make"] == ["a.xml", "", "", ""]
    current = Options(theme="dark")
    state = stock_state.state_of(Options(mode="reorder", original="m.xlsx", theme="light"))
    assert "theme" not in state and "open_when_done" not in state
    back = stock_state.options_from_state(dict(state, days="wrong"), current)
    assert back.theme == "dark" and back.days == [] and back.original == "m.xlsx"
    assert stock_state.files_in_state(state) == ["m.xlsx"]
    assert stock_state.files_in_state({"mode": "berth_round", "berth_files": {"berth_round": ["c.xlsx", "a ; b"]}}) \
        == ["c.xlsx", "a", "b"]


# ------------------------------------------------------------------------------------------------- the track map
def test_the_map_play_clock_moves_the_day_by_the_time_passed():
    from rstools.trackmap import playclock
    clock = playclock.PlayClock()
    assert clock.advance(300, 10.0) == 30                       # the first picture counts as 0.1 s
    assert clock.advance(300, 10.05) == 15
    assert clock.advance(60, 20.0) == 15                        # a stall counts as 0.25 s, not a leap
    clock.reset()
    assert clock.last is None and clock.carry == 0.0
    gone, last, part = playclock.real_time(100.0, 102.4)
    assert (gone, last) == (2, 102.0) and part == pytest.approx(0.4)
    assert playclock.step_to([10, 20, 30], 20, 1) == 30 and playclock.step_to([10, 20, 30], 20, -1) == 10
    assert playclock.step_to([10], 10, 1) is None
    assert playclock.clamp(-5) == 0 and playclock.clamp(10 ** 6) == playclock.DAY_END


def test_play_goes_on_into_the_next_day_with_trains():
    """UXM-16: play stopped at the day's end."""
    from rstools.trackmap.playclock import DAY_END, next_day, turns
    day, week = 86400, [0, 1, 2, 3, 4]
    assert [next_day(d, range(7)) for d in (0, 6)] == [1, 0]                 # (Sunday runs on to Monday)
    assert next_day(4, week) == 0 and next_day(2, [2]) is None and next_day(2, []) is None
    assert turns(day - 10, 30, 0, week) == (1, 20) and turns(day - 40, 30, 0, week) is None
    assert turns(day + 3600, 30, 0, week) is None                            # (played from after midnight ...)
    assert turns(DAY_END - 10, 30, 0, week) == (1, 6 * 3600 + 20)            # (... on at 06:00 of the next day)
    assert turns(day - 10, 30, 4, week) is None                              # (no weekend: Friday's last trains are
    assert turns(DAY_END - 10, 30, 4, week) == (0, 0)                        # run out, then Monday starts)
    assert turns(DAY_END - 10, 30, 2, [2]) is None


def test_a_time_typed_on_the_map_is_read_or_refused():
    """UXM-15: the time could only be dragged to."""
    from rstools.trackmap.playclock import DAY_END, typed_time
    h = 3600
    for text, secs in (("07:30", 7.5 * h), ("0730", 7.5 * h), (" 7.30 ", 7.5 * h), ("01:10 +1", 25 * h + 600),
                       ("0110+1", 25 * h + 600), ("06:00 +1", DAY_END), ("00:00", 0)):
        assert typed_time(text) == secs, text
    for text in ("", "+1", "noon", "25:10", "07:75", "06:01 +1"):
        assert typed_time(text) is None, text


def test_the_networks_status_says_when_trains_run():
    """UXM-7: 'Network: 0 trains running at 04:00' said nothing about when there are any."""
    from types import SimpleNamespace as NS
    from rstools.trackmap.session import network_text, not_found_text, sample_time
    h = 3600
    routes = [NS(start=1 * h, end=2 * h), NS(start=5 * h, end=6 * h), NS(start=5 * h + 1200, end=7 * h)]
    assert network_text(1, h, routes) == ("Network: 1 train running at 01:00. Right-click a location to open its "
                                          "track diagram.")
    assert network_text(0, 4 * h, routes).endswith("The last train finished at 02:00 and the next starts at 05:00.")
    assert network_text(0, 0, routes).endswith("The first train starts at 01:00.")
    assert network_text(0, 9 * h, routes).endswith("The last train finished at 07:00.")
    assert "Tick an operator" in network_text(0, h, [], hidden=3)
    assert "None of the plan's locations" in network_text(0, h, [], lost=3)
    assert network_text(0, h, [], day="Sunday") == "Network: the plan has no trains on Sunday. Choose another day."
    assert sample_time(routes, 8 * h) == 5 * h + 2400               # the middle of the two that run together
    assert sample_time(routes, h) == h and sample_time([], 8 * h) == 8 * h
    assert not_found_text('"C:/plans/gone.xml"').startswith("gone.xml could not be found.")


def test_the_map_style_rules():
    from rstools.trackmap import style
    assert style.bar_width(0.5) == 5 and style.bar_width(10) == 10 and style.bar_width(10, True) == 14
    sizes = [style.train_radius(k) for k in (0.3, 1.0, 3.0, 8.0)]
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]                     # (bigger zoomed in)
    assert style.train_radius(3.0, True) == style.train_radius(3.0) * style.LARGER
    assert style.map_font_px(1, 1) == 7 and style.map_font_px(20, 5) == 13
    assert style.badge_spot((0.0, 0.0), (10.0, 0.0)) == (-12.0, 0.0)
    flags = style.show_flags({"times": True, "nonsense": True, "alltext": "yes"})
    assert flags["times"] and "nonsense" not in flags and flags["alltext"] is False
    assert style.SPEED_CHOICES[0] == style.REAL_TIME


def test_the_rules_pages_words_come_from_the_backend():
    from datetime import date

    from rstools import rules
    lines = rules.built_in_lines(date(2026, 12, 6))
    assert len(lines) >= len(rules.BUILT_IN) and not any("Out of date" in line for line in lines[:1])
    assert any("Out of date" in line for line in rules.built_in_lines(date(2099, 1, 1)))
    built = next(s for s in rules.list_sets() if s.get("built_in"))
    row = rules.set_row(built)
    assert len(row) == len(rules.SET_COLUMNS) and row[1] == rules.BUILT_IN_S4 and row[5] == "Built in"
    assert rules.show_date("") == "-"
    assert rules.added_text({"name": "EAS", "possessions": 3, "sections": 2}).startswith("Added 'EAS': 3 possession")


# ---------------------------------------------------------------------------------------- Stats Pack (3.42.156)
def test_the_stats_pack_cards_each_task_shows_are_named():
    from rstools.statspack import choices
    create = choices.layout("create")
    assert create.titles == {"input": "Input", "output": "Output", "selection": "Days, operators and fleets",
                             "run": "Run"} and create.pack_outputs and not create.options
    packs = choices.layout("packs")
    assert not packs.selection and packs.compare and packs.titles["run"] == "Run"
    mileage = choices.layout("mileage")
    assert mileage.options and mileage.mileage and mileage.selection and not mileage.days
    assert [k for k, _l in choices.layout("units_compare").boxes] == ["xml_a", "trent_a", "xml_b", "trent_b"]
    assert choices.layout("seats").run_text == "Create capacity report"


def test_stats_pack_drops_go_to_the_task_and_boxes_they_suit(tmp_path):
    from rstools.statspack import choices
    empty = {k: "" for k in choices.BOXES}
    assert choices.drop_plan([str(tmp_path / "notes.txt")], "create", empty).warning == choices.DROP_WARNING
    packs = choices.drop_plan(["a.xlsx", "b.xlsx"], "create", empty)
    assert packs.mode == "packs" and packs.files == {"pack_a": "a.xlsx", "pack_b": "b.xlsx"}
    plans = choices.drop_plan(["one.xml", "two.xml"], "create", empty)
    assert plans.mode == "plans" and plans.files == {"xml_a": "one.xml", "xml_b": "two.xml"}
    prints = choices.drop_plan(["sx.docx", "so.docx"], "create", empty)
    assert prints.mode == "create" and prints.files == {"trent_a": "sx.docx ; so.docx"}   # several prints as one
    on_box = choices.drop_plan(["x.xml"], "create", empty, key="xml_a")
    assert on_box.files == {"xml_a": "x.xml"}
    assert choices.drop_plan(["p.xml"], "packs", empty).mode == "create"


def test_stats_pack_notes_names_and_checks():
    from rstools.statspack import choices
    assert choices.day_note("create", [0, 5], {0, 1, 2, 3, 4}, None) == ("Not in the TRENT unit print: Sat", False)
    assert choices.day_note("mileage", [0], None, None)[1] is True
    assert choices.name_hint("seats", [], {}, [], {}, {}) == "Capacity [service group or journey] [timetable]"
    assert choices.flag_threshold(True, "x") == 10.0 and choices.flag_threshold(False, "5") is None
    state = choices.defaults()
    assert choices.check(state, None) == "Choose the Attune XML."
    units = dict(state, mode="units", files=dict(state["files"], trent_a="missing.docx"))
    assert choices.check(units, None).startswith("missing.docx could not be found. ")
    assert choices.missing_days_text(["Not in the XML: Sat."]).startswith("Some ticked days are not in the files")
    assert choices.fmt_hint("pdf") == choices.DOC_HINT and choices.fmt_hint("xlsx") == ""


def test_stats_pack_settings_read_back_and_saved():
    from rstools.statspack import choices
    st = choices.normalise({"mode": "seats", "days": [0, 9, 2], "output": "nonsense", "flag_miles": None,
                            "seats": {"kind": "Corridor", "window": 1, "direction": "nowhere"},
                            "mileage": {"kind": "month", "month": "January 2027"}, "fmt": "pdf"})
    assert st["mode"] == "seats" and st["days"] == [0, 2] and st["output"] == "totals_days"
    assert st["flag_on"] is False and st["seats"]["kind"] == "Corridor" and st["seats"]["window"] is True
    assert st["seats"]["direction"] == "arriving" and st["mileage"]["month"] == "January 2027" and st["fmt"] == "pdf"
    saved = choices.saved_state(st)
    assert saved["flag_miles"] is None and "fleets" not in saved and choices.normalise(saved)["mode"] == "seats"
    gone = choices.cleared(dict(st, files=dict(st["files"], xml_a="x.xml"), output_name="Mine"))
    assert gone["files"]["xml_a"] == "" and gone["output_name"] == "" and gone["mode"] == "seats"
    assert gone["seats"]["station"] == choices.DEFAULT_STATION
    files, opts, extra = choices.run_args(dict(st, output_dir=' "C:/out" '), {"377"})
    assert opts.output_dir == "C:/out" and opts.fleets == {"377"} and opts.compare.flag_miles is None
    assert extra["two_plans"] is False and extra["mileage"]["kind"] == "month"


def test_the_stats_pack_fleet_list_greys_fleets_not_in_the_print():
    from collections import Counter

    from rstools.statspack import choices
    none_read = choices.fleet_list(None, {}, {})
    assert none_read.note == "" and all(r.present for _o, _l, rows in none_read.groups for r in rows)
    found = Counter({("377", "SNGX"): 5, ("377", "TLGN"): 1})
    listing = choices.fleet_list(found, {}, {})
    where = {r.fleet: op for op, _l, rows in listing.groups for r in rows}
    assert where["377"] == "SNGX"                    # under the operator most of its diagrams are with
    greyed = [r.fleet for _o, _l, rows in listing.groups for r in rows if not r.present]
    assert greyed and listing.note.startswith("Greyed out, not in this TRENT unit print: ")
    assert choices.chosen_fleets(listing.info, {"377": True}) == {"377"}
    assert choices.chosen_fleets({}, {"377": True}) is None


def test_a_greyed_fleets_blank_is_not_the_planners_choice():
    """UXT-1: a fleet not in the print is shown unticked; only the ticks of the fleets in it are the planner's, so a
    fleet first seen in the next print is ticked and one the planner unticked stays unticked."""
    from collections import Counter

    from rstools.statspack import choices
    first = choices.fleet_list(Counter({("377", "SNGX"): 5}), {}, {})
    shown = {r.fleet: r.ticked for _o, _l, rows in first.groups for r in rows}
    grey = next(f for f, (_op, here) in first.info.items() if not here and f.upper() != "MAINT")
    assert shown["377"] is True and shown[grey] is False         # (a fleet of the fleet table, not in the print)
    own = choices.own_ticks(first.info, shown)
    assert own == {"377": True}
    both = Counter({("377", "SNGX"): 5, (grey, "TLGN"): 3, ("999", "TLGN"): 1})
    second = choices.fleet_list(both, own, {})
    ticks = {r.fleet: r.ticked for _o, _l, rows in second.groups for r in rows}
    assert ticks[grey] is True and ticks["999"] is True and ticks["377"] is True
    assert choices.fleet_list(both, shown, {}).groups != second.groups       # (the greyed blank, taken as a choice)
    kept = choices.fleet_list(both, choices.own_ticks(first.info, dict(shown, **{"377": False})), {grey: False})
    ticks = {r.fleet: r.ticked for _o, _l, rows in kept.groups for r in rows}
    assert ticks["377"] is False and ticks[grey] is False and ticks["999"] is True
    assert choices.own_ticks({}, {"377": False}) == {"377": False}          # (no print read: every tick is)


# ---------------------------------------------------------------------------------------- Timing Tools (3.42.157)
def test_the_timing_tools_boxes_each_task_shows():
    from rstools.timetable import choices
    prints = choices.layout("prints", "timetables")
    assert prints.section == "compare" and prints.multi == (True, True) and prints.pax and prints.swap
    assert prints.run_text == "Compare train prints" and prints.labels == choices.SIDES["prints"]
    s4 = choices.layout(choices.S4, "tprs")
    assert s4.section == "s4" and s4.cmp == "tprs" and s4.run_text == "Check Section 4" and s4.formats
    assoc = choices.layout(choices.ASSOC, "lists")
    assert assoc.section == "assoc" and not assoc.formats and assoc.run_text == "Check associations"
    assert not choices.layout("print_tt", "x").swap and choices.layout("s4docs", "x").highlight
    assert choices.fits("timetables", 0, "a.xlsx") and not choices.fits("timetables", 0, "a.pdf")
    assert choices.name_hint(choices.S4, "", "", "C:/x/plan.xml", "") == "Section 4 check \u2013 plan"
    assert choices.name_hint("timetables", "", "", "", "") == "[NR timetable] Consolidated Timetable Comparison"


def test_timing_tools_drops_go_where_they_belong(tmp_path):
    import os
    import time

    from rstools.timetable import choices
    assert choices.drop_route(["a.xml", "t.xlsx"], "timetables") == "assoc"
    assert choices.drop_route(["a.xml"], "timetables") == "s4"
    assert choices.drop_route(["a.pdf", "b.pdf"], "timetables") == "pdfs"
    assert choices.drop_route(["a.xlsx"], "timetables") == "files"
    s4 = choices.place_section4(["p.xml", "s4.pdf", "gtr.vpt", "other.vpt"], {"vpt": "", "others": "", "pdf": "x.pdf"})
    assert s4.mode == choices.S4 and s4.files == {"vpt": "gtr.vpt", "others": "other.vpt", "xml": "p.xml",
                                                  "pdf": "x.pdf ; s4.pdf"}
    assert choices.place_section4(["notes.txt"], {}).warning == choices.S4_DROP
    assoc = choices.place_associations(["t.xlsx", "p.xml", "p.vpt"])
    assert assoc.mode == choices.ASSOC and assoc.files == {"base": "t.xlsx", "xml": "p.xml", "vpt": "p.vpt"}
    old, new = tmp_path / "old.vpt", tmp_path / "new.vpt"
    old.write_text("x")
    new.write_text("x")
    os.utime(old, (time.time() - 100, time.time() - 100))
    placed = choices.place_files([str(new), str(old)], "timetables", {"a": "", "b": ""})
    assert placed.mode == "prints" and placed.files == {"a": str(old), "b": str(new)}
    one = choices.place_files(["a.xlsx", "b.xlsx"], "timetables", {"a": "", "b": ""}, key="a")
    assert one.files == {"a": "a.xlsx"} and one.status == choices.ONE_FILE
    assert choices.place_files(["x.txt"], "timetables", {}).warning == choices.FILES_DROP
    # the TPR check keeps its own drops: the XML in its first box, route TPRs added to the second
    assert choices.drop_route(["a.xml"], "tprcheck") == choices.drop_route(["sx.pdf"], "tprcheck") == "files"
    tpr = choices.place_files(["p.xml", "sx.pdf", "kt.pdf"], "tprcheck", {"a": "", "b": "wx.pdf"})
    assert tpr.mode == "tprcheck" and tpr.files == {"a": "p.xml", "b": "wx.pdf ; sx.pdf ; kt.pdf"}
    # one file dropped on a box goes in that box, whatever is in the other
    assert choices.place_files([str(old)], "prints", {"a": "", "b": ""}, key="b").files == {"b": str(old)}
    assert choices.place_files([str(old)], "prints", {"a": "x.vpt", "b": "y.vpt"}, key="a").files == {
        "a": "x.vpt ; " + str(old)}                     # (choice 12: a box for several files adds a drop)
    on_others = choices.place_section4(["o.vpt"], {"vpt": "", "others": ""}, key="others")
    assert on_others.files == {"others": "o.vpt"}


def test_timing_tools_settings_checks_and_summaries(tmp_path):
    from types import SimpleNamespace

    from rstools.timetable import choices
    st = choices.from_settings({"mode": "prints", "fmt": "pdf", "passenger_only": True, "output_dir": 5})
    assert st["mode"] == "prints" and st["fmt"] == "pdf" and st["passenger_only"] and st["output_dir"] == ""
    saved = choices.saved_state(dict(st, a="a.pdf", output_name="Mine"))
    back = choices.from_saved(saved, choices.defaults())
    assert back["a"] == "a.pdf" and back["output_name"] == "Mine" and back["mode"] == "prints"
    assert choices.files_in_state({"mode": choices.S4, "s4_xml": "p.xml", "s4_pdf": "a.pdf ; b.pdf"}) == \
        ["p.xml", "a.pdf", "b.pdf"]
    gone = choices.cleared(dict(back, s4_xml="p.xml"))
    assert gone["a"] == gone["s4_xml"] == gone["output_name"] == "" and gone["fmt"] == back["fmt"]
    assert choices.check_compare("timetables", "", "") == "Choose the GTR timetable."
    f = tmp_path / "t.xlsx"
    f.write_text("x")
    assert choices.check_compare("timetables", str(f), str(f)).startswith("The same file is chosen")
    assert choices.check_compare("timetables", f"{f} ; {f}", str(f)) == "Choose one file for the GTR timetable."
    assert choices.check_section4("", [], "", []) == "Choose the Attune XML."
    assert choices.check_associations({}) == "Choose the associations tracker."
    assert choices.compare_summary(0) == "No differences found."
    assert choices.compare_summary(2) == "2 differences found."
    res = SimpleNamespace(clashes=[], checked=4, periods=[], warnings=[], by_line=0, exempt=[], skipped=[], trains=0,
                          nothing=str, look=["w"])
    lines, summary, nwarn = choices.section4_summary(res, SimpleNamespace(possessions=[1, 2], warnings=["w"]))
    assert summary == "No train runs in a Section 4 possession window." and nwarn == 1 and lines[-1] == "Warning: w"
    # counts of 0 are left out of the summary (the user run's T7)
    clash = SimpleNamespace(all_lines=False)
    res = SimpleNamespace(clashes=[clash, clash], checked=4, periods=[], warnings=[], by_line=0, exempt=[],
                          skipped=[1], trains=1, nothing=str, look=[])
    _lines, summary, _n = choices.section4_summary(res, SimpleNamespace(possessions=[1, 2], warnings=[]))
    assert summary == ("1 train runs in a Section 4 possession window: 2 clashes where only some lines are blocked "
                       "(check the line used). 1 train not checked (runs as required or MAINT).")
    # dialog titles, the same file twice, the TPR check's name hint (T9, T11, T14)
    assert choices.choose_title("s4docs", 0) == "Choose the original Section 4 PDFs"
    assert choices.choose_title("prints", 1) == "Choose the updated train prints or VPTs"
    assert choices.choose_title("tprcheck", 0) == "Choose the Attune XML"
    assert choices.choose_title("tprcheck", 1) == "Choose the route TPR PDFs"
    assert choices.unique(["C:/a/x.pdf", r"c:\a\X.PDF", "C:/a/y.pdf"]) == ["C:/a/x.pdf", "C:/a/y.pdf"]
    state = dict(choices.defaults(), s4_pdf="C:/s4.pdf ; C:/s4.pdf", s4_vpt="C:/gtr.vpt",
                 s4_others="C:/gtr.vpt ; C:/other.vpt")
    assert choices.section4_inputs(state)[1:] == (["C:/s4.pdf"], "C:/gtr.vpt", ["C:/other.vpt"])
    assert choices.name_hint("tprcheck", "", "", "", "") == "[XML name] TPR Check"
    assert choices.name_hint("prints", "", "", "", "") == \
        "[today's date] [original] vs [updated] Train Print Comparison"


# ---------------------------------------------------------------------------------------- Side by side (3.42.158)
def test_live_view_boxes_drops_and_files_for_a_run(tmp_path):
    from rstools.sidebyside import choices
    assert choices.layout("cwn").days and choices.layout("cwn").passenger
    assert not choices.layout("s4check").paired and choices.layout("prints").checks
    assert choices.filter_after_check(False, "Differences only") == "All"
    assert choices.filter_after_check(True, "Paired (check by eye)") == "Differences only"
    on_box = choices.place_files("prints", ["a.pdf", "b.pdf"], {"a": "x.pdf", "b": ""}, key="a")
    assert on_box.files == {"a": "x.pdf ; a.pdf ; b.pdf"}
    one = choices.place_files("cwn", ["a.xlsx", "b.xlsx"], {"a": "", "b": ""}, key="a")
    assert one.files == {"a": "a.xlsx"} and "takes one file" in one.status
    assert choices.place_files("cwn", ["a.pdf"], {}, key="a").warning.startswith("The original CWN box takes")
    spread = choices.place_files("cwn", ["a.xlsx", "b.xlsx", "c.docx"], {"a": "", "b": ""})
    assert spread.files == {"a": "a.xlsx", "b": "b.xlsx"} and spread.status.startswith("1 file did not fit")
    assert choices.files_for_run("cwn", {"a": "", "b": ""}) == ({}, "Choose the original CWN.")
    f = tmp_path / "a.xlsx"
    f.write_text("x")
    files, problem = choices.files_for_run("s4check", {"xa": str(tmp_path / "p.xml")})
    assert problem.startswith("p.xml could not be found. ")
    same = choices.files_for_run("cwn", {"a": str(f), "b": str(f).upper()})       # (user run L17, as Stock Tools)
    assert same == ({}, "The same file is chosen in two boxes. Choose two different files.")
    assert choices.borrowed("cwn", {"a": "", "b": ""}, {"a": str(f), "b": "x.pdf"}) == {"a": str(f)}
    assert choices.borrowed("cwn", {"a": "held.xlsx", "b": ""}, {"a": str(f)}) == {}


def test_live_view_settings_days_options_and_texts():
    from types import SimpleNamespace

    from rstools.sidebyside import choices
    opts = {"auto": False, "ignore_source_only": True, "check": False, "passenger_only": True, "check_header": False,
            "check_timing": True}
    state = choices.saved_state("prints", {"a": "a.pdf", "b": "b.pdf", "xa": "not shown"}, opts)
    assert state["files"] == {"a": "a.pdf", "b": "b.pdf"} and choices.files_in_state(state) == ["a.pdf", "b.pdf"]
    files, back = choices.from_state(state, passenger_now=False)
    assert files == state["files"] and back == opts
    assert choices.from_state({}, passenger_now=True)[1]["passenger_only"] is True
    assert choices.days_shown("cwn", {0, 1, 2}, {0, 1, 2, 5}) is None
    assert choices.days_shown("cwn", {0, 1, 2}, {1}) == [1] and choices.days_shown("prints", {0}, set()) is None
    assert choices.days_note(None) == "The days are read once both CWNs are chosen."
    extra = choices.run_options("capacity", opts, True, {"kind": "Corridor"}, {"days": [0]})
    assert extra["seats"] == {"kind": "Corridor"} and extra["pack"] == {"days": [0]} and extra["loose"] is True
    assert choices.run_options("prints", opts, False, None, None)["header"] is False
    assert choices.run_options("lists", opts, False, None, None)["header"] is True       # not a choice there
    assert choices.loaded_text(choices.COMPARED, "10:00:00", 1.25, 3, 0, 1, 0, 2) == \
        "Compared 10:00:00 (1.2 s): 3 items, 1 with differences. 2 confirmed earlier (restored)."
    # user run L2 / L3: a refresh says what went from the list; new days or options mark nothing as updated
    assert choices.loaded_text(choices.REFRESHED, "10:00:00", 1.0, 5, 1, 2, 0, 0, gone=2) == \
        "Refreshed 10:00:00 (1.0 s): 1 item changed and 2 items no longer listed since the last refresh; 2 with " \
        "differences in all."
    assert "nothing changed since" in choices.loaded_text(choices.REFRESHED, "10:00:00", 1.0, 5, 0, 2, 0, 0)
    assert choices.loaded_text(choices.RERUN, "10:00:00", 1.0, 5, 0, 2, 1, 3) == \
        "Compared again with the new choices 10:00:00 (1.0 s): 5 items, 2 with differences. 1 note (above the list)."
    assert choices.refresh_failed_text("10:00:00", "Locked\nmore").startswith("Refresh failed at 10:00:00: Locked")
    assert ". -" not in choices.refresh_failed_text("10:00:00", "The file is locked.")          # (L16)
    assert choices.warnings_text([]) == ("", "")                                                  # (L1)
    shown, full = choices.warnings_text(["a", "b", "c", "d", "e"])
    assert shown.splitlines() == ["a", "b", "And 3 more notes (point at this note to read them all)."]
    assert full.splitlines() == ["a", "b", "c", "d", "e"]
    assert choices.items_word("prints") == "trains" and choices.items_word("berthing") == "items"   # (L13)
    assert "pair items" in choices.tick_texts("sp_packs")[1]
    row = SimpleNamespace(state="same", group="details", cells=["A", "B"])
    item = SimpleNamespace(rows=[row], notes=["Same"], status="Same", state="same")
    assert choices.item_notes(item) == ["No differences."]
    assert choices.shown_rows(item, True) == [] and choices.details_rows(item) == [row]
    assert choices.details_heading([row], False, 3, "Header")[0:3] == ["Header", "", "1 item   (click to show)"]
    assert choices.row_notes(["Time", "Place"], ["05:00", ""], ["n"]) == ["Selected row: Time: 05:00", "", "n"]
    assert choices.count_text(30000, 30000, 20000) == "First 20,000 listed of 30,000 found. Search to narrow the list."
    assert choices.count_text(25000, 30000, 20000) == \
        "First 20,000 listed of 25,000 found (30,000 in all). Search to narrow the list."                  # (L12)
    assert choices.count_text(12, 30, 12) == "12 shown of 30"


# ---------------------------------------------------------------------------------------- Side by side route (3.42.159)
def test_live_view_route_table_states_strip_and_steps(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_route
    from rstools.sidebyside import routeview
    from rstools.trackmap import route as R
    r = R.routes_for(test_route._plan(tmp_path), "1A23", 0)[0]
    rows = routeview.table_rows(r)
    assert len(rows) == len(r.points) and rows[0][0][6].startswith("Starts") and rows[-1][0][6] == "Terminates"
    states, keep = routeview.row_states(r, r.start)
    assert states[0] == "now" and 0 <= keep < len(r.points)
    assert routeview.row_states(r, r.end + 60)[0] == ["past"] * len(r.points)
    assert routeview.status_text(r, r.start, False, None)
    lo, hi = routeview.slider_range(r)
    assert (lo, hi) == (r.start - 600, r.end + 600) and routeview.start_time(r, 0) == r.start
    nxt = routeview.step_time(r, r.start, 1)
    assert nxt is not None and nxt > r.start and routeview.step_time(r, r.start, -1) is None
    assert routeview.live_step(r, r.start, 5) == r.start + 5 and routeview.live_step(r, hi + 1, 5) == hi + 1
    lay = routeview.strip_layout(r, r.start, 600, 58, 3.5, None)
    assert lay.line_y == 30.0 and lay.y == 29.0 and len(lay.markers) == len(r.points) and lay.train is not None
    assert lay.names and all(align in ("centre", "left", "right") for _t, _x, _y, align, _j in lay.names)
    assert routeview.strip_time(r, 16, 600) == r.start and routeview.strip_time(r, 584, 600) == r.end
    assert routeview.map_day(r, 0) == 0


def test_live_view_menu_xml_choice_and_window_place(tmp_path):
    from types import SimpleNamespace

    from rstools.sidebyside import routeview
    item = SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="Changed",
                           group="OUT", notes=["Time"])
    menu = routeview.list_menu(item, False, "", False)
    by = {m.action: m for m in menu if not m.separator}
    assert by["route"].enabled and not by["show"].enabled and "choose" in by
    assert by["confirm"].label.endswith("Mark as confirmed")
    assert routeview.list_menu(item, True, "plan.xml", True)[-4].label == "Copy the differences"
    assert "marks" not in {m.action for m in menu}
    assert "marks" in {m.action for m in routeview.list_menu(item, False, "", False, placed=True)}
    assert routeview.differences_text(item) == "1A23 SX: Changed (OUT)\nTime"
    xml = tmp_path / "chosen.xml"
    xml.write_text("x")
    assert routeview.route_xml({"xa": "a.xml", "xb": "b.xml"}, str(xml), "") == "b.xml"
    assert routeview.route_xml({}, str(xml), "") == str(xml) and routeview.route_xml({}, "", "") == ""
    assert routeview.lookup_problem("Notes", "", "x.xml").startswith("'Notes' is not a train")
    assert routeview.fit_geometry("800x600+100+100", (0, 0, 1920, 1080), (1920, 1080)) == "800x600+100+100"
    assert routeview.fit_geometry("800x600+5000+100", (0, 0, 1920, 1080), (1920, 1080)) == "1500x920+210+53"


# -------------------------------------------------------------------------------------- the audit's findings (3.42.160)
def test_a_dropped_print_or_list_goes_in_the_box_the_task_switch_leaves_empty(tmp_path):
    """Audit: the Tk tab switched the task first (emptying boxes the new task does not take), then chose the empty
    box; the shared rule chose it from the boxes as they were before the switch."""
    from rstools.timetable import choices
    pdf = tmp_path / "print.pdf"
    pdf.write_text("x")
    full = {"a": "old.xlsx", "b": "new.xlsx"}
    placed = choices.place_files([str(pdf)], "lists", full)
    assert placed.mode == "prints" and placed.files == {"a": str(pdf)}       # both lists let go: the first box
    lst = tmp_path / "list.csv"
    lst.write_text("not a timetable\n")
    placed = choices.place_files([str(lst)], "print_tt", {"a": "print.pdf", "b": "tt.xlsx"})
    assert placed.mode == "lists" and placed.files == {"a": str(lst)}         # the print let go, the timetable kept
    assert choices.kept({"a": "p.pdf", "b": "t.xlsx"}, "lists") == {"a": "", "b": "t.xlsx"}


def test_a_file_dropped_again_is_given_to_its_box_again():
    from rstools.sidebyside import choices as live
    from rstools.statspack import choices as sp
    boxes = {k: "" for k in sp.BOXES}
    boxes["trent_a"] = "x.docx"
    assert sp.drop_plan(["x.docx"], "create", boxes).files == {"trent_a": "x.docx"}
    assert live.place_files("cwn", ["a.xlsx"], {"a": "a.xlsx", "b": "b.xlsx"}).files    # (given again: told)


def test_stats_pack_checks_options_after_the_folder_and_keeps_options_when_cleared():
    from rstools.statspack import choices
    st = choices.defaults()
    st["mode"] = "units"
    st["unit_reports"] = {k: False for k in st["unit_reports"]}
    assert choices.check(st, None, "before") == "Choose the TRENT unit print."
    assert choices.check(st, None, "after") == "Tick at least one unit report."
    st.update(unit_period="days", unit_possible="off", wash_carry=True, two_plans=True, flag_on=False)
    gone = choices.cleared(st)
    assert (gone["unit_period"], gone["unit_possible"], gone["wash_carry"], gone["two_plans"], gone["flag_on"]) == \
        ("days", "off", True, True, False)
    back = choices.normalise({"mode": "create"}, dict(st, last_dir="C:/was", output_dir="C:/out"))
    assert back["last_dir"] == "" and back["output_dir"] == ""                # (not saved: none, as the Tk tab read it)


def test_result_bar_words_day_picks_and_the_merge_counts():
    """K19: the result bar keeps to a few lines (the rest under Details). K20: Weekend is not offered for a
    weekday CWN. K21: with merging the trains counted were put in order or merged; nothing to do says both. K16:
    '(More in ... Notes sheet.)' only for a chart."""
    from cwn_compare import stock_jobs
    from rstools import run_texts
    assert run_texts.look_lines(["a", "", "b", "c", "d", "e"]) == ["a", "b", "c", "(2 more under Details.)"]
    assert run_texts.look_lines(["a", "b", "c", "d"]) == ["a", "b", "c", "d"]       # (one more: shown, not counted)
    picks = dict(run_texts.DAY_PICKS)
    assert not stock_state.pick_offered({0, 1, 2, 3, 4}, picks["Weekend"])
    assert stock_state.pick_offered({0, 1}, picks["None"]) and stock_state.pick_offered({5}, picks["Weekend"])
    assert not stock_state.pick_offered(set(), picks["All"])
    assert stock_jobs.reorder_text(4, 1, 8, True).startswith("4 trains on 1 tab had their day variants put in order "
                                                             "or merged; 8 variants were merged")
    assert stock_jobs.reorder_text(0, 0, 0, True) == ("Every train's day variants are already in order and none can "
                                                      "be merged, so no copy was saved.")


def _paste(text, rows=(), row=None, column=0, names=("TIPLOC", "Depot name", "Operator")):
    from rstools import table_rows
    return table_rows.paste(names, [dict(zip(names, r)) for r in rows], text, row, column)


def _cells(done):
    return [tuple(r.values()) for r in done.rows]


def test_rows_copied_in_excel_are_read_as_excel_copies_them():
    from rstools.table_rows import copied_cells
    assert copied_cells("A\tB\r\nC\tD\r\n") == [["A", "B"], ["C", "D"]]
    assert copied_cells('"one\ntwo ""x"" y"\tB\r\n') == [['one two "x" y', "B"]]        # (a line break in a cell)
    assert copied_cells('"Shed"\t5" pipe\t"open\r\n') == [['"Shed"', '5" pipe', '"open']]      # (plain quotes stay)
    assert copied_cells("\r\nA\t\t\r\n\t\r\n") == [["A", "", ""]] and copied_cells("") == []


def test_pasted_rows_go_below_the_row_selected_and_write_over_nothing():
    rows = [("A", "Alpha", "TL"), ("B", "Beta", "SN")]
    done = _paste("C\tGamma\tTL\r\nD\tDelta\r\n", rows, row=0)
    assert _cells(done) == [rows[0], ("C", "Gamma", "TL"), ("D", "Delta", ""), rows[1]]
    assert (done.first, done.count, done.said) == (1, 2, "2 rows pasted. Save to keep them.")
    assert _cells(_paste("C\tGamma", rows)) == [*rows, ("C", "Gamma", "")]                  # (none selected: the end)
    assert _paste("C\tGamma", rows).said == "1 row pasted. Save to keep it."
    blank = [rows[0], ("", "", ""), ("", "", ""), rows[1]]                                  # (blank rows are filled)
    assert _cells(_paste("C\tx\nD\ty\nE\tz", blank, row=1)) == [rows[0], ("C", "x", ""), ("D", "y", ""),
                                                                 ("E", "z", ""), rows[1]]
    assert _cells(_paste("Gamma\tTL", rows, row=1, column=1))[2] == ("", "Gamma", "TL")
    one = _paste("Omega\r\n", rows, row=1, column=1)                                        # (one cell alone)
    assert _cells(one) == [rows[0], ("B", "Omega", "SN")] and one.said == "1 cell pasted. Save to keep it."


def test_pasted_headings_put_each_column_in_its_place():
    done = _paste("operator\tTIPLOC\r\nTL\tC\r\nSN\tD\r\n", [("A", "Alpha", "TL")], column=2)
    assert _cells(done)[1:] == [("C", "", "TL"), ("D", "", "SN")] and done.count == 2
    assert _cells(_paste("TIPLOC\t\tDepot Name\nC\t\tGamma")) == [("C", "Gamma", "")]        # (an empty column)


@pytest.mark.parametrize("text, column, said", [
    ("", 0, "There is nothing to paste. Copy the rows in Excel first."),
    ("A\tB\tC\tD", 0, "The rows copied have 4 columns, and the list has 3 from TIPLOC, the column selected. Copy only "
                      "the columns the list has."),
    ("A\tB\tC", 1, "The rows copied have 3 columns, and the list has 2 from Depot name, the column selected. Select a "
                   "cell in the column the first one belongs in, or copy the headings too"),
    ("TIPLOC\tDepot name\tSize\nA\tB\t4", 0, "This list has no column called Size. Copy the rows without that column."),
    ("TIPLOC\tDepot name\nA\tB\t4", 0, "Column 3 of the rows copied has no heading."),
    ("TIPLOC\tTiploc\nA\tB", 0, "The rows copied have two columns called Tiploc."),
    ("TIPLOC\tDepot name", 0, "Only the headings were copied."),
    ("A\tB\n" * 101, 0, "101 rows were copied, more than the 100 that can be pasted at once"),
    ("A" * 2000, 0, "What was copied is larger than")])
def test_a_paste_that_does_not_fit_is_refused_with_nothing_put_in(monkeypatch, text, column, said):
    from rstools import limits, table_rows
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "PASTE_MAX_ROWS": 100, "SETTINGS_CSV_MAX_BYTES": 1000})
    rows = [dict(TIPLOC="A", Operator="TL")]
    with pytest.raises(table_rows.PasteError) as refused:
        table_rows.paste(("TIPLOC", "Depot name", "Operator"), rows, text, 0, column)
    assert str(refused.value).startswith(said) and rows == [dict(TIPLOC="A", Operator="TL")]


def test_stock_tools_groups_and_side_by_sides_order():
    """The owner's groups (5.0.36); Side by side lists Stock Tools' tasks in the same order."""
    from cwn_compare.stock_specs import STOCK_GROUPS
    from rstools.sidebyside.adapters import MODE_GROUPS
    assert [(g, [m for m, _t in tasks]) for g, tasks in STOCK_GROUPS] == [
        ("Compare", ["compare", "batch", "cumulative"]),
        ("Checks", ["work_check", "date_check", "merges"]),
        ("Platform workings", ["work_berth", "add_others"]),
        ("Make and arrange CWNs", ["cwn_build", "cwn_split", "cwn_periods", "reorder"]),
        ("Berthing charts", ["berth_make", "berth_dated", "berth_next", "berth_blank", "berth_round",
                             "berth_compare"]),
        ("Station books and train lists", ["station", "places"]),
        ("STP macro", ["stp_macro"])]
    names = [t for _g, tasks in STOCK_GROUPS for _m, t in tasks]
    side = [names.index(t) for _m, t in dict(MODE_GROUPS)["Stock Tools"]]
    assert side == sorted(side)


def test_the_guide_names_stock_tools_groups_as_the_task_list_does():
    from cwn_compare.stock_specs import STOCK_GROUPS
    from rstools import guide
    text = " ".join(str(p) for chapter in guide.GUIDE for p in _all_words(chapter))
    assert f"Its groups ({', '.join(g for g, _t in STOCK_GROUPS)})" in text
    assert "under Station working books" not in text and "under Make and arrange CWNs" not in text


def _all_words(part):
    if isinstance(part, str):
        return [part]
    return [w for p in part for w in _all_words(p)] if isinstance(part, (list, tuple)) else []
